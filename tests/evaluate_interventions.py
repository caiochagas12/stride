"""Reproducible real-model checks of approved-target follow-up. Disposable data only."""
import argparse
import copy
import hashlib
import json
import sys
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fitness_agent.agent import ollama_review
from fitness_agent.analysis import enqueue, list_analyses
from fitness_agent.coach_review import review_plan
from fitness_agent.profile import load_profile
from fitness_agent.storage import connect
from fitness_agent.tracker_storage import execute_command, load_state
from evaluate_agent_quality import database_digest, model_metadata, source_metadata
from test_interventions import TestInterventionIntegration

CASES = {
    'awaiting_execution': ('not_recorded', 'awaiting_execution'),
    'one_date': ('target_recorded', 'awaiting_another_date'),
    'two_dates': ('target_recorded', 'ready_for_record_review'),
    'different_load': ('different_recorded_load', 'awaiting_execution'),
    'unknown_convention': ('inconclusive', 'needs_context'),
    'missing_rir': ('target_recorded', 'ready_for_record_review'),
    'same_day_approval': ('inconclusive', 'needs_context'),
    'superseded_target': ('different_recorded_load', 'awaiting_execution'),
    'zero_rir': ('target_recorded', 'ready_for_record_review'),
    'different_equipment': ('inconclusive', 'needs_context'),
    'unknown_equipment': ('inconclusive', 'needs_context'),
    'mixed_equipment_targets': [('target_recorded', 'ready_for_record_review'), ('different_recorded_load', 'awaiting_execution')],
}


