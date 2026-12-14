"""Fila persistente de análises. Nenhuma decisão do modelo escreve nas fichas."""
import json
import threading
import time
from urllib.error import HTTPError, URLError
from contextlib import closing
from datetime import date, timedelta, datetime, timezone
from .equipment import EQUIPMENT_GUIDE
from .storage import connect
from .planning import candidates, store_proposal
from .progression import progress_from_sessions
from .measurements import read_measurements
from .recording_analysis import strength_session, recording_context
from .analysis_events import SCHEMA as EVENT_SCHEMA, append_event, record_event, timeline

SCHEMA = '''CREATE TABLE IF NOT EXISTS workout_analyses (
    id INTEGER PRIMARY KEY,
    session_key TEXT NOT NULL,
    revision TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('queued','running','completed','failed','superseded')),
    created_at TEXT NOT NULL,
    payload TEXT NOT NULL,
    answer TEXT,
    error TEXT,
    UNIQUE(session_key, revision)
);''' + EVENT_SCHEMA


RETRY_DELAYS = (60, 300, 900)


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def transient_ollama_error(error):
    """Inspect transport causes without treating every model failure as an outage."""
    seen = set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        if isinstance(error, HTTPError):
            return error.code in (408, 429, 500, 502, 503, 504)
        if isinstance(error, (URLError, ConnectionError, TimeoutError)):
            return True
        error = error.__cause__ or error.__context__
    return False


def failure_recovery(payload, error, now):
    previous = payload.get('recovery', {})
    attempts = previous.get('attempts', 0) + 1
    transient = transient_ollama_error(error)
    retry = transient and attempts <= len(RETRY_DELAYS)
    return {
        'state': ('waiting_ollama' if attempts == 1 else 'retry_scheduled') if retry else 'needs_attention',
        'attempts': attempts,
        'next_attempt_at': (now + timedelta(seconds=RETRY_DELAYS[attempts - 1])).isoformat() if retry else None,
        'last_error': f'{type(error).__name__}: {error}'[:240],
        'error_kind': 'ollama_unavailable' if transient else 'invalid_response' if isinstance(error, (ValueError, TypeError, KeyError)) else 'internal_error',
    }


def recover_interrupted(db_path):
    """A stopped process resumes the same job, preserving any retry deadline."""
    with closing(connect(db_path)) as db, db:
        for row in db.execute("SELECT id,payload FROM workout_analyses WHERE status='running'").fetchall():
            payload = json.loads(row['payload'])
            previous = payload.get('recovery', {})
            attempts = previous.get('attempts', 0) + 1
            exhausted = attempts > len(RETRY_DELAYS)
            payload['recovery'] = {
                'state': 'needs_attention' if exhausted else 'retry_scheduled',
                'attempts': attempts,
                'next_attempt_at': None if exhausted else previous.get('next_attempt_at'),
                'last_error': 'O processamento foi interrompido antes de concluir.',
                'error_kind': 'interrupted',
            }
            db.execute("UPDATE workout_analyses SET status=?,payload=? WHERE id=? AND status='running'",
                       ('failed' if exhausted else 'queued', json.dumps(payload, ensure_ascii=False), row['id']))
            append_event(db, row['id'], 'needs_attention' if exhausted else 'interrupted', attempt=attempts)


def recovery_for(status, payload, error=None):
    recovery = payload.get('recovery')
    if recovery is not None:
        return recovery
    review = payload.get('coach_review', {})
    if status == 'failed' or (status == 'completed' and review.get('status') == 'failed'):
        return {'state': 'needs_attention', 'attempts': 0, 'next_attempt_at': None,
                'last_error': error or review.get('validation_error') or 'A análise anterior não foi concluída.',
                'error_kind': 'unknown'}
    return None


