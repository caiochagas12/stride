import json
import unittest
from evaluate_workflow import run_workflow
from fitness_agent.coach_review import DOMAINS


class TestWorkflowEvaluation(unittest.TestCase):
    def test_http_workflow_checks_with_simulated_model(self):
        response = {'decision': 'maintain', 'assessment': {k: 'maintain' for k in DOMAINS},
                    'hypothesis': 'no_broad_change',
                    'uncertainties': ['recovery_unmeasured'], 'evidence_ids': [], 'reference_ids': [],
                    'changes': [], 'schedule': None}
        result = run_workflow(backend=lambda *args: {'content': '{"suggestion_id":"maintain"}'},
                              reviewer=lambda *args: {'content': json.dumps(response)})
        self.assertTrue(result['passed'], result)
        self.assertEqual(len(result['model_responses']), 4)
        self.assertGreaterEqual(len(result['checks']), 15)
