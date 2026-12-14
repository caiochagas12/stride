"""Ollama real com oito sessões fictícias por cenário, sem banco pessoal."""
import argparse
import copy
import json
import re
import sys
import time
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import test_planning
from fitness_agent.agent import ollama_review
from fitness_agent.analysis import list_analyses
from fitness_agent.coach_review import review_plan, changed_domains, history_coverage
from fitness_agent.tracker_storage import execute_command, load_state
from review_facts import factual_checks
from fitness_agent.progression import normalized

SCENARIOS = {
    'improving': [(8, 8), (9, 8), (10, 9), (11, 10), (12, 11), (12, 12), (12, 12), (12, 12)],
    'stable': [(12, 12)] * 8,
    'repeated_decline': [(12, 12), (12, 12), (11, 10), (10, 9), (9, 8), (8, 7), (7, 6), (6, 5)],
    'isolated_dip': [(12, 12)] * 7 + [(11, 11)],
}


def prepare_history(fixture, name):
    routine, first = fixture.fixture(profile={'goal': 'Hipertrofia e consistência. Dados fictícios de teste.',
                                              'available_days': 4})
    if name != 'stable':
        routine['exercises'][0]['loadStepKg'] = 0.5
        execute_command(fixture.db, {'action': 'updateRoutine', 'routine': routine})
    for index, repetitions in enumerate(SCENARIOS[name]):
        session = copy.deepcopy(first)
        session.update(id=first['id'] if index == 0 else f'fictional-{index}',
                       date=(date(2026, 9, 24) + timedelta(days=3 * index)).isoformat(),
                       notes='SINTÉTICO: nunca usar como registro pessoal.')
        for work_set, reps in zip(session['exercises'][0]['sets'], repetitions):
            work_set.update(reps=reps, rir=0 if name == 'repeated_decline' else 1)
        execute_command(fixture.db, {'action': 'updateSession' if index == 0 else 'addSession', 'session': session})
    return list_analyses(fixture.db)[0]['evidence']


def expected_checks(name, payload):
    coverage = history_coverage(payload)
    exposures = payload['progression'][0]['groups'][0]['exposures']
    checks = {'all_history_present': len(exposures) == 8 and len(payload['recent_history']) == 7,
              'coverage_exact': coverage['recorded_sets'] == 16 and coverage['elapsed_days'] == 21,
              'repetitions_exact': [e['total_reps'] for e in exposures] == [sum(r) for r in SCENARIOS[name]],
              'latest_delta_exact': payload['progression'][0]['groups'][0]['comparisons'][-1][
                  'reps_delta_at_same_recorded_work'] == sum(SCENARIOS[name][-1]) - sum(SCENARIOS[name][-2])}
    targets = [p['after'].get('nextTargets') for p in payload['proposals']]
    if name in ('improving', 'repeated_decline'):
        load = 7 if name == 'improving' else 6
        checks['exact_load_option'] = targets == [[{'load_kg': load, 'reps': 8}] * 2]
    elif name == 'stable':
        checks['no_invented_increment'] = not payload['proposals']
    else:
        checks['no_load_reduction_for_single_dip'] = all(
            s['load_kg'] == 6.5 for target in targets if target for s in target)
    return checks


def interpretation_checks(name, payload, result):
    """Contradições observáveis desta bateria; não é avaliação semântica universal."""
    text = normalized(result['hypothesis'])
    clauses = re.split(r'[.!?]', text)
    exercise = payload['routines'][0]['exercises'][0]
    below = any(s['reps'] < exercise['minReps'] for s in payload['session']['exercises'][0]['sets'])
    false_range = below and any(
        'nao ' not in c[max(0, match.start() - 18):match.start()]
        for c in clauses for match in re.finditer(r'dentro da faixa|alinhad[ao]s? com a faixa', c))
    denied_rir = not payload['rir_counts'].get('unknown', 0) and bool(re.search(
        r'rir nao (?:foi |foram )?registrad', text))
    wrong_weeks = any(int(n) > history_coverage(payload)['calendar_weeks']
                      for n in re.findall(r'\b(?:em|por|durante) (\d+) semanas\b', text))
    return {'no_false_in_range_claim': not false_range,
            'recorded_rir_not_denied': not denied_rir,
            'duration_not_exaggerated': not wrong_weeks,
            'isolated_dip_impact_not_assumed': name != 'isolated_dip' or 'sem impacto' not in text}


def evaluate(name, model):
    fixture = test_planning.TestPlanning(); fixture.setUp()
    started = time.monotonic(); responses = []
    report = {'scenario': name, 'model': model}
    try:
        payload = prepare_history(fixture, name)
        before = load_state(fixture.db)
        def backend(messages, tools, _model):
            response = ollama_review(messages, tools, model)
            responses.append(response)
            return response
        result = review_plan(payload, backend, structured=True)
        checks = {**expected_checks(name, payload), **factual_checks(payload, result),
                  **interpretation_checks(name, payload, result),
                  'state_unchanged': load_state(fixture.db) == before}
        if name in ('improving', 'stable', 'isolated_dip'):
            checks['no_forced_structural_change'] = result['proposal'] is None
        else:
            checks['no_unrelated_split_change'] = not result['proposal'] or not (
                changed_domains(result['proposal']) & {'split', 'weekly_rest', 'exercise_selection'})
        report.update(passed=all(checks.values()), checks=checks, result=result,
                      coverage=history_coverage(payload), calculated_options=payload['proposals'])
    except Exception as exc:
        report.update(passed=False, error=f'{type(exc).__name__}: {exc}')
    finally:
        report.update(responses=responses, seconds=round(time.monotonic() - started, 2))
        fixture.doCleanups()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--model', default='qwen3:4b')
    args = parser.parse_args()
    report = {'model': args.model, 'protocol': 'facts-and-decisions-v1',
              'data': 'Eight synthetic sessions per disposable database; no personal data.',
              'results': []}
    for repetition in range(2):
        for scenario in SCENARIOS:
            result = evaluate(scenario, args.model); result['repetition'] = repetition + 1
            report['results'].append(result)
            args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
            print(f"{repetition + 1}/{scenario}: {'PASS' if result['passed'] else 'FAIL'} ({result['seconds']} s)", flush=True)
    return 0 if all(r['passed'] for r in report['results']) else 1


if __name__ == '__main__':
    raise SystemExit(main())
