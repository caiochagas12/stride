"""Exportação semanal enxuta para a conversa manual com o JHONY."""
import json
import re
from contextlib import closing
from datetime import date, timedelta

from .equipment import equipment_of
from .exercise_names import english_exercise_name
from .progression import compare, progress_from_sessions, same_comparison_setup
from .storage import connect
from .tracker_storage import read_state


def review_period(state):
    by_letter = {}
    for routine in state['routines']:
        match = re.match(r'^([A-E])\s*[—–-]\s*', routine['name'])
        if match:
            by_letter.setdefault(match[1], []).append(routine['id'])
    if set(by_letter) != set('ABCDE'):
        return latest_real_week(state['sessions'])
    if any(len(ids) != 1 for ids in by_letter.values()):
        raise ValueError('Há mais de uma ficha para a mesma letra do ciclo A–E.')
    sequence = [by_letter[letter][0] for letter in 'ABCDE']
    sessions = sorted(
        (session for session in state['sessions'] if session.get('origin') == 'real'
         and session.get('routineId') in sequence),
        key=lambda session: (session['date'], session.get('createdAt', ''), session['id']),
    )
    end_index = next((index for index in reversed(range(len(sessions)))
                      if sessions[index]['routineId'] == sequence[-1]), None)
    if end_index is None:
        raise ValueError('Registre o treino E antes de preparar a revisão do JHONY.')
    start_index = end_index
    position = len(sequence) - 1
    while start_index > 0 and position > 0:
        previous_position = sequence.index(sessions[start_index - 1]['routineId'])
        if previous_position >= position:
            break
        start_index -= 1
        position = previous_position
    latest = sessions[start_index:end_index + 1]
    return date.fromisoformat(latest[0]['date']), date.fromisoformat(latest[-1]['date']), latest


def latest_real_week(sessions):
    real_sessions = [session for session in sessions if session.get('origin') == 'real']
    if not real_sessions:
        raise ValueError('Registre ao menos um treino real antes de preparar a revisão semanal do JHONY.')
    latest = max(real_sessions, key=lambda session: (session['date'], session['id']))
    latest_day = date.fromisoformat(latest['date'])
    start = latest_day - timedelta(days=latest_day.weekday())
    end = start + timedelta(days=6)
    week_sessions = sorted(
        (session for session in real_sessions if start.isoformat() <= session['date'] <= end.isoformat()),
        key=lambda session: (session['date'], session['id']),
    )
    return start, end, week_sessions


def closed_cycle_id(state):
    """Identifica o fechamento pelo registro do E, mesmo se sua data for corrigida."""
    if not all(any(re.match(rf'^{letter}\s*[—–-]', routine['name'])
                   for routine in state['routines']) for letter in 'ABCDE'):
        return None
    try:
        _, _, sessions = review_period(state)
    except ValueError:
        return None
    return sessions[-1]['id']


def current_rests(routines):
    by_routine = {
        (routine['id'], exercise['exerciseId']): exercise['restSeconds']
        for routine in routines
        for exercise in routine['exercises']
        if exercise.get('restSeconds')
    }
    by_exercise = {}
    for routine in routines:
        for exercise in routine['exercises']:
            if exercise.get('restSeconds'):
                name = english_exercise_name(exercise['name'])
                by_exercise.setdefault(name, set()).add(exercise['restSeconds'])
    unique_by_exercise = {
        name: next(iter(rests))
        for name, rests in by_exercise.items()
        if len(rests) == 1
    }
    return by_routine, unique_by_exercise


def rest_in_routine(routine, exercise):
    for candidate in routine.get('exercises', []):
        if candidate.get('exerciseId') == exercise.get('exerciseId'):
            return candidate.get('restSeconds')
    name = english_exercise_name(exercise['name'])
    matches = {candidate.get('restSeconds') for candidate in routine.get('exercises', [])
               if candidate.get('restSeconds') and english_exercise_name(candidate['name']) == name}
    return next(iter(matches)) if len(matches) == 1 else None


def archived_routine(db, routine_id, session_date):
    rows = db.execute(
        "SELECT payload FROM tracker_archive WHERE source_key=? AND kind IN ('routine_revision', 'routine_removed', 'legacy_routine') "
        "AND substr(archived_at, 1, 10) >= ? ORDER BY archived_at ASC",
        (routine_id, session_date),
    ).fetchall()
    for row in rows:
        routine = json.loads(row['payload'])
        if isinstance(routine, dict) and isinstance(routine.get('exercises'), list):
            return routine
    return None