def suggestions(payload):
    session = payload['session']
    routine = next((r for r in payload['routines'] if r['id'] == session.get('routineId')
                    or r['name'].casefold() == session['routine'].casefold()), None)
    below = 0
    if routine:
        targets = {e['name'].casefold(): e.get('targetRirMin') for e in routine['exercises']}
        for exercise in session['exercises']:
            target = targets.get(exercise['name'].casefold())
            if target is not None:
                below += sum(s['rir'] is not None and s['rir'] < target for s in exercise['sets'])
    options = {'maintain': 'Manter a ficha por enquanto. As comparações são de registros; não confirmam platô, técnica ou recuperação.'}
    if below:
        options['review_effort'] = (f'Revisar o esforço antes de aumentar a carga: {below} séries ficaram com RIR abaixo '
            'do mínimo prescrito na ficha correspondente. RIR 0 significa nenhuma repetição restante, não boa recuperação. '
            'Conferir a calibração da carga para respeitar o alvo; não alterar a ficha automaticamente.')
    return options


def review_payload(db, state, session_key, revision, profile, trigger='workout', *, followup_end=None):
    recorded_session = next(s for s in state['sessions'] if s['id'] == session_key)
    session = strength_session(recorded_session)

    history = [strength_session(s) for s in state['sessions'] if s['date'] <= session['date'] and s['id'] != session_key][:12]
    totals = {}
    rir_counts = {}
    for exercise in session['exercises']:
        group = totals.setdefault(exercise.get('muscle', 'Other'), {'sets': 0, 'reps': 0, 'missing_rir': 0})
        group['sets'] += len(exercise['sets'])
        group['reps'] += sum(s['reps'] for s in exercise['sets'])
        group['missing_rir'] += sum(s['rir'] is None for s in exercise['sets'])
        for work_set in exercise['sets']:
            key = 'unknown' if work_set['rir'] is None else format(work_set['rir'], 'g')
            rir_counts[key] = rir_counts.get(key, 0) + 1
    payload = {'profile': profile, 'session': session, 'routines': state['routines'],
               'trigger': trigger,
               'review_week': (date.today() - timedelta(days=date.today().weekday())).isoformat(),
               'schedule': state.get('schedule', []),
               'latest_recorded_date': max(s['date'] for s in state['sessions']),
               'recent_history': history, 'history_limit': 12,
               'by_muscle': totals,
               'rir_counts': rir_counts,
               'working_sets': sum(g['sets'] for g in totals.values()),
               'total_reps': sum(g['reps'] for g in totals.values())}
    context = recording_context(recorded_session)
    if context:
        payload['recording_context'] = context
        payload['recorded_session'] = recorded_session
    source = db.execute('SELECT s.import_key FROM sessions s JOIN session_details d ON d.session_id=s.id WHERE d.external_id=?', (session_key,)).fetchone()
    payload['source_revision'] = source['import_key'] if source else revision
    payload['weight_measurements'] = [{'date': item['date'], 'kg': item['value']}
                                      for item in read_measurements(db)['weight']]
    payload['progression'] = [progress_from_sessions([*history, session], e['name']) for e in session['exercises']]
    decisions = db.execute("SELECT id,status,payload FROM training_proposals WHERE status IN ('approved','rejected') ORDER BY id DESC LIMIT 30").fetchall()
    payload['previous_decisions'] = [{**dict(row), 'payload': json.loads(row['payload'])} for row in decisions]
    from .followups import evaluate_followups, intervention_summary
    approved = db.execute("SELECT id,status,payload,decided_at FROM training_proposals WHERE status IN ('approved','reverted')").fetchall()
    decisions = [{**dict(row), 'payload': json.loads(row['payload'])} for row in approved]
    from .intervention_options import trial_followups
    payload['plan_trials'] = trial_followups(state['sessions'], decisions, followup_end or session['date'])
    payload['followups'] = evaluate_followups(session, decisions)
    payload['interventions'] = intervention_summary(state['sessions'], decisions, '0001-01-01', followup_end or session['date'])
    from .coaching_context import goal_evidence
    from .nutrition import report
    payload['goal_tracking'] = goal_evidence(profile,
        report(db.execute('PRAGMA database_list').fetchone()['file'], reference=date.fromisoformat(followup_end or session['date'])),
        payload['progression'])
    payload['proposals'] = candidates(payload)
    return payload


