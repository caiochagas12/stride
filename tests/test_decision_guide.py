import json
import unittest
from unittest.mock import patch
import test_tracker
import test_planning
import test_coach_review
from evaluate_phase1 import SCENARIOS, prepare, calculated_checks, evaluate
from fitness_agent.coach_review import decision_guide, review_plan, validate_review


class TestDecisionGuide(unittest.TestCase):
    setUp = test_tracker.TestTracker.setUp
    fixture = test_planning.TestPlanning.fixture
    response = test_coach_review.TestCoachReview.response

    def test_guide_reaches_model_with_facts_and_survives_validation_retry(self):
        payload = prepare(self, 'short_history')
        calls = []
        def backend(messages, tools, model):
            calls.append(len(messages))
            self.assertIn(decision_guide(), messages[0]['content'])
            self.assertIn('profile.exclusions', messages[0]['content'])
            self.assertEqual(tools, [])
            self.assertEqual(json.loads(messages[1]['content'])['facts']['session.effort'], {'1': 2})
            return {'content': '{}' if len(calls) == 1 else json.dumps(self.response())}
        self.assertIsNotNone(review_plan(payload, backend, structured=False)['proposal'])
        self.assertEqual(calls, [2, 4])

    def test_empty_fact_cannot_be_used_as_evidence_for_change(self):
        payload = prepare(self, 'short_history')
        with self.assertRaisesRegex(ValueError, 'evidência citada está ausente'):
            validate_review(self.response(evidence_ids=['profile.restrictions']), payload)

    def test_evaluation_inputs_have_exact_expected_facts(self):
        for name in SCENARIOS:
            case = test_planning.TestPlanning()
            case.setUp()
            try:
                with self.subTest(scenario=name):
                    self.assertTrue(all(calculated_checks(name, prepare(case, name)).values()))
            finally:
                case.doCleanups()

    def test_observed_false_claims_are_blocked(self):
        payload = prepare(self, 'short_history')
        for text in ('RIR ausente, logo manter.', 'A técnica foi mantida entre sessões.'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                validate_review(self.response(hypothesis=text), payload)

    def test_exclusion_correction_must_cite_actual_exclusion(self):
        payload = prepare(self, 'excluded_movement')
        response = self.response(evidence_ids=['profile.goal'])
        with self.assertRaisesRegex(ValueError, 'profile.exclusions'):
            validate_review(response, payload)

    def test_evaluator_selects_candidate_without_changing_production_default(self):
        from fitness_agent.coach_review import DOMAINS
        response = self.response(decision='maintain', changes=[], assessment={k: 'maintain' for k in DOMAINS})
        response.update(hypothesis='no_broad_change', uncertainties=['recovery_unmeasured'])
        for model in ('qwen3:4b', 'qwen3:8b'):
            with self.subTest(model=model), patch('evaluate_phase1.ollama_review', return_value={
                    'content': json.dumps(response)}) as backend:
                result = evaluate('short_history', model=model)
                self.assertTrue(result['passed'], result)
                self.assertEqual(backend.call_args.args[2], model)
