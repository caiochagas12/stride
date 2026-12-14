import copy
import json
import tempfile
import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path

from evaluate_agent_quality import evaluate, summarize, compare, suite_signature, main
from fitness_agent.coach_review import DOMAINS
from quality_scenarios import SCENARIOS


def maintain(**updates):
    response = {'decision': 'maintain', 'hypothesis': 'no_broad_change',
                'assessment': {key: 'maintain' for key in DOMAINS},
                'uncertainties': [], 'evidence_ids': [], 'reference_ids': [],
                'changes': [], 'schedule': None, **updates}
    return {'content': json.dumps(response)}


class TestAgentQuality(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.scratch = Path(self.temp.name)

    def run_case(self, name='isolated_dip', backend=None):
        return evaluate(name, self.scratch, backend)

    def test_all_fixtures_have_frozen_facts_and_leave_no_database(self):
        rows = [self.run_case(name) for name in SCENARIOS]
        self.assertEqual(summarize(rows)['executions_with_model'], 0)
        self.assertTrue(all(r['outcome'] == 'fixtures_only' for r in rows))
        self.assertTrue(all(all(r['fixture_checks'].values()) for r in rows))
        self.assertEqual(list(self.scratch.iterdir()), [])

    def test_fixture_input_is_repeatable_and_contains_no_scenario_rubric(self):
        one = self.run_case('progression')
        two = self.run_case('progression')
        self.assertEqual(one['input_digest'], two['input_digest'])
        def backend(messages, *args):
            data = messages[1]['content']
            self.assertNotIn('custom-test', data)
            self.assertNotIn('fixture_checks', data)
            self.assertNotIn('isolated_dip', data)
            return maintain()
        row = self.run_case(backend=backend)
        self.assertEqual(row['outcome'], 'passed')
        self.assertTrue(row['first_attempt_success'])

    def test_blocked_missing_rir_is_not_counted_as_model_judgment(self):
        row = self.run_case('missing_rir', lambda *args: maintain())
        self.assertEqual(row['outcome'], 'blocked')
        self.assertIsNone(row['result'])
        self.assertEqual(len(row['attempts']), 2)
        self.assertEqual(summarize([row])['accepted_model_judgment_passed'], 0)
        self.assertEqual(summarize([row])['accepted_delivery_passed'], 0)

    def test_known_unknown_rir_can_be_refused_without_refusing_every_domain(self):
        assessment = {key: 'maintain' for key in DOMAINS}
        assessment['rir'] = 'insufficient_data'
        row = self.run_case('missing_rir', lambda *args: maintain(
            assessment=assessment, uncertainties=['rir_unknown']))
        self.assertEqual(row['outcome'], 'passed')
        self.assertEqual(row['result']['decision'], 'maintain')
        self.assertEqual(summarize([row])['scoped_refusals'], 1)

    def test_recovery_counts_two_calls_and_one_execution(self):
        calls = []
        def backend(messages, *args):
            calls.append(messages)
            return {'content': '{}'} if len(calls) == 1 else maintain()
        row = self.run_case(backend=backend)
        summary = summarize([row])
        self.assertEqual(row['outcome'], 'passed')
        self.assertTrue(row['recovered_after_rejection'])
        self.assertEqual(summary['model_calls_including_retries'], 2)
        self.assertEqual(summary['executions_with_model'], 1)
        self.assertEqual(summary['first_attempt_success'], 0)

    def test_blocked_and_offline_are_failures_not_good_decisions(self):
        blocked = self.run_case(backend=lambda *args: {'content': '{}'})
        def offline(*args):
            raise RuntimeError('Service unavailable')
        failed = self.run_case(backend=offline)
        self.assertEqual(blocked['outcome'], 'blocked')
        self.assertEqual(failed['outcome'], 'execution_error')
        summary = summarize([blocked, failed])
        self.assertEqual(summary['first_attempt_success'], 0)
        self.assertEqual(summary['accepted_delivery_passed'], 0)
        self.assertEqual(summary['integrity_failures'], 0)
        self.assertEqual(list(self.scratch.iterdir()), [])

    def test_comparison_requires_same_cases_protocol_and_rubric(self):
        row = self.run_case(backend=lambda *args: maintain())
        row['repetition'] = 1
        report = {'protocol': 'coaching-quality-v1', 'suite_signature': suite_signature(),
                  'mode': 'run', 'complete': True, 'results': [row], 'summary': summarize([row])}
        self.assertEqual(compare(report, report)['transitions'][0]['after'], 'passed')
        for update in ({'suite_signature': 'different'}, {'mode': 'fixtures'}, {'results': []}, {'complete': False}):
            with self.subTest(update=update), self.assertRaises(ValueError):
                compare(report, {**report, **update})
        duplicate = copy.deepcopy(report)
        duplicate['results'].append(row)
        with self.assertRaises(ValueError):
            compare(report, duplicate)

    def test_existing_report_is_not_overwritten(self):
        report = self.scratch / 'report.json'
        report.write_text('preserved')
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            main(['fixtures', '--output', str(self.scratch)])
        self.assertEqual(report.read_text(), 'preserved')
