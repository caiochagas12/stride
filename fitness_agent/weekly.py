"""Revisão semanal persistente com disparo no horário de Brasília (UTC-3)."""
import json
from collections import Counter
from contextlib import closing
from datetime import date, datetime, timedelta, timezone

from .storage import connect
from .recording_analysis import working_sets

BRASILIA = timezone(timedelta(hours=-3), 'Brasília')
SCHEMA = '''CREATE TABLE IF NOT EXISTS weekly_reviews (
 week_start TEXT PRIMARY KEY, week_end TEXT NOT NULL,
 created_at TEXT NOT NULL, payload TEXT NOT NULL
);'''


def due_week(now=None):
    reference = now or datetime.now(timezone.utc)
    if reference.tzinfo is None:
        raise ValueError('O relógio precisa informar o fuso horário.')
    local = reference.astimezone(BRASILIA)
    sunday = local.date() - timedelta(days=(local.weekday() + 1) % 7)
    if local.weekday() == 6 and local.hour < 9:
        sunday -= timedelta(days=7)
    return sunday - timedelta(days=6), sunday


def completed_week(state, now=None, reviewed_start=None):
    """Dispara por sessões salvas, não por inferência de conclusão das séries."""
    reference = now or datetime.now(timezone.utc)
    if reference.tzinfo is None:
        raise ValueError('O relógio precisa informar o fuso horário.')
    today = reference.astimezone(BRASILIA).date()
    routine_ids = {routine['id'] for routine in state['routines']}
    scheduled = state.get('schedule', [])
    required = Counter(entry['routine_id'] for entry in scheduled) if scheduled else Counter(routine_ids)
    if not required or set(required) - routine_ids:
        return None
    weeks = {}
    for session in state['sessions']:
        day = datetime.fromisoformat(session['date']).date()
        if session.get('origin') != 'real' or day > today:
            continue
        monday = day - timedelta(days=day.weekday())
        if session.get('routineId') in required:
            weeks.setdefault(monday, Counter())[session['routineId']] += 1
    eligible = [week for week, counts in weeks.items()
                if all(counts[key] >= count for key, count in required.items())]

    if reviewed_start:
        reviewed = datetime.fromisoformat(reviewed_start).date()
        if reviewed <= today:
            eligible.append(reviewed)
    if not eligible:
        return None
    start = max(eligible)
    return start, start + timedelta(days=6)


def records_signature(state):
    from .planning import digest
    return digest(state['sessions'])


def source_is_current(db, payload):
    """Detecta inclusões, correções e exclusões, inclusive em datas antigas."""
    from .tracker_storage import read_state
    expected = payload.get('weekly_records_signature')
    return expected is not None and expected == records_signature(read_state(db))


