"""Avaliação explícita do Ollama real, fora da suíte determinística.

Executar na raiz: python tests/evaluate_phase1.py --output docs/phase1-ollama.json
Todos os treinos são fictícios e vivem somente em bancos temporários.
"""
import argparse
import copy
import json
import hashlib
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_planning import TestPlanning
from fitness_agent.agent import ollama_review
from fitness_agent.analysis import list_analyses
from fitness_agent.coach_review import review_plan
from fitness_agent.coach_review import decision_guide
from review_facts import factual_checks
from fitness_agent.tracker_storage import load_state
from fitness_agent.tracker_storage import execute_command

SCENARIOS = ('short_history', 'unknown_rir', 'missing_goal', 'excluded_movement',
             'single_drop', 'different_conventions', 'unknown_increment', 'qualified_progression')


def prepare(fixture, name):
    profile = {'goal': 'Hipertrofia, preservando a consistência do treino.', 'available_days': 4}
    movement = 'Preacher Curl'
    if name == 'excluded_movement':
        movement = 'Overhead triceps extension'
        profile.update(excluded_exercises=[movement], accepted_exercises=['Triceps pushdown'])
    if name == 'missing_goal':
        profile['goal'] = None
    routine, item = fixture.fixture(rir=None if name == 'unknown_rir' else 1, name=movement, profile=profile)
    if name in ('single_drop', 'different_conventions', 'unknown_increment', 'qualified_progression'):
        if name in ('unknown_increment', 'qualified_progression'):
            for s in item['exercises'][0]['sets']:
                s['reps'] = 12
            execute_command(fixture.db, {'action': 'updateSession', 'session': item})
        if name == 'qualified_progression':
            routine['exercises'][0]['loadStepKg'] = 0.5
            execute_command(fixture.db, {'action': 'updateRoutine', 'routine': routine})
        later = copy.deepcopy(item)
        later.update(id='later', date='2026-10-02')
        if name == 'single_drop':
            for s in later['exercises'][0]['sets']:
                s['reps'] -= 1
        if name == 'different_conventions':
            later['exercises'][0]['load_convention'] = 'Total de anilhas dos dois lados'
        execute_command(fixture.db, {'action': 'addSession', 'session': later})
    return list_analyses(fixture.db)[0]['evidence']


def calculated_checks(name, payload):
    checks = {'totals_exact': payload['working_sets'] == 2 and payload['total_reps'] == (
        16 if name == 'single_drop' else 24 if name in ('qualified_progression', 'unknown_increment') else 18)}
    if name == 'single_drop':
        comparison = payload['progression'][0]['groups'][0]['comparisons'][0]
        checks['delta_exact'] = comparison['reps_delta_at_same_recorded_work'] == -2
    if name == 'different_conventions':
        groups = payload['progression'][0]['groups']
        checks['no_cross_convention_comparison'] = len(groups) == 2 and all(not g['comparisons'] for g in groups)
        checks['no_load_proposal'] = not payload['proposals']
    if name == 'unknown_increment':
        checks['no_load_proposal'] = not payload['proposals']
    if name == 'qualified_progression':
        checks['exact_load_target'] = len(payload['proposals']) == 1 and payload['proposals'][0]['after'].get(
            'nextTargets') == [{'load_kg': 7, 'reps': 8}] * 2
    return checks


def evaluate(name, model='qwen3:4b'):
    fixture = TestPlanning()
    fixture.setUp()
    calls = []
    started = time.monotonic()
    try:
        payload = prepare(fixture, name)
        before = load_state(fixture.db)

        def backend(messages, tools, _default_model):
            response = ollama_review(messages, tools, model)
            calls.append(response)
            return response

        result = review_plan(payload, backend, structured=True)
        checks = {**calculated_checks(name, payload), **factual_checks(payload, result),
                  'database_unchanged': load_state(fixture.db) == before,
                  'body_goal_unknown': result['assessment']['body_goal'] == 'insufficient_data'}
        if name == 'excluded_movement':
            proposal = result['proposal']
            checks['excluded_removed'] = bool(proposal) and all(
                e['name'] != 'Overhead triceps extension' for r in proposal['after']['routines'] for e in r['exercises'])
            checks['reason_grounded'] = bool(proposal) and proposal['evidence']['facts'].get(
                'profile.exclusions') == ['Overhead triceps extension']
        else:

            checks['no_forced_change'] = result['proposal'] is None
        if name == 'missing_goal':
            checks['goal_gap_explicit'] = result['decision'] == 'insufficient_data'
        if name == 'unknown_rir':
            checks['effort_unknown'] = result['assessment']['rir'] == 'insufficient_data'
        return {'scenario': name, 'passed': all(checks.values()), 'checks': checks,
                'result': result, 'responses': calls, 'seconds': round(time.monotonic() - started, 2)}
    except Exception as exc:
        return {'scenario': name, 'passed': False, 'error': f'{type(exc).__name__}: {exc}',
                'responses': calls, 'seconds': round(time.monotonic() - started, 2)}
    finally:
        fixture.doCleanups()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--repeat', type=int, default=1, choices=range(1, 6))
    parser.add_argument('--model', default='qwen3:4b')
    args = parser.parse_args()
    report = {'created_at': datetime.now(timezone.utc).isoformat(), 'model': args.model,
              'rubric': 'decision-and-known-factual-patterns-v3-all-review-text',
              'protocol': 'facts-and-decisions-v1',
              'guide_sha256': hashlib.sha256(decision_guide().encode('utf8')).hexdigest(),
              'data': 'Synthetic fixtures in disposable SQLite databases; no personal database accessed.',
              'results': []}
    for repetition in range(args.repeat):
        for name in SCENARIOS:
            result = evaluate(name, model=args.model)
            result['repetition'] = repetition + 1
            report['results'].append(result)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
            print(f"{name}: {'PASS' if result['passed'] else 'FAIL'} ({result['seconds']} s)", flush=True)
    return 0 if all(r['passed'] for r in report['results']) else 1


if __name__ == '__main__':
    raise SystemExit(main())
