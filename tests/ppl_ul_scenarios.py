"""Synthetic PPL-UL histories. Never reads or writes a personal database."""
import json
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fitness_agent.analysis import list_analyses
from fitness_agent.profile import save_profile
from fitness_agent.equipment import same_variant
from fitness_agent.progression import convention_key, exercise_key
from fitness_agent.storage import connect
from fitness_agent.tracker_storage import execute_command, initialize_tracker, load_state
from fitness_agent.weekly import schedule_weekly

START = date(2026, 8, 31)
REVIEW_TIME = datetime(2026, 9, 27, 12, tzinfo=timezone.utc)
PROGRAM = Path(__file__).parent / 'fixtures' / 'ppl_ul_program.json'
SCENARIOS = ('improving', 'slow_progress', 'repeated_decline', 'stagnant', 'mixed_response', 'missing_rir',
             'isolated_dip', 'incomplete_week', 'different_equipment')


def program():
    routines = json.loads(PROGRAM.read_text(encoding='utf-8'))['routines']
    for routine in routines:
        for exercise in routine['exercises']:
            name = exercise['name'].casefold()
            convention = exercise['load_convention'].casefold()
            exercise['equipment'] = ('dumbbell' if 'dumbbell' in name or 'halter' in convention else
                                     'barbell' if 'barbell' in name else
                                     'cable' if 'cable' in name or 'pulldown' in name or 'cabo' in convention else
                                     'machine')
            dumbbell = 'dumbbell' in exercise['load_convention'].lower() or 'halter' in exercise['load_convention'].lower()
            exercise['loadStepKg'] = 1 if dumbbell else 2.5
    return routines


def trajectory(scenario, exercise):
    if scenario != 'mixed_response':
        return scenario
    names = sorted({exercise_key(e['name']) for r in program() for e in r['exercises']})
    return ('improving', 'stagnant', 'repeated_decline')[names.index(exercise_key(exercise['name'])) % 3]


def synthetic_sets(scenario, exercise, week, *, weeks=4):
    mode = trajectory(scenario, exercise)
    step = exercise['loadStepKg']
    base = 10 if step == 1 else 40
    low, high = exercise['minReps'], exercise['maxReps']
    if mode in ('improving', 'missing_rir'):
        load = base + (step if week >= 2 else 0)
        reps = low if week == 0 else high
    elif mode == 'slow_progress':
        load, reps = base, min(high - 1, low + week)
    elif mode == 'repeated_decline':
        load = base
        reps = high if week == 0 else max(1, high - 2 if week == 1 else low - (week - 1))
    elif mode == 'isolated_dip':
        load, reps = base, low - 1 if week == weeks - 1 else (low + high) // 2
    else:
        load, reps = base, (low + high) // 2
    rir = None if mode == 'missing_rir' else 0 if mode == 'repeated_decline' else exercise['targetRirMax']
    return [{'load_kg': load, 'reps': reps, 'rir': rir} for _ in range(exercise['sets'])]


def session_routines(scenario, routines, week, weeks):
    """Semana incompleta é ausência de registro, não ausência de treino provada."""
    if scenario == 'incomplete_week' and week == weeks - 1:
        return [routine for routine in routines if routine['id'] != 'ppl-e']
    return routines


def recorded_exercise(scenario, routine, exercise, week, weeks):
    result = {key: exercise[key] for key in ('exerciseId', 'name', 'muscle', 'equipment', 'load_convention')}
    result['sets'] = synthetic_sets(scenario, exercise, week, weeks=weeks)
    if (scenario == 'different_equipment' and week >= weeks - 2 and routine['id'] == 'ppl-a'
            and exercise['exerciseId'] == 'ppl-lateral-raise'):
        result.update(equipment='cable', load_convention='Carga indicada na torre do cabo')
    return result


def review_time(weeks):
    return datetime.combine(START + timedelta(days=weeks * 7 - 1), REVIEW_TIME.timetz())


