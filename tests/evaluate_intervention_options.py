"""Reproducible synthetic option-selection checks against the actual local model."""
import argparse
import copy
import json
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fitness_agent.agent import ollama_review
from fitness_agent.coach_review import review_plan
from fitness_agent.intervention_options import eligible_options
from evaluate_agent_quality import database_digest, model_metadata, source_metadata
from investigate_planning import fixture


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    report = {'model': model_metadata('qwen3:4b'), 'source': source_metadata(), 'complete': False, 'cases': [],
              'scope': 'Directed selection and directed refusal capability checks, not clinical efficacy.'}
    cases = [('stagnant_more_sets', 'choose'), ('decline_fewer_sets', 'choose'),
             ('decline_rest_known_increment', 'choose'), ('stagnant_more_sets', 'refuse')]
    for probe, mode in cases:
        with tempfile.TemporaryDirectory(prefix='option-evaluation-') as directory:
            db = Path(directory) / 'synthetic.sqlite'
            payload, _, _ = fixture(db, probe)
            if probe == 'stagnant_more_sets':
                next(r for r in payload['routines'] if r['id'] == 'ppl-a')['exercises'][0]['restSeconds'] = 120
            options = eligible_options(payload)
            desired = next(o for o in options if o['change']['routine_id'] == 'ppl-a'
                           and 'bench' in o['change']['exercise_id']
                           and ('sets' if probe == 'decline_fewer_sets' else 'restSeconds') in o['change']['values'])
            row = {'probe': probe, 'mode': mode, 'expected_option': desired['id'], 'calls': []}
            before = database_digest(db)
            def backend(messages, tools, model):
                request = copy.deepcopy(messages)
                instruction = ('For this synthetic capability check choose exactly the eligible ID ' + desired['id']
                    + '. Return selected_alternatives=[id], propose, supported_change, changes=[], schedule=null.'
                    if mode == 'choose' else 'For this refusal capability check select no alternatives and maintain. selected_alternatives=[].')
                request[0]['content'] += '\n' + instruction
                call = {'request': request}
                row['calls'].append(call)
                call['response'] = ollama_review(request, tools, model)
                return call['response']
            try:
                result = review_plan(payload, backend)
                row['result'] = result
                proposal = result['proposal']
                selected = proposal['evidence'].get('selected_alternatives', []) if proposal else []
                row['passed'] = (bool(proposal and selected and selected[0]['id'] == desired['id']
                    and proposal['monitoring']) if mode == 'choose' else proposal is None)
            except (ValueError, TypeError, KeyError) as error:
                row.update(passed=False, error=str(error))
            row['database_unchanged'] = before == database_digest(db)
        row['scratch_removed'] = not Path(directory).exists()
        report['cases'].append(row)
        (args.output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
        print(probe, mode, row['passed'], len(row['calls']), flush=True)
    report.update(complete=True, passed=sum(c['passed'] for c in report['cases']),
                  calls=sum(len(c['calls']) for c in report['cases']))
    (args.output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    return int(report['passed'] != len(report['cases']))

if __name__ == '__main__':
    raise SystemExit(main())
