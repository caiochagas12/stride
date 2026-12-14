import json
import unittest
import test_tracker
import test_planning
import test_coach_review
from evaluate_phase1 import prepare
from fitness_agent.review_presentation import recorded_facts
from fitness_agent.coach_review import review_plan, validate_review
from fitness_agent.analysis import process_next, list_analyses
from fitness_agent.planning import list_proposals
from fitness_agent.tracker_storage import load_state


class TestReviewPresentation(unittest.TestCase):
    setUp = test_tracker.TestTracker.setUp
    fixture = test_planning.TestPlanning.fixture
    response = test_coach_review.TestCoachReview.response

    def test_wrong_model_numbers_never_become_recorded_facts(self):
        payload = prepare(self, 'short_history')
        response = self.response(hypothesis='Foram 999 séries em 2000 semanas. Esta é a hipótese do teste.')
        with self.assertRaisesRegex(ValueError, 'dias decorridos|séries registradas'):
            review_plan(payload, lambda *args: {'content': json.dumps(response)}, structured=False)

        response = self.response()
        result = review_plan(payload, lambda *args: {'content': json.dumps(response)}, structured=False)
        text = ' '.join(f['text'] for f in result['recorded_facts'])
        self.assertIn('2 séries e 18 repetições', text)
        self.assertIn('1 sessão de 2026-10-01 a 2026-10-01', text)
        self.assertNotIn('999', text)
        self.assertNotIn('2000', text)
        self.assertNotIn('999', result['hypothesis'])
        self.assertEqual(result['proposal']['reason_source'], 'model_hypothesis')
        self.assertEqual(result['proposal']['recorded_facts'], result['recorded_facts'])

    def test_actual_sets_and_comparison_are_formatted_without_model_arithmetic(self):
        payload = prepare(self, 'single_drop')
        facts = recorded_facts(payload, ['history.progression'])
        text = ' '.join(f['text'] for f in facts)
        self.assertIn('6.5 kg × 10 reps, RIR 1', text)
        self.assertIn('6.5 kg × 8 reps, RIR 1', text)
        self.assertIn('-2 repetições', text)
        self.assertIn('4 séries registradas', text)
        self.assertIn('1 dia decorrido', text)

    def test_unknown_rir_stays_unknown_and_targets_are_not_execution(self):
        payload = prepare(self, 'unknown_rir')
        self.assertIn('RIR não informado: 2 séries', ' '.join(f['text'] for f in recorded_facts(payload)))
        other = test_planning.TestPlanning(); other.setUp()
        try:
            qualified = prepare(other, 'qualified_progression')
            facts = recorded_facts(qualified, ['history.load_options'])
            text = ' '.join(f['text'] for f in facts)
            self.assertIn('7 kg × 8 reps / 7 kg × 8 reps', text)
            self.assertIn('Não é execução realizada', text)
        finally:
            other.doCleanups()

    def test_model_cannot_supply_its_own_recorded_facts(self):
        payload = prepare(self, 'short_history')
        with self.assertRaisesRegex(ValueError, 'Formato'):
            validate_review({**self.response(), 'recorded_facts': [{'id': 'session.totals', 'text': '999 séries'}]}, payload)

    def test_saved_analysis_and_proposal_keep_separate_fields_and_no_history_change(self):
        prepare(self, 'short_history')
        before = load_state(self.db)
        response = self.response()
        process_next(self.db, backend=lambda *args: {'content': '{"suggestion_id":"maintain"}'},
                     reviewer=lambda *args: {'content': json.dumps(response)}, structured_review=False)
        analysis = list_analyses(self.db)[0]
        proposal = list_proposals(self.db)[0]['payload']
        self.assertEqual(analysis['review']['status'], 'completed')
        self.assertTrue(analysis['recorded_facts'])
        self.assertTrue(proposal['recorded_facts'])
        self.assertEqual(proposal['reason'], response['hypothesis'])
        self.assertEqual(load_state(self.db), before)
