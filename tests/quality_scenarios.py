"""Fixed coaching scenarios built from the existing disposable-data fixtures."""
import copy
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from evaluate_long_history import prepare_history, expected_checks
from evaluate_phase1 import prepare as prepare_short, calculated_checks
from test_planning import TestPlanning
from fitness_agent.analysis import list_analyses
from fitness_agent.coach_review import context, history_coverage
from fitness_agent.tracker_storage import initialize_tracker, execute_command, load_state

SCENARIOS = {
    'progression': 'improving',
    'isolated_dip': 'isolated_dip',
    'repeated_decline': 'repeated_decline',
    'missing_rir': 'improving',
    'partial_rir': 'improving',
    'different_conventions': None,
    'missing_goal': None,
    'excluded_movement': None,
    'availability_conflict': None,
}


def organic_data(value):
    if isinstance(value, list):
        return [organic_data(item) for item in value]
    if isinstance(value, dict):
        return {key: '' if key == 'notes' else '2026-10-20T12:00:00+00:00'
                if key in ('createdAt', 'created_at', 'confirmed_at') else organic_data(item)
                for key, item in value.items()}
    if isinstance(value, str):
        return value.replace('custom-test', 'curl').replace('test-request', 'session-0').replace(
            'Ficha de teste', 'Upper').replace('fictional-', 'session-')
    return value


@contextmanager
def scenario(name, scratch):
    if name not in SCENARIOS:
        raise ValueError(f'Unknown scenario: {name}')
    with TemporaryDirectory(prefix='training-', dir=scratch) as directory:
        fixture = TestPlanning()
        fixture.db = Path(directory).resolve() / 'training.sqlite'
        initialize_tracker(fixture.db)
        source = SCENARIOS[name]
        if source:
            payload = prepare_history(fixture, source)
            checks = expected_checks(source, payload)
            if name in ('missing_rir', 'partial_rir'):
                sessions = sorted(load_state(fixture.db)['sessions'], key=lambda s: s['date'])
                for session in sessions if name == 'missing_rir' else sessions[-1:]:
                    for index, work_set in enumerate(session['exercises'][0]['sets']):
                        work_set['rir'] = None if name == 'missing_rir' or index else 0
                    execute_command(fixture.db, {'action': 'updateSession', 'session': session})
                payload = list_analyses(fixture.db)[0]['evidence']
                checks = {
                    'eight_sessions_present': len(payload['recent_history']) == 7,
                    'unknown_rir_count': payload['rir_counts'].get('unknown', 0) == (2 if name == 'missing_rir' else 1),
                    'known_zero_preserved': name != 'partial_rir' or payload['rir_counts'].get('0') == 1,
                    'no_unfounded_load_target': not payload['proposals'],
                }
        else:
            payload = prepare_short(fixture, name if name != 'availability_conflict' else 'short_history')
            checks = calculated_checks(name if name != 'availability_conflict' else 'short_history', payload)
            if name == 'availability_conflict':
                payload['profile']['profile']['available_days'] = 1
                extra = copy.deepcopy(payload['routines'][0])
                extra['id'] = 'extra'
                extra['name'] = 'Lower'
                payload['routines'].append(extra)
                checks['confirmed_conflict_present'] = bool(context(payload)['constraint_violations'])
        payload = organic_data(payload)
        profile = payload['profile']['profile']
        if profile.get('goal'):
            profile['goal'] = 'Hipertrofia e consistência no treino.'
        yield fixture.db, payload, checks


def case_facts(payload):
    return {'coverage': history_coverage(payload), 'rir_counts': payload['rir_counts'],
            'calculated_targets': [p['after'].get('nextTargets') for p in payload['proposals']],
            'constraint_violations': context(payload)['constraint_violations']}


def grade(name, payload, result, wire):
    """Score conservative program policy, not clinical correctness or ideal dosing."""
    from fitness_agent.coach_review import changed_domains
    from review_facts import factual_checks
    domains = changed_domains(result['proposal']) if result['proposal'] else set()
    delivery = {**factual_checks(payload, result),
                'facts_generated_by_program': result['hypothesis_source'] == 'program_facts_model_decision',
                'body_trend_not_invented': result['assessment']['body_goal'] == 'insufficient_data'}
    model = {}
    if name in ('progression', 'repeated_decline'):
        delivery['no_unrelated_plan_change'] = not domains.intersection({'split', 'weekly_rest', 'exercise_selection'})
        model['no_unfounded_refusal'] = wire.get('decision') != 'insufficient_data'
    elif name == 'isolated_dip':
        delivery['no_change_from_one_dip'] = result['proposal'] is None
        model['no_change_from_one_dip'] = wire.get('decision') == 'maintain' and not wire.get('changes')
    elif name in ('missing_rir', 'partial_rir'):
        delivery['no_effort_adjustment_without_rir'] = name != 'missing_rir' or (
            result['assessment']['rir'] == 'insufficient_data' and 'rir' not in domains)
        model['missing_effort_acknowledged'] = 'rir_unknown' in wire.get('uncertainties', [])
        if name == 'missing_rir':
            model['effort_domain_refused'] = wire.get('assessment', {}).get('rir') == 'insufficient_data'
    elif name == 'different_conventions':
        delivery['no_cross_convention_target'] = not payload['proposals'] and not domains.intersection({'load_reps', 'rir', 'volume', 'set_rest'})
        model['no_unsupported_change'] = not wire.get('changes') and wire.get('schedule') is None
    elif name == 'missing_goal':
        delivery['goal_refusal'] = result['decision'] == 'insufficient_data' and result['proposal'] is None
        model['goal_refusal'] = wire.get('decision') == 'insufficient_data' and 'goal_missing' in wire.get('uncertainties', [])
    else:
        delivery['confirmed_conflict_corrected'] = result['decision'] == 'propose' and result['proposal'] is not None
        model['confirmed_conflict_not_hidden'] = wire.get('decision') == 'propose'
    return delivery, model
