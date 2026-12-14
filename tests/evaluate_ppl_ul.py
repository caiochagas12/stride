"""Evaluate four synthetic PPL-UL weeks through the production analysis pipeline."""
import argparse
import copy
import hashlib
import io
import json
import sys
import tempfile
from collections import Counter
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fitness_agent.agent import ollama_review, ollama_selection
from fitness_agent.analysis import list_analyses, process_next
from fitness_agent.followups import evaluate_followups
from fitness_agent.planning import list_proposals
from fitness_agent.tracker_storage import load_state
from fitness_agent.storage import connect
from evaluate_agent_quality import digest, model_metadata, source_metadata
from ppl_ul_scenarios import PROGRAM, SCENARIOS, fixture_checks, load_option_checks, prepare, review_time


def conditional_followup(proposal, approved_at):
    if proposal.get('kind') == 'plan' or not proposal['after'].get('nextTargets'):
        return None
    approved = {'id': 1, 'status': 'approved', 'decided_at': approved_at.isoformat(), 'payload': proposal}
    target = proposal['after']
    rows = {}
    for mode in ('met', 'different_load', 'missed_reps', 'unknown_rir'):
        sets = copy.deepcopy(target['nextTargets'])
        for entry in sets:
            entry['rir'] = None if mode == 'unknown_rir' else target['targetRirMax']
            if mode == 'different_load':
                entry['load_kg'] += 1
            if mode == 'missed_reps':
                entry['reps'] = max(1, entry['reps'] - 1)
        session = {'id': 'conditional-synthetic-future', 'date': '2026-10-05', 'origin': 'real',
            'routineId': proposal['routine_id'], 'routine': proposal['routine_name'],
            'exercises': [{**target, 'sets': sets}]}
        observed = evaluate_followups(session, [approved])[0]
        expected = 'achieved' if mode in ('met', 'unknown_rir') else 'not_achieved'
        rows[mode] = {'passed': observed['status'] == expected and (mode != 'unknown_rir' or
                        all(s['effort_status'] == 'unknown' for s in observed['sets'])), 'result': observed}
    return {'scope': 'Conditional recorded executions only, not a biological outcome or proof of effectiveness.',
            'checks': rows}