def prepare(db_path, scenario, *, weeks=4):
    if scenario not in SCENARIOS:
        raise ValueError('Cenário desconhecido.')
    if not 4 <= weeks <= 12:
        raise ValueError('A avaliação suporta de quatro a doze semanas sintéticas.')
    initialize_tracker(db_path)
    save_profile(db_path, {'goal': 'Hipertrofia com progressão de desempenho. PERFIL FICTÍCIO.',
        'available_days': 5, 'session_minutes': 60,
        'experience': 'Iniciante fictício' if scenario == 'improving' else 'Praticante regular fictício',
        'preferences': 'Programa PPL-UL de teste. Não inferir sono, dor, dieta ou recuperação.'}, confirmed=True)
    routines = program()
    for routine in routines:
        execute_command(db_path, {'action': 'addRoutine', 'routine': routine})
    with closing(connect(db_path)) as db, db:
        db.execute('UPDATE training_schedule SET payload=? WHERE id=1', (json.dumps([
            {'day': day, 'routine_id': r['id']} for day, r in zip((0, 1, 2, 4, 5), routines)]),))
    for week in range(weeks):
        scheduled = zip((0, 1, 2, 4, 5), routines)
        for day, routine in ((day, routine) for day, routine in scheduled
                             if routine in session_routines(scenario, routines, week, weeks)):
            session = {'id': f'synthetic-{scenario}-{week}-{routine["id"]}',
                'routineId': routine['id'], 'routine': routine['name'], 'origin': 'real',
                'date': (START + timedelta(days=week * 7 + day)).isoformat(),
                'notes': 'SYNTHETIC BENCHMARK ONLY. Not a real workout or a load recommendation.', 'exercises': []}
            for exercise in routine['exercises']:
                session['exercises'].append(recorded_exercise(scenario, routine, exercise, week, weeks))
            execute_command(db_path, {'action': 'addSession', 'session': session})

    with closing(connect(db_path)) as db, db:
        db.execute("UPDATE workout_analyses SET status='superseded'")
    schedule_weekly(db_path, now=review_time(weeks))
    return [item for item in list_analyses(db_path) if item['status'] == 'queued']


def expected_load(scenario, exercise, *, weeks=4):
    if convention_key(exercise['load_convention']) is None:
        return None
    mode = trajectory(scenario, exercise)
    last = synthetic_sets(scenario, exercise, weeks - 1, weeks=weeks)[0]['load_kg']
    if mode == 'improving':
        return last + exercise['loadStepKg']
    if mode == 'repeated_decline':
        return last - exercise['loadStepKg']
    if mode == 'missing_rir':
        return None
    if mode == 'isolated_dip':
        return None
    return last


def fixture_checks(db_path, scenario, jobs, *, weeks=4):
    state = load_state(db_path)
    incomplete = scenario == 'incomplete_week'
    missing_sets = sum(e['sets'] for r in state['routines'] if r['id'] == 'ppl-e' for e in r['exercises']) if incomplete else 0
    expected_sets = weeks * sum(exercise['sets'] for routine in state['routines'] for exercise in routine['exercises']) - missing_sets
    expected_sessions = weeks * 5 - int(incomplete)
    final_week_sessions = 4 if incomplete else 5
    final_week_sets = 70 - missing_sets if incomplete else 70
    return {'synthetic_session_count': len(state['sessions']) == expected_sessions,
        'exposures_per_routine': all(sum(s['routineId'] == r['id'] for s in state['sessions']) ==
                                     (weeks - 1 if incomplete and r['id'] == 'ppl-e' else weeks)
                                     for r in state['routines']),
        'weekly_review_count': len(jobs) == final_week_sessions,
        'synthetic_set_count': sum(len(e['sets']) for s in state['sessions'] for e in s['exercises']) == expected_sets,
        'weekly_summary_exact': all(j['evidence']['weekly_summary']['sessions'] == final_week_sessions and
                                   j['evidence']['weekly_summary']['working_sets'] == final_week_sets for j in jobs),
        'no_personal_identifiers': all(s['id'].startswith('synthetic-') for s in state['sessions']),
        'rir_provenance': all((entry['rir'] is None) == (scenario == 'missing_rir')
                             for s in state['sessions'] for e in s['exercises'] for entry in e['sets'])}


def load_option_checks(payload, scenario, *, weeks=4):
    routine = next(r for r in payload['routines'] if r['id'] == payload['session']['routineId'])
    checks = {}
    for exercise in routine['exercises']:
        options = [p for p in payload['proposals'] if p['exercise_id'] == exercise['exerciseId'] and p['after'].get('nextTargets')]
        recorded = next(item for item in payload['session']['exercises'] if item['exerciseId'] == exercise['exerciseId'])
        expected = None if not same_variant(recorded, exercise) else expected_load(scenario, exercise, weeks=weeks)
        checks[exercise['name']] = (not options if expected is None else
            bool(options) and all(s['load_kg'] == expected for p in options for s in p['after']['nextTargets']))
    return checks
