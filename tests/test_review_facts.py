import copy
import unittest
import test_tracker
import test_planning
from evaluate_phase1 import prepare
from review_facts import factual_checks
from fitness_agent.coach_review import context, history_coverage


class TestReviewFacts(unittest.TestCase):
    setUp = test_tracker.TestTracker.setUp
    fixture = test_planning.TestPlanning.fixture

    def test_coverage_counts_actual_sets_dates_and_never_assumes_completion(self):
        payload = prepare(self, 'qualified_progression')
        facts = context(payload)['facts']
        coverage = facts['history.coverage']
        self.assertEqual((coverage['sessions'], coverage['recorded_sets'], coverage['elapsed_days'],
                          coverage['calendar_weeks']), (2, 4, 1, 1))
        self.assertEqual((coverage['current_recorded_sets'], coverage['current_planned_sets']), (2, 2))
        self.assertEqual(coverage['session_completion'], 'unknown')
        self.assertEqual(facts['history.load_options'][0]['targets'], [{'load_kg': 7, 'reps': 8}] * 2)

    def test_calendar_week_boundary_is_not_two_weeks_of_history(self):
        payload = prepare(self, 'single_drop')
        payload['recent_history'][0]['date'] = '2026-10-04'
        payload['session']['date'] = '2026-10-05'
        coverage = history_coverage(payload)
        self.assertEqual((coverage['elapsed_days'], coverage['calendar_weeks']), (1, 2))
        self.assertFalse(factual_checks(payload, {'hypothesis': 'Foram duas sessões em duas semanas.'})[
            'history_duration_consistent'])

    def test_observed_inventions_fail_but_unknown_and_future_statements_pass(self):
        payload = prepare(self, 'short_history')
        examples = [
            ('Uma sessão incompleta (1/2 séries registradas).', 'no_invented_incomplete_session'),
            ('1/2 séries registradas.', 'recorded_set_fraction_consistent'),
            ('Histórico em 2 semanas.', 'history_duration_consistent'),
            ('Queda em relação à sessão anterior.', 'no_invented_previous_session')]
        for text, key in examples:
            with self.subTest(text=text):
                self.assertFalse(factual_checks(payload, {'hypothesis': text})[key])
        for text in ('Não sabemos se a sessão foi incompleta.', 'A semana pode estar incompleta.',
                     'Reavaliar em duas semanas.', '2/2 séries registradas. Conclusão desconhecida.'):
            with self.subTest(text=text):
                self.assertTrue(all(factual_checks(payload, {'hypothesis': text}).values()))

    def test_missing_demographics_do_not_invalidate_calculated_target(self):
        payload = prepare(self, 'qualified_progression')
        self.assertFalse(factual_checks(payload, {'hypothesis':
            'A ausência de peso e altura impede qualquer ajuste.'})['no_demographic_gate_on_confirmed_targets'])
        self.assertTrue(all(factual_checks(payload, {'hypothesis':
            'Peso e altura ausentes não impedem avaliar a meta calculada.'}).values()))
        empty = copy.deepcopy(payload); empty['proposals'] = []
        self.assertTrue(factual_checks(empty, {'hypothesis':
            'Peso ausente impede avaliar tendência corporal.'})['no_demographic_gate_on_confirmed_targets'])

    def test_readiness_is_exposed_as_a_verified_review_fact(self):
        payload = prepare(self, 'qualified_progression')
        readiness = context(payload)['facts']['history.review_readiness']
        self.assertEqual(readiness['items'][0]['kind'], 'ready_for_progression')
        self.assertEqual(readiness['items'][0]['evidence_ids'], ['history.load_options', 'history.progression'])

    def test_isolated_drop_and_different_convention_do_not_create_a_decline_signal(self):
        for scenario in ('single_drop', 'different_conventions'):
            with self.subTest(scenario=scenario):
                fixture = test_planning.TestPlanning()
                fixture.setUp()
                try:
                    readiness = context(prepare(fixture, scenario))['facts']['history.review_readiness']
                    self.assertNotIn('possible_repeated_decline', [item['kind'] for item in readiness['items']])
                finally:
                    fixture.doCleanups()

    def test_missing_rir_is_visible_as_insufficient_data(self):
        readiness = context(prepare(self, 'unknown_rir'))['facts']['history.review_readiness']
        self.assertIn('insufficient_data', [item['kind'] for item in readiness['items']])