def rest_for(session, exercise, rests, db):
    historic = archived_routine(db, session.get('routineId', ''), session['date'])
    if historic:
        rest = rest_in_routine(historic, exercise)
        if rest is not None:
            return rest
    by_routine, by_exercise = rests
    exact = by_routine.get((session.get('routineId'), exercise.get('exerciseId')))
    if exact is not None:
        return exact
    return by_exercise.get(english_exercise_name(exercise['name']))


def workout_data(session, rests, db):
    """Mantém somente o que foi registrado na execução da semana."""
    exercises = []
    for exercise in session['exercises']:
        item = {
            'exercise': exercise['name'],
            'muscle': exercise.get('muscle', 'Other'),
            'equipment': equipment_of(exercise),
            'load_convention': exercise['load_convention'],
            'sets': exercise['sets'],
        }
        rest = rest_for(session, exercise, rests, db)
        if rest is not None:
            item['rest_seconds'] = rest
            item['rest_completed'] = True
        for field in ('warmup_done', 'preparation_done', 'superset_group'):
            if field in exercise:
                item[field] = exercise[field]
        exercises.append(item)
    result = {'date': session['date'], 'workout': session['routine'], 'exercises': exercises}
    if session.get('cardio'):
        result['cardio'] = session['cardio']
    return result


def cycle_history(state, sessions, start):
    names = dict.fromkeys(exercise['name'] for session in sessions for exercise in session['exercises'])
    history = [session for session in state['sessions']
               if session.get('origin') == 'real' and session['date'] < start.isoformat()]
    result = {}
    for name in names:
        previous = progress_from_sessions(history, name)
        current = progress_from_sessions(sessions, name)
        comparisons = []
        for group in current['groups']:
            for entry in group['exposures']:
                matches = [
                    compare(baseline, entry)
                    for old_group in previous['groups']
                    if (old_group['convention_key'], old_group['equipment']) ==
                       (group['convention_key'], group['equipment'])
                    for baseline in old_group['exposures']
                    if same_comparison_setup(baseline, entry)
                ]
                if matches:
                    recent = matches[-3:] if len(matches) > 3 else matches[1:]
                    comparisons.append({
                        'current_date': entry['date'], 'routine': entry['routine'],
                        'position': entry['position'], 'total_reps': entry['total_reps'],
                        'comparable_history_count': len(matches),
                        'oldest': matches[0], 'recent_comparisons': recent,
                    })
        result[name] = comparisons
    return result


def build_packet(db_path):
    """Monta os treinos reais da última semana registrada, sem gravar no banco."""
    with closing(connect(db_path)) as db:
        state = read_state(db)
        start, end, sessions = review_period(state)
        rests = current_rests(state['routines'])
        weekly_data = {
            'week_start': start.isoformat(),
            'week_end': end.isoformat(),
            'training_days': len({session['date'] for session in sessions}),
            'workouts': [workout_data(session, rests, db) for session in sessions],
            'comparable_exercise_history': cycle_history(state, sessions, start),
        }
        if re.match(r'^E\s*[—–-]', sessions[-1]['routine']):
            recorded = {session['routine'][0] for session in sessions}
            weekly_data['workouts_without_record'] = [letter for letter in 'ABCDE' if letter not in recorded]
            weekly_data['workout_status'] = {
                letter: 'recorded' if letter in recorded else 'missed' for letter in 'ABCDE'
            }
        from .analysis import review_payload
        from .jhony_import import response_contract, weekly_facts
        from .profile import load_profile
        from .recording_analysis import working_sets
        sets = [entry for session in sessions for exercise in session['exercises']
                for entry in working_sets(exercise)]
        weekly_data['totals'] = {
            'working_sets': len(sets),
            'repetitions': sum(entry['reps'] for entry in sets),
            'rir_zero_sets': sum(entry.get('rir') == 0 for entry in sets),
            'rir_missing_sets': sum(entry.get('rir') is None for entry in sets),
        }
        latest = max(sessions, key=lambda session: (session['date'], session['id']))
        payload = review_payload(db, state, latest['id'], 'jhony-packet', load_profile(db_path),
                                 'jhony_packet', followup_end=end.isoformat())
        contract = response_contract(payload, weekly_facts(start, end, sessions))
        weekly_data['response_contract'] = contract
    return {
        'week': {
            'start': start.isoformat(),
            'end': end.isoformat(),
            'workouts': len(sessions),
            'training_days': len({session['date'] for session in sessions}),
        },
        'text': 'JHONY WEEKLY REVIEW DATA v1\n\n' + json.dumps(
            weekly_data, ensure_ascii=False, separators=(',', ':'),
        ),
    }
