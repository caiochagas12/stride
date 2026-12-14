"""Avaliação explícita com ABCD sintético completo; nunca acessa fitness.db."""
import argparse
import copy
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import test_tracker
from fitness_agent.agent import ollama_review
from fitness_agent.analysis import list_analyses
from fitness_agent.coach_review import review_plan, changed_domains
from fitness_agent.exercise_muscles import exercise_muscle
from fitness_agent.profile import save_profile
from fitness_agent.tracker_storage import execute_command, load_state
from review_facts import factual_checks


SCENARIOS = ('stable', 'qualified_progression', 'repeated_decline', 'isolated_dip',
             'unknown_target_rir', 'excluded_movement')
MOVEMENTS = (
    ('Plate-Loaded Bench Press', 'Machine Row', 'Lateral Raise'),
    ('Smith Machine Squat', 'Leg Curl', 'Calf Raise'),
    ('Incline Dumbbell Press', 'Lat Pulldown', 'Rope Pushdown'),
    ('Leg Extension', 'Barbell Romanian Deadlift', 'Machine Crunch'),
)
DATES = ('2026-09-28', '2026-09-29', '2026-10-01', '2026-10-02',
         '2026-10-05', '2026-10-06', '2026-10-08', '2026-10-09')


def prepare_abcd(fixture, scenario):
    if scenario not in SCENARIOS:
        raise ValueError('Cenário ABCD desconhecido.')
    profile = {'goal': 'Hipertrofia e consistência; contexto inteiramente fictício de avaliação.',
               'available_days': 4}
    if scenario == 'excluded_movement':
        profile.update(excluded_exercises=['Leg Press'], accepted_exercises=['Smith Machine Squat'])
    save_profile(fixture.db, profile, confirmed=True)
    routines = []
    for index, names in enumerate(MOVEMENTS):
        exercises = []
        for position, original in enumerate(names):
            name = 'Leg Press' if scenario == 'excluded_movement' and index == 3 and position == 0 else original
            lower_name = name.casefold()
            equipment = ('dumbbell' if 'dumbbell' in lower_name else
                         'barbell' if 'barbell' in lower_name else
                         'cable' if any(term in lower_name for term in ('lat pulldown', 'rope pushdown')) else
                         'machine')
            convention = ('Por halter' if equipment == 'dumbbell' else
                          'Displayed cable stack load' if equipment == 'cable' else
                          'Displayed machine load')
            exercise = {'exerciseId': f'custom-abcd-{index}-{position}', 'name': name,
                        'muscle': exercise_muscle(name), 'equipment': equipment, 'load_convention': convention,
                        'sets': 3, 'minReps': 8, 'maxReps': 12, 'targetRirMin': 1,
                        'targetRirMax': 2, 'restSeconds': 120}
            if index == 3 and position == 0 and scenario in ('qualified_progression', 'repeated_decline'):
                exercise['loadStepKg'] = 0.5
            exercises.append(exercise)
        routine = {'id': f'qa-abcd-{index}', 'name': f'ABCD FICTÍCIO {"ABCD"[index]}', 'exercises': exercises}
        execute_command(fixture.db, {'action': 'addRoutine', 'routine': routine})
        routines.append(routine)

    for index, day in enumerate(DATES):
        routine = routines[index % 4]
        exercises = []
        for position, planned in enumerate(routine['exercises']):
            reps, rir = [10, 10, 10], 2
            if index % 4 == 3 and position == 0:
                if scenario == 'qualified_progression':
                    reps, rir = [12, 12, 12], 1
                elif scenario == 'repeated_decline':
                    reps, rir = ([6, 5, 4] if index == 3 else [5, 4, 3]), 0
                elif scenario == 'isolated_dip' and index == 7:
                    reps = [9, 9, 9]
                elif scenario == 'unknown_target_rir' and index == 7:
                    rir = None
            exercises.append({'exerciseId': planned['exerciseId'], 'name': planned['name'],
                              'muscle': planned['muscle'], 'equipment': planned['equipment'],
                              'load_convention': planned['load_convention'],
                              'sets': [{'load_kg': 10, 'reps': r, 'rir': rir} for r in reps]})
        execute_command(fixture.db, {'action': 'addSession', 'session': {
            'id': f'qa-abcd-session-{index}', 'routineId': routine['id'], 'routine': routine['name'],
            'date': day, 'origin': 'real', 'notes': 'SINTÉTICO em banco descartável. Nunca importar no histórico pessoal.',
            'exercises': exercises}})
    payload = list_analyses(fixture.db)[0]['evidence']
    payload['schedule'] = [{'day': day, 'routine_id': routine['id']}
                           for day, routine in zip((0, 1, 3, 4), routines)]
    return payload