def enqueue(db, state, session_key, revision, profile, trigger='workout', *, followup_end=None):
    existing = db.execute('SELECT id,status FROM workout_analyses WHERE session_key=? AND revision=?',
                          (session_key, revision)).fetchone()
    if existing and existing['status'] != 'superseded':
        return
    payload = review_payload(db, state, session_key, revision, profile, trigger, followup_end=followup_end)
    old_jobs = db.execute("SELECT id FROM workout_analyses WHERE session_key=? AND status!='superseded'", (session_key,)).fetchall()
    db.execute("UPDATE workout_analyses SET status='superseded' WHERE session_key=?", (session_key,))
    for old in old_jobs:
        append_event(db, old['id'], 'superseded')
    db.execute("""UPDATE training_proposals SET status='stale' WHERE status='pending'
        AND analysis_id IN (SELECT id FROM workout_analyses WHERE session_key=?)""", (session_key,))
    if existing:
        db.execute("UPDATE workout_analyses SET status='queued',created_at=?,payload=?,answer=NULL,error=NULL WHERE id=?",
                   (timestamp(), json.dumps(payload, ensure_ascii=False), existing['id']))
        append_event(db, existing['id'], 'queued')
        return
    inserted = db.execute('INSERT INTO workout_analyses(session_key,revision,status,created_at,payload) VALUES (?,?,\'queued\',?,?)',
               (session_key, revision, timestamp(), json.dumps(payload, ensure_ascii=False)))
    append_event(db, inserted.lastrowid, 'queued')


def list_analyses(db_path):
    with closing(connect(db_path)) as db:
        rows = db.execute('''SELECT id,session_key,status,created_at,answer,error,payload
            FROM workout_analyses WHERE status IN ('queued','running','failed')
            OR id IN (SELECT id FROM workout_analyses WHERE status!='superseded' ORDER BY id DESC LIMIT 20)
            ORDER BY id DESC''').fetchall()
    results = []
    for row in rows:
        item = dict(row)
        payload = json.loads(item.pop('payload'))
        item['routine'] = payload['session']['routine']
        item['date'] = payload['session']['date']
        item['evidence'] = payload
        item['review'] = payload.get('coach_review')
        if (item['review'] and item['review'].get('status') == 'completed'
                and item['review'].get('review_scope') != 'historical_records'):
            from .review_presentation import maintenance_notes
            item['review'] = {**item['review'], 'maintenance_notes': maintenance_notes(payload)}
        item['recovery'] = recovery_for(item['status'], payload, item['error'])

        from .review_presentation import recorded_facts
        item['recorded_facts'] = recorded_facts(payload)
        with closing(connect(db_path)) as events_db:
            item['events'] = timeline(events_db, item['id'])
        results.append(item)
    return results