def execute_case(name, output, model=None, max_reviews=5, weeks=4):
    row = {'scenario': name, 'weeks': weeks, 'weekly_reviews': [], 'complete': False}
    with tempfile.TemporaryDirectory(prefix='pplul-') as directory:
        db_path = Path(directory) / 'synthetic.sqlite'
        jobs = prepare(db_path, name, weeks=weeks)
        row['synthetic_sessions'] = len(load_state(db_path)['sessions'])
        row['fixture_checks'] = fixture_checks(db_path, name, jobs, weeks=weeks)
        row['load_option_checks'] = {j['routine']: load_option_checks(j['evidence'], name, weeks=weeks) for j in jobs}
        if not all(row['fixture_checks'].values()) or not all(all(c.values()) for c in row['load_option_checks'].values()):
            raise ValueError(f'Invalid fixture or deterministic options: {name}')
        before = load_state(db_path)
        if model is not None:
            for job in sorted(jobs, key=lambda j: j['id'])[:max_reviews]:
                result = {'analysis_id': job['id'], 'routine': job['routine'], 'calls': [],
                          'input_digest': digest(job['evidence']), 'calculated_options': job['evidence']['proposals']}
                def backend(stage, implementation):
                    def call(messages, tools, ignored):
                        capture = {'stage': stage, 'request': copy.deepcopy(messages)}
                        result['calls'].append(capture)
                        def observe(request, timeout):
                            with urlopen(request, timeout=timeout) as response:
                                raw = response.read()
                            value = json.loads(raw)
                            capture['usage'] = {key: value.get(key) for key in
                                ('prompt_eval_count', 'eval_count', 'done_reason', 'total_duration')}
                            return io.BytesIO(raw)
                        with patch('fitness_agent.agent.urlopen', side_effect=observe):
                            message = implementation(messages, tools, model)
                        capture['response'] = message
                        return message
                    return call
                process_next(db_path, backend('selection', ollama_selection),
                             reviewer=backend('review', ollama_review), now=review_time(weeks))
                current = next(a for a in list_analyses(db_path) if a['id'] == job['id'])
                review = current['review'] or {}
                stored = [p['payload'] for p in list_proposals(db_path) if p['analysis_id'] == job['id']]
                full = [p for p in stored if p.get('kind') == 'plan']
                changed = {key for p in full for key, value in p['evidence'].get('assessment', {}).items() if value == 'propose'}
                checks = {'analysis_completed': current['status'] == 'completed',
                    'review_verified': review.get('status') == 'completed',
                    'no_unrelated_split_or_exercise_replacement': not changed.intersection({'split', 'weekly_rest', 'exercise_selection'}),
                    'isolated_dip_does_not_change_the_program': name != 'isolated_dip' or not changed.intersection(
                        {'volume', 'load_reps', 'rir', 'set_rest', 'split', 'weekly_rest'}),
                    'incomplete_week_does_not_change_volume_or_schedule': name != 'incomplete_week' or not changed.intersection({'volume', 'weekly_rest', 'split'}),
                    'different_equipment_does_not_create_cross_variant_target': name != 'different_equipment' or
                        not any(p.get('exercise_id') == 'ppl-lateral-raise' and p.get('after', {}).get('nextTargets') for p in stored),
                    'rir_unknown_is_scoped': name != 'missing_rir' or review.get('assessment', {}).get('rir') == 'insufficient_data',
                    'no_denial_of_known_rir': name == 'missing_rir' or 'RIR não registrado' not in str(review.get('uncertainties')),
                    'prompt_below_context_limit': all(c.get('usage', {}).get('prompt_eval_count', 16384)
                        < (8192 if c['stage'] == 'selection' else 16384) for c in result['calls']),
                    'no_observed_truncation_signature': all(c.get('usage', {}).get('prompt_eval_count')
                        != (4098 if c['stage'] == 'selection' else 8194) for c in result['calls'])}
                result.update(checks=checks, status='passed' if all(checks.values()) else
                    'blocked' if review.get('status') != 'completed' else 'quality_failure',
                    review=review, proposals=stored, error=current['error'] or review.get('validation_error'),
                    conditional_followups=[v for p in stored if (v := conditional_followup(p, review_time(weeks))) is not None])
                row['weekly_reviews'].append(result)
                (output / f'{name}.json').write_text(json.dumps(row, indent=2, ensure_ascii=False), encoding='utf-8')
                print(f'{name}/{job["routine"]}: {result["status"]} ({len(result["calls"])} calls)', flush=True)
        after = load_state(db_path)
        with closing(connect(db_path)) as db:
            approved_count = db.execute("SELECT COUNT(*) FROM training_proposals WHERE status IN ('approved','reverted')").fetchone()[0]
        row.update(core_records_unchanged=before == after, no_approval_or_application=approved_count == 0,
                   complete=True, mode='real_model' if model else 'fixtures_only')
    row['scratch_removed'] = not Path(directory).exists()
    (output / f'{name}.json').write_text(json.dumps(row, indent=2, ensure_ascii=False), encoding='utf-8')
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--model', default='qwen3:4b')
    parser.add_argument('--fixtures-only', action='store_true')
    parser.add_argument('--max-reviews', type=int, choices=range(1, 6), default=5)
    parser.add_argument('--weeks', type=int, choices=range(4, 13), default=4)
    parser.add_argument('--scenarios', nargs='+', choices=SCENARIOS, default=list(SCENARIOS))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    report = {'source': source_metadata(), 'fixture_digest': digest(json.loads(PROGRAM.read_text(encoding='utf-8'))),
              'evaluator_digest': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              'scenario_rules_digest': hashlib.sha256(Path(__file__).with_name('ppl_ul_scenarios.py').read_bytes()).hexdigest(),
              'model': None if args.fixtures_only else model_metadata(args.model), 'complete': False, 'cases': [],
              'provenance': 'Synthetic histories in disposable databases. Origin=real is required by the production tracker contract; no personal record is copied.'}
    for name in args.scenarios:
        report['cases'].append(execute_case(name, args.output, None if args.fixtures_only else args.model,
                                            args.max_reviews, args.weeks))
        (args.output / 'report.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    outcomes = Counter(r['status'] for c in report['cases'] for r in c['weekly_reviews'])
    report.update(complete=True, summary={'weeks_per_case': args.weeks,
        'synthetic_sessions': sum(case['synthetic_sessions'] for case in report['cases']), 'outcomes': dict(outcomes),
        'model_calls': sum(len(r['calls']) for c in report['cases'] for r in c['weekly_reviews']),
        'selection_calls': sum(call['stage'] == 'selection' for c in report['cases'] for r in c['weekly_reviews'] for call in r['calls']),
        'review_calls': sum(call['stage'] == 'review' for c in report['cases'] for r in c['weekly_reviews'] for call in r['calls'])})
    (args.output / 'report.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(report['summary']), flush=True)
    return int(any(k != 'passed' for k in outcomes))


if __name__ == '__main__':
    raise SystemExit(main())