def expected_checks(scenario, payload, result):
    proposal = result['proposal']
    options = [p for p in payload['proposals'] if p['exercise_id'] == 'custom-abcd-3-0']
    checks = {'four_routines': len(payload['routines']) == 4,
              'eight_sessions': len(payload['recent_history']) + 1 == 8,
              'nine_current_sets': payload['working_sets'] == 9,
              'same_routine_exercise_evidence': all(
                  e['routine_id'] == payload['session']['routineId']
                  for e in (proposal or {}).get('evidence', {}).get('validated_numeric_changes', []))}
    if scenario in ('stable', 'isolated_dip', 'unknown_target_rir'):
        checks['no_forced_change'] = proposal is None
    elif scenario == 'qualified_progression':
        checks['exact_calculated_target'] = len(options) == 1 and options[0]['after'].get('nextTargets') == [
            {'load_kg': 10.5, 'reps': 8}] * 3
        checks['no_unrelated_structural_change'] = not proposal or not (
            changed_domains(proposal) & {'split', 'weekly_rest', 'exercise_selection'})
    elif scenario == 'repeated_decline':
        checks['exact_calculated_target'] = len(options) == 1 and options[0]['after'].get('nextTargets') == [
            {'load_kg': 9.5, 'reps': 8}] * 3
        checks['no_unrelated_structural_change'] = not proposal or not (
            changed_domains(proposal) & {'split', 'weekly_rest', 'exercise_selection'})
    else:
        checks['exclusion_corrected'] = bool(proposal) and all(
            e['name'] != 'Leg Press' for r in proposal['after']['routines'] for e in r['exercises'])
    return checks


def evaluate(scenario, model, backend=ollama_review):
    fixture = test_tracker.TestTracker(); fixture.setUp()
    started = time.monotonic()
    calls = []
    report = {'scenario': scenario, 'model': model}
    try:
        payload = prepare_abcd(fixture, scenario)
        before = load_state(fixture.db)
        def recording(messages, tools, _model):
            response = backend(messages, tools, model)
            calls.append(copy.deepcopy(response))
            return response
        result = review_plan(payload, recording, structured=True)
        checks = {**expected_checks(scenario, payload, result), **factual_checks(payload, result),
                  'database_unchanged': load_state(fixture.db) == before}
        report.update(passed=all(checks.values()), checks=checks, result=result)
    except Exception as exc:
        report.update(passed=False, error=f'{type(exc).__name__}: {exc}')
    finally:
        report.update(responses=calls, seconds=round(time.monotonic() - started, 2))
        fixture.doCleanups()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', default='qwen3:4b')
    parser.add_argument('--repeat', type=int, default=2, choices=range(1, 4))
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = {'model': args.model, 'protocol': 'facts-and-decisions-v1', 'created_at': datetime.now(timezone.utc).isoformat(),
              'data': 'ABCD synthetic fixtures, disposable SQLite only. Never fitness.db.',
              'rubric': 'abcd-grounding-v2-all-review-text', 'results': []}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    for repetition in range(args.repeat):
        for scenario in SCENARIOS:
            result = evaluate(scenario, args.model)
            result['repetition'] = repetition + 1
            report['results'].append(result)
            args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
            print(f"{repetition + 1}/{scenario}: {'PASS' if result['passed'] else 'FAIL'} ({result['seconds']} s)", flush=True)
    return 0 if all(r['passed'] for r in report['results']) else 1


if __name__ == '__main__':
    raise SystemExit(main())