def evaluate(name, model):
    fixture = TestInterventionIntegration()
    fixture.setUp()
    try:
        observed = fixture.fixture()
        if name == 'mixed_equipment_targets':
            state = load_state(fixture.db)
            routine = state['routines'][0]
            machine = {**routine['exercises'][0], 'name':'Row','muscle':'Back','equipment':'machine',
                       'exerciseId':'custom-row-machine','load_convention':'Displayed machine load'}
            cable = {**copy.deepcopy(machine), 'equipment':'cable','exerciseId':'custom-row-cable'}
            for target in cable['nextTargets']:
                target['load_kg'] = 9
            routine['exercises'] = [machine,cable]
            execute_command(fixture.db, {'action':'updateRoutine','routine':routine})
            sets = copy.deepcopy(observed['exercises'][0]['sets'])
            observed['exercises'] = [{**machine,'sets':copy.deepcopy(sets)}, {**cable,'sets':copy.deepcopy(sets)}]
            execute_command(fixture.db, {'action':'updateSession','session':observed})
            with closing(connect(fixture.db)) as db, db:
                row = db.execute("SELECT * FROM training_proposals WHERE status='approved' LIMIT 1").fetchone()
                proposal = json.loads(row['payload'])
                proposal['after'] = machine
                db.execute('UPDATE training_proposals SET payload=? WHERE id=?', (json.dumps(proposal),row['id']))
                proposal['after'] = cable
                db.execute("INSERT INTO training_proposals(analysis_id,option_key,status,payload,decided_at) VALUES (?,?,'approved',?,?)",
                           (row['analysis_id'],'cable-target',json.dumps(proposal),row['decided_at']))
        if name not in ('awaiting_execution' , 'one_date', 'same_day_approval'):
            second = {**copy.deepcopy(observed), 'id': 'second', 'date': '2026-10-04'}
            if name == 'different_load':
                for session in (observed, second):
                    for entry in session['exercises'][0]['sets']:
                        entry['load_kg'] = 6
                execute_command(fixture.db, {'action': 'updateSession', 'session': observed})
            if name == 'unknown_convention':
                for session in (observed, second):
                    session['exercises'][0]['load_convention'] = 'Não informada'
                execute_command(fixture.db, {'action': 'updateSession', 'session': observed})
            if name in ('different_equipment','unknown_equipment'):
                for session in (observed, second):
                    session['exercises'][0]['equipment'] = 'machine' if name == 'different_equipment' else 'unknown'
                execute_command(fixture.db, {'action':'updateSession','session':observed})
            if name == 'zero_rir':
                for session in (observed, second):
                    for entry in session['exercises'][0]['sets']:
                        entry['rir'] = 0
                execute_command(fixture.db, {'action':'updateSession','session':observed})
            if name == 'missing_rir':
                for session in (observed, second):
                    for entry in session['exercises'][0]['sets']:
                        entry['rir'] = None
                execute_command(fixture.db, {'action': 'updateSession', 'session': observed})
            execute_command(fixture.db, {'action': 'addSession', 'session': second})
        with closing(connect(fixture.db)) as db, db:
            if name == 'awaiting_execution':
                db.execute("UPDATE training_proposals SET decided_at='2026-10-03T18:00:00+00:00'")
            if name == 'same_day_approval':
                db.execute("UPDATE training_proposals SET decided_at='2026-10-02T18:00:00+00:00'")
            if name == 'superseded_target':
                row = db.execute('SELECT * FROM training_proposals LIMIT 1').fetchone()
                new = json.loads(row['payload'])
                for target in new['after']['nextTargets']:
                    target['load_kg'] = 8
                db.execute("INSERT INTO training_proposals(analysis_id,option_key,status,payload,decided_at) VALUES (?,?,'approved',?,?)",
                           (row['analysis_id'], 'new-target', json.dumps(new), '2026-10-01T20:00:00+00:00'))
            state = load_state(fixture.db)
            enqueue(db, state, state['sessions'][0]['id'], 'intervention-evaluation:' + name,
                    load_profile(fixture.db), followup_end='2026-10-05')
        payload = list_analyses(fixture.db)[0]['evidence']
        expected = CASES[name]
        expected_rows = expected if isinstance(expected, list) else [expected]
        actual_rows = [(item['execution_assessment'],item['reassessment']['status']) for item in payload['interventions']['interventions']]
        assert sorted(actual_rows) == sorted(expected_rows), (name, actual_rows)
        original = copy.deepcopy(payload)
        before = database_digest(fixture.db)
        row = {'case': name, 'expected': list(expected), 'attempts': [], 'result': None}
        def backend(messages, tools, ignored_model):
            response = ollama_review(messages, tools, model)
            row['attempts'].append({'request': copy.deepcopy(messages), 'response': response})
            return response
        try:
            result = review_plan(payload, backend)
            checks = result['intervention_assessments']
            row['result'] = result
            raw = json.loads(row['attempts'][-1]['response']['content'])
            row['model_cited_followup'] = 'history.interventions' in raw.get('evidence_ids', [])
            row['program_bound_evidence_ids'] = result.get('program_bound_evidence_ids', [])
            row['passed'] = (len(checks) == len(expected_rows) and sorted((check['execution_status'], check['reassessment_status']) for check in checks) == sorted(expected_rows)
                             and any(f['id'] == 'history.interventions' for f in result['recorded_facts']))
        except (ValueError, RuntimeError, TypeError, KeyError) as error:
            row.update(passed=False, error=f'{type(error).__name__}: {error}')
        row.update(database_unchanged=before == database_digest(fixture.db), input_unchanged=original == payload)
        row['passed'] = row['passed'] and row['database_unchanged'] and row['input_unchanged']
        return row
    finally:
        fixture.doCleanups()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', default='qwen3:4b')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--repetitions', type=int, default=1, choices=range(1,6))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    sources = {name: hashlib.sha256((Path(__file__).resolve().parents[1] / name).read_bytes()).hexdigest()
               for name in ('fitness_agent/followups.py','fitness_agent/review_protocol.py','fitness_agent/agent.py','tests/evaluate_interventions.py')}
    result = {'source_hashes': sources, 'model': model_metadata(args.model), 'source': source_metadata(), 'complete': False, 'results': [],
              'scope': 'Structured intervention classifications and guarded delivery, not causal or clinical judgment.'}
    for repetition in range(1, args.repetitions + 1):
        for name in CASES:
            row = evaluate(name, args.model)
            row['repetition'] = repetition
            result['results'].append(row)
            (args.output / 'report.json').write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
            print(f"{name} #{repetition}: {'passed' if row['passed'] else 'BLOCKED'} ({len(row['attempts'])} calls)", flush=True)
    result.update(complete=True, passed=sum(r['passed'] for r in result['results']),
                  calls=sum(len(r['attempts']) for r in result['results']))
    (args.output / 'report.json').write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    return int(result['passed'] != len(CASES) * args.repetitions)


if __name__ == '__main__':
    raise SystemExit(main())