def schedule_weekly(db_path, now=None, *, when_complete=False, review_start=None, refresh_context=False):
    from .analysis import enqueue, timestamp
    from .profile import load_profile
    from .tracker_storage import read_state
    from .planning import candidates
    from .analysis_events import append_event
    start, end = due_week(now)
    if review_start is not None:
        start = date.fromisoformat(review_start)
        if start.weekday() != 0 or when_complete:
            raise ValueError('Revisão explícita exige segunda-feira e não usa gatilho por conclusão.')
        end = start + timedelta(days=6)
    profile = load_profile(db_path)
    with closing(connect(db_path)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        state = read_state(db)
        if when_complete:
            last = db.execute('SELECT MAX(week_start) FROM weekly_reviews').fetchone()[0]
            period = completed_week(state, now, reviewed_start=last)
            if period is None:
                return False
            start, end = period
        previous = db.execute('SELECT payload FROM weekly_reviews WHERE week_start=?', (start.isoformat(),)).fetchone()
        previous = json.loads(previous['payload']) if previous else None
        source_signature = records_signature({'sessions': [s for s in state['sessions'] if s['date'] <= end.isoformat()]})
        if previous is not None:
            if 'source_signature' not in previous and previous['analysis_ids']:
                sources = [db.execute('SELECT payload FROM workout_analyses WHERE id=?', (key,)).fetchone()
                           for key in previous['analysis_ids']]
                if all(row and json.loads(row['payload']).get('weekly_records_signature') == records_signature(state)
                       and json.loads(row['payload']).get('profile', {}).get('version') == profile['version'] for row in sources):
                    previous.update(source_signature=source_signature, profile_version=profile['version'], generation=0)
                    db.execute('UPDATE weekly_reviews SET payload=? WHERE week_start=?',
                               (json.dumps(previous, ensure_ascii=False), start.isoformat()))
            if (not refresh_context and previous.get('source_signature') == source_signature
                    and previous.get('profile_version') == profile['version']):
                return False

        if previous is None and (not state['sessions'] or min(s['date'] for s in state['sessions']) > end.isoformat()):
            return False
        recorded_end = min(end, (now or datetime.now(timezone.utc)).astimezone(BRASILIA).date()) if when_complete else end
        sessions = [s for s in state['sessions'] if start.isoformat() <= s['date'] <= recorded_end.isoformat()]
        summary = {'sessions': len(sessions), 'working_sets': 0, 'total_reps': 0,
                   'missing_rir': 0, 'by_muscle': {}, 'analysis_ids': [],
                   'source_signature': source_signature, 'profile_version': profile['version'],
                   'generation': previous.get('generation', 0) + 1 if previous else 1}
        for session in sessions:
            for exercise in session['exercises']:
                sets = working_sets(exercise)
                summary['working_sets'] += len(sets)
                summary['total_reps'] += sum(s['reps'] for s in sets)
                summary['missing_rir'] += sum(s['rir'] is None for s in sets)
                muscle = exercise.get('muscle', 'Other')
                summary['by_muscle'][muscle] = summary['by_muscle'].get(muscle, 0) + len(sets)
        summary['limitation'] = 'Séries registradas não medem recuperação, dor, técnica ou descanso realizado.'
        for analysis_id in previous['analysis_ids'] if previous else []:
            changed = db.execute("UPDATE workout_analyses SET status='superseded' WHERE id=? AND status!='superseded'",
                                 (analysis_id,)).rowcount
            if changed:
                append_event(db, analysis_id, 'superseded')
            db.execute("UPDATE training_proposals SET status='stale' WHERE analysis_id=? AND status='pending'", (analysis_id,))
        reviewed = set()
        for session in sessions:
            routine_key = session.get('routineId') or session['routine']
            if routine_key in reviewed or not profile['profile'].get('goal'):
                continue
            reviewed.add(routine_key)
            revision = 'weekly:' + start.isoformat() + ':' + session['id'] + ':' + str(summary['generation'])
            enqueue(db, state, session['id'], revision, profile, 'weekly', followup_end=recorded_end.isoformat())
            row = db.execute('SELECT id,payload FROM workout_analyses WHERE session_key=? AND revision=?',
                             (session['id'], revision)).fetchone()
            body = json.loads(row['payload'])
            body['review_week'] = start.isoformat()
            body['weekly_period'] = {'start': start.isoformat(), 'end': end.isoformat()}
            body['weekly_summary'] = summary.copy()
            body['weekly_records_signature'] = records_signature(state)

            body['recent_history'] = [s for s in state['sessions'] if s['date'] < session['date']]
            body['history_limit'] = len(body['recent_history'])
            body['latest_recorded_date'] = (max(s['date'] for s in state['sessions'])
                                            if any(s['date'] > end.isoformat() for s in state['sessions'])
                                            else session['date'])
            from .progression import progress_from_sessions
            body['progression'] = [progress_from_sessions([*body['recent_history'], session], e['name'])
                                   for e in session['exercises']]
            body['proposals'] = candidates(body)
            db.execute('UPDATE workout_analyses SET payload=? WHERE id=?',
                       (json.dumps(body, ensure_ascii=False), row['id']))
            summary['analysis_ids'].append(row['id'])
        db.execute('''INSERT INTO weekly_reviews VALUES (?,?,?,?) ON CONFLICT(week_start) DO UPDATE SET
                      payload=excluded.payload''',
                   (start.isoformat(), end.isoformat(), timestamp(), json.dumps(summary, ensure_ascii=False)))
        return True


def list_weekly(db_path):
    with closing(connect(db_path)) as db:
        results = []
        for row in db.execute('SELECT * FROM weekly_reviews ORDER BY week_start DESC LIMIT 20').fetchall():
            item = dict(row)
            item['summary'] = json.loads(item.pop('payload'))
            statuses = []
            item['analyses'] = []
            for analysis_id in item['summary']['analysis_ids']:
                analysis = db.execute('SELECT id,status,error,payload FROM workout_analyses WHERE id=?', (analysis_id,)).fetchone()
                status = analysis['status'] if analysis else 'failed'
                if analysis and json.loads(analysis['payload']).get('coach_review', {}).get('status') == 'failed':
                    status = 'failed'
                statuses.append(status)
                if analysis:
                    from .analysis import recovery_for
                    body = json.loads(analysis['payload'])
                    item['analyses'].append({'id': analysis['id'], 'routine': body['session']['routine'],
                        'status': analysis['status'], 'review': body.get('coach_review'),
                        'recovery': recovery_for(analysis['status'], body, analysis['error'])})
            item['status'] = ('failed' if 'failed' in statuses else 'pending' if any(s in ('queued', 'running') for s in statuses)
                              else 'superseded' if 'superseded' in statuses else 'completed' if statuses else 'no_data')
            results.append(item)
        return results