def retry_analysis(db_path, analysis_id):
    if type(analysis_id) is not int:
        raise ValueError('Análise inválida.')
    from .profile import load_profile
    from .tracker_storage import read_state
    from .planning import digest
    profile = load_profile(db_path)
    refresh_week = None
    with closing(connect(db_path)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT status,payload,session_key FROM workout_analyses WHERE id=?', (analysis_id,)).fetchone()
        wide_failed = row and row['status'] == 'completed' and json.loads(row['payload']).get('coach_review', {}).get('status') == 'failed'
        payload = json.loads(row['payload']) if row else {}
        if not row or not (row['status'] == 'failed' or wide_failed):
            raise ValueError('Só análises que falharam podem ser reenviadas.')
        state = read_state(db)
        outdated = (payload['profile']['version'] != profile['version']
                    or payload['routines'] != state['routines']
                    or payload.get('schedule', []) != state['schedule'])
        if outdated:
            if payload.get('weekly_period'):
                refresh_week = payload['weekly_period']['start']
            else:
                if not any(s['id'] == row['session_key'] for s in state['sessions']):
                    raise ValueError('O treino desta análise não existe mais. Consulte a revisão atual.')
                revision = 'retry-context:' + digest([analysis_id, profile['version'], state])
                enqueue(db, state, row['session_key'], revision, profile, payload.get('trigger', 'workout'))
                return
        payload.pop('recovery', None)
        if wide_failed:
            payload.pop('coach_review', None)
        if refresh_week is None:
            db.execute("UPDATE workout_analyses SET status='queued',error=NULL,payload=? WHERE id=?",
                       (json.dumps(payload, ensure_ascii=False), analysis_id))
            append_event(db, analysis_id, 'queued')
    if refresh_week is not None:
        from .weekly import schedule_weekly
        schedule_weekly(db_path, review_start=refresh_week, refresh_context=True)


def schedule_review(db_path, trigger='weekly', today=None):
    """Uma avaliação por semana/contexto/última sessão, sem depender de prompt."""
    from .tracker_storage import read_state
    from .profile import load_profile
    from .coach_review import signature
    reference = today or date.today()
    week = (reference - timedelta(days=reference.weekday())).isoformat()
    profile = load_profile(db_path)
    with closing(connect(db_path)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        state = read_state(db)
        if not state['sessions'] or not profile['profile'].get('goal'):
            return False
        current = state['sessions'][0]
        rows = db.execute("SELECT status,payload FROM workout_analyses WHERE session_key=? AND status!='superseded' ORDER BY id DESC", (current['id'],)).fetchall()
        for row in rows:
            body = json.loads(row['payload'])
            if (body.get('review_week') == week and body['profile']['version'] == profile['version']
                    and (row['status'] in ('queued', 'running') or body.get('coach_review') is not None)):
                return False
        revision = 'review:' + signature([week, profile['version'], current['id'], current])
        enqueue(db, state, current['id'], revision, profile, trigger)
        row = db.execute('SELECT id,payload FROM workout_analyses WHERE session_key=? AND revision=?', (current['id'], revision)).fetchone()
        body = json.loads(row['payload']); body['review_week'] = week
        db.execute('UPDATE workout_analyses SET payload=? WHERE id=?', (json.dumps(body, ensure_ascii=False), row['id']))
        return True


def process_next(db_path, backend=None, reviewer=None, *, structured_review=True, now=None):
    reference = now or datetime.now(timezone.utc)
    if reference.tzinfo is None:
        raise ValueError("O relógio precisa informar o fuso horário.")
    if backend is None:
        from .agent import ollama_selection, ollama_review
        backend = ollama_selection
        reviewer = reviewer or ollama_review
    with closing(connect(db_path)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        queued = db.execute("SELECT * FROM workout_analyses WHERE status='queued' ORDER BY id").fetchall()
        row = next((job for job in queued if not (deadline := json.loads(job['payload']).get('recovery', {}).get('next_attempt_at'))
                    or datetime.fromisoformat(deadline) <= reference), None)
        if row is None:
            return False
        db.execute("UPDATE workout_analyses SET status='running' WHERE id=?", (row['id'],))
        append_event(db, row['id'], 'running')
    try:
        payload = json.loads(row['payload'])
        options = suggestions(payload)
        from .model_context import progression_context
        proposals = payload.get('proposals', [])
        options.update({p['option_key']: p['reason'] for p in proposals})
        messages = [
            {'role': 'system', 'content': (
                'Selecione uma sugestão do catálogo validado pelo Python para revisar um treino. '
                'Responda APENAS JSON: {"suggestion_id":"id da opção"}. '
                'Não acrescente texto, interpretação ou campos. Priorize uma opção change_ quando disponível; '
                'senão priorize review_effort quando disponível; '
                'caso contrário maintain. Não execute mudanças. /no_think' + EQUIPMENT_GUIDE)},
            {'role': 'user', 'content': json.dumps({'options': options,
                'profile': payload['profile'], 'working_sets': payload['working_sets'],
                'total_reps': payload['total_reps'], 'rir_counts': payload['rir_counts'],
                'progression': progression_context(payload.get('progression', []))}, ensure_ascii=False, separators=(',', ':'))},
        ]
        historical = payload['session']['date'] < payload.get('latest_recorded_date', payload['session']['date'])
        selected = {'suggestion_id': 'maintain'}
        for attempt in range(0 if historical else 2):
            record_event(db_path, row['id'], 'selection_requested', attempt=attempt + 1)
            response = backend(messages, [], 'qwen3:4b')
            record_event(db_path, row['id'], 'selection_validating', attempt=attempt + 1)
            try:
                selected = json.loads(response.get('content', ''))
                if (not isinstance(selected, dict) or set(selected) != {'suggestion_id'}
                        or not isinstance(selected['suggestion_id'], str)
                        or selected['suggestion_id'] not in options or response.get('tool_calls')):
                    raise ValueError('O modelo não devolveu uma sugestão permitida.')
                record_event(db_path, row['id'], 'selection_verified', attempt=attempt + 1)
                break
            except (ValueError, TypeError, KeyError) as exc:
                record_event(db_path, row['id'], 'selection_rejected', attempt=attempt + 1)
                if attempt:
                    raise
                messages.extend([
                    {'role': 'assistant', 'content': str(response.get('content', ''))},
                    {'role': 'user', 'content': f'Resposta bloqueada pelo validador: {exc}. Corrija usando somente o JSON suggestion_id e uma opção do catálogo original.'},
                ])
        answer = (f"Treino registrado: {payload['working_sets']} séries e {payload['total_reps']} repetições.\n"
                  f"Séries com RIR 0: {payload['rir_counts'].get('0', 0)}.\n\n"
                  + options[selected['suggestion_id']]
                  + '\n\nSugestão para revisão; nenhuma mudança aplicada. Sono, dor e recuperação não foram avaliados.')
        if payload.get('weekly_period'):
            period = payload['weekly_period']
            summary = payload['weekly_summary']
            answer = (f"Revisão semanal {period['start']} a {period['end']}: "
                      f"{summary['sessions']} treinos, {summary['working_sets']} séries e "
                      f"{summary['total_reps']} repetições. Ficha avaliada: {payload['session']['routine']}.")
        if reviewer is not None:
            from .coach_review import review_plan
            try:
                review = review_plan(payload, reviewer, structured=structured_review,
                    observer=lambda stage, attempt: record_event(db_path, row['id'], stage, attempt=attempt))
                full = review.pop('proposal')
                payload['coach_review'] = {'status': 'completed', **review}
                if full:

                    proposals = [full]
                    answer = (f"Treino registrado: {payload['working_sets']} séries e {payload['total_reps']} repetições.\n"
                              'A revisão do planejamento gerou uma proposta para sua aprovação.')
            except Exception as exc:
                if transient_ollama_error(exc):
                    raise
                payload['recovery'] = failure_recovery(payload, exc, now or datetime.now(timezone.utc))
                payload['coach_review'] = {'status': 'failed', 'decision': 'insufficient_data',
                    'validation_error': f'{type(exc).__name__}: {exc}'[:240],
                    'hypothesis': 'A revisão ampla não passou na validação. Nenhuma mudança foi aplicada.',
                    'uncertainties': ['A análise específica continua disponível; a avaliação do plano completo precisa ser refeita.']}
        if payload.get('coach_review', {}).get('status') != 'failed':
            payload.pop('recovery', None)
        with closing(connect(db_path)) as db, db:
            changed = db.execute("UPDATE workout_analyses SET status='completed',answer=?,payload=?,error=NULL WHERE id=? AND status='running'",
                                 (answer, json.dumps(payload, ensure_ascii=False), row['id'])).rowcount
            if changed:
                append_event(db, row['id'], 'needs_attention' if payload.get('coach_review', {}).get('status') == 'failed' else 'completed')
                for proposal in proposals:
                    store_proposal(db, row['id'], proposal)
    except Exception as exc:
        recovery = failure_recovery(payload, exc, now or datetime.now(timezone.utc))
        payload['recovery'] = recovery
        status = 'queued' if recovery['next_attempt_at'] else 'failed'
        with closing(connect(db_path)) as db, db:
            changed = db.execute("UPDATE workout_analyses SET status=?,error=?,payload=? WHERE id=? AND status='running'",
                       (status, 'A análise não foi concluída. Seu treino permanece salvo.',
                        json.dumps(payload, ensure_ascii=False), row['id'])).rowcount
            if changed:
                append_event(db, row['id'], 'retry_scheduled' if recovery['next_attempt_at'] else 'needs_attention',
                             attempt=recovery['attempts'], next_attempt_at=recovery['next_attempt_at'])
    return True


class AnalysisWorker:
    def __init__(self, db_path):
        self.db_path = db_path
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)

    def start(self):
        recover_interrupted(self.db_path)
        self.thread.start()

    def run(self):
        next_review = 0
        while not self.stop.is_set():
            try:
                if time.monotonic() >= next_review:
                    from .weekly import schedule_weekly
                    schedule_weekly(self.db_path, when_complete=True)
                    next_review = time.monotonic() + 60
                if process_next(self.db_path):
                    continue
            except Exception:
                pass
            self.stop.wait(1)
