import unittest

from fitness_agent.review_readiness import review_readiness


class TestReviewReadiness(unittest.TestCase):
    def test_returns_review_now_for_a_verified_progression_target(self):
        result = review_readiness({'proposals': [{'routine_id': 'a', 'exercise_id': 'bench',
                                                   'after': {'nextTargets': [{'load_kg': 42.5, 'reps': 8}]}}]},
                                  numeric_support=[], eligible_alternatives=[])
        self.assertEqual(result['items'], [{'kind': 'ready_for_progression', 'priority': 'review_now',
                                            'routine_id': 'a', 'exercise_id': 'bench',
                                            'evidence_ids': ['history.load_options', 'history.progression']}])

    def test_returns_context_need_without_claiming_a_cause(self):
        result = review_readiness({}, numeric_support=[{
            'routine_id': 'a', 'exercise_id': 'bench',
            'observed_pattern': {'status': 'effort_unknown'}}], eligible_alternatives=[])
        self.assertEqual(result['items'][0]['kind'], 'insufficient_data')
        self.assertEqual(result['items'][0]['priority'], 'needs_context')

    def test_missing_rir_is_insufficient_even_without_three_exposures(self):
        result = review_readiness({'rir_counts': {'unknown': 1}}, numeric_support=[], eligible_alternatives=[])
        self.assertEqual(result['items'][0]['kind'], 'insufficient_data')
        self.assertEqual(result['items'][0]['evidence_ids'], ['session.effort'])

    def test_returns_review_now_for_repeated_decline_and_completed_trial(self):
        result = review_readiness(
            {'plan_trials': [{'routine_id': 'a', 'exercise_id': 'row', 'status': 'ready_for_record_review'}]},
            numeric_support=[],
            eligible_alternatives=[{
                'hypothesis': 'trial_lower_recorded_volume',
                'change': {'routine_id': 'a', 'exercise_id': 'curl'},
                'evidence_ids': ['history.progression', 'plan.volume']}])
        self.assertEqual([item['kind'] for item in result['items']], [
            'possible_repeated_decline', 'intervention_ready_for_review'])

    def test_returns_no_action_when_no_verified_signal_exists(self):
        result = review_readiness({}, numeric_support=[], eligible_alternatives=[])
        self.assertEqual(result['items'], [{'kind': 'no_action_needed', 'priority': 'none',
                                            'routine_id': '', 'exercise_id': '', 'evidence_ids': []}])
