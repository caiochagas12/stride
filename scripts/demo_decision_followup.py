"""Run the decision pipeline with synthetic records in disposable databases."""
import copy
import argparse
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fitness_agent.analysis import process_next, list_analyses
from fitness_agent.coach_review import DOMAINS
from fitness_agent.planning import list_proposals, decide
from fitness_agent.profile import save_profile
from fitness_agent.tracker_storage import initialize_tracker, execute_command, load_state


def selection(messages, *_):
    options = json.loads(messages[1]['content'])['options']
    key = next((key for key in options if key.startswith('change_')), 'maintain')
    return {'content': json.dumps({'suggestion_id': key})}


def review(messages, *_):
    facts = json.loads(messages[1]['content'])['facts']
    assert facts['history.followups'], 'Followup facts never reached the model boundary'
    return {'content': json.dumps({
        'decision': 'maintain', 'assessment': {key: 'maintain' for key in DOMAINS},
        'hypothesis': 'no_broad_change', 'uncertainties': [],
        'evidence_ids': ['history.followups'], 'reference_ids': [], 'changes': [], 'schedule': None})}


def run_case(folder, label, day, reps, convention='Weight per dumbbell', *, real_model=False):
    db = folder / (label + '.sqlite')
    initialize_tracker(db)
    save_profile(db, {'goal': 'SYNTHETIC DEMONSTRATION ONLY', 'available_days': 4}, confirmed=True)
    routine = {'id': 'demo-routine', 'name': 'DEMO ONLY', 'exercises': [{
        'exerciseId': 'custom-demo-curl', 'name': 'Preacher Curl', 'muscle': 'Biceps',
        'load_convention': 'Weight per dumbbell', 'sets': 2, 'minReps': 8, 'maxReps': 12,
        'targetRirMin': 1, 'targetRirMax': 2, 'restSeconds': 120}]}
    original = {'id': 'demo-before', 'routineId': routine['id'], 'routine': routine['name'],
                'date': '2026-10-01', 'origin': 'real', 'notes': 'Fictitious disposable fixture.',
                'exercises': [{'exerciseId': 'custom-demo-curl', 'name': 'Preacher Curl', 'muscle': 'Biceps',
                    'load_convention': 'Weight per dumbbell',
                    'sets': [{'load_kg': 6.5, 'reps': 10, 'rir': 1}, {'load_kg': 6.5, 'reps': 8, 'rir': 1}]}]}
    execute_command(db, {'action': 'addRoutine', 'routine': routine})
    execute_command(db, {'action': 'addSession', 'session': original})
    process_next(db, backend=selection)
    proposal = next(item for item in list_proposals(db) if item['status'] == 'pending')
    with patch('fitness_agent.tracker_storage.now', return_value='2026-10-02T12:00:00+00:00'):
        decide(db, proposal['id'], 'approve')
    approved_plan = copy.deepcopy(load_state(db)['routines'])
    actual = copy.deepcopy(original)
    actual.update(id='demo-after', date=day)
    actual['exercises'][0]['load_convention'] = convention
    for index, value in enumerate(reps):
        actual['exercises'][0]['sets'][index].update(reps=value, rir=0 if index == 0 else None)
    execute_command(db, {'action': 'addSession', 'session': actual})
    supplied = {'followup': False}
    if real_model:
        from fitness_agent.agent import ollama_selection, ollama_review
        def observed_review(messages, tools, model):
            supplied['followup'] = bool(json.loads(messages[1]['content'])['facts']['history.followups'])
            return ollama_review(messages, tools, model)
        process_next(db, backend=ollama_selection, reviewer=observed_review)
    else:
        process_next(db, backend=selection, reviewer=review)
        supplied['followup'] = True
    result = list_analyses(db)[0]
    state = load_state(db)
    assert state['routines'] == approved_plan, 'Followup changed the plan'
    assert len(state['sessions']) == 2
    assert state['sessions'][0]['exercises'][0]['sets'] == actual['exercises'][0]['sets']
    assert result['review']['status'] == 'completed', result['review']
    assert supplied['followup']
    cited = any(fact['id'] == 'history.followups' for fact in result['review']['recorded_facts'])
    if not real_model:
        assert cited
    return {'case': label, 'followup': result['evidence']['followups'][0],
            'review_status': result['review']['status'], 'model_facts_received': supplied['followup'],
            'model_cited_followup': cited,
            'plan_unchanged': True, 'actual_sets_preserved': True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ollama', action='store_true', help='Run one case using the installed qwen3:4b model')
    args = parser.parse_args()
    scratch = ROOT / '.test-tmp'
    scratch.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='followup-demo-', dir=scratch) as directory:
        folder = Path(directory)
        results = [run_case(folder, 'achieved', '2026-10-03', [11, 8], real_model=True)] if args.ollama else [run_case(folder, 'achieved', '2026-10-03', [11, 8]),
                   run_case(folder, 'not_achieved', '2026-10-03', [10, 8]),
                   run_case(folder, 'same_day', '2026-10-02', [11, 8]),
                   run_case(folder, 'different_convention', '2026-10-03', [11, 8], 'Plates per side')]
        expected = ['achieved'] if args.ollama else ['achieved', 'not_achieved', 'inconclusive', 'inconclusive']
        assert [item['followup']['status'] for item in results] == expected
    report = {'synthetic_data': True, 'simulation': not args.ollama, 'real_ollama_executed': args.ollama, 'disposable_databases_removed': True,
              'approval_clock': '2026-10-02T12:00:00+00:00', 'cases': results}
    output = scratch / ('decision-followup-ollama.json' if args.ollama else 'decision-followup-demo.json')
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'cases_passed': len(results), 'report': str(output), 'real_ollama_executed': args.ollama}))


if __name__ == '__main__':
    main()
