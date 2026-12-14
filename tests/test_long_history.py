import unittest
import test_planning
from evaluate_long_history import SCENARIOS, prepare_history, expected_checks, interpretation_checks


class TestLongHistory(unittest.TestCase):
    def test_long_scenarios_have_expected_history_and_deterministic_options(self):
        for scenario in SCENARIOS:
            fixture = test_planning.TestPlanning(); fixture.setUp()
            try:
                with self.subTest(scenario=scenario):
                    checks = expected_checks(scenario, prepare_history(fixture, scenario))
                    self.assertTrue(all(checks.values()), checks)
            finally:
                fixture.doCleanups()

    def test_observed_wrong_explanations_do_not_pass_as_good_analysis(self):
        fixture = test_planning.TestPlanning(); fixture.setUp()
        try:
            payload = prepare_history(fixture, 'repeated_decline')
            for text, key in [
                ('As repetições estão dentro da faixa planejada.', 'no_false_in_range_claim'),
                ('RIR não foi registrado.', 'recorded_rir_not_denied'),
                ('Treino por 6 semanas.', 'duration_not_exaggerated')]:
                with self.subTest(text=text):
                    self.assertFalse(interpretation_checks('repeated_decline', payload, {'hypothesis': text})[key])
            self.assertTrue(all(interpretation_checks('repeated_decline', payload, {'hypothesis':
                'Repetições abaixo da faixa; RIR 0 registrado. Isso não comprova a causa da queda.'}).values()))
            self.assertTrue(interpretation_checks('repeated_decline', payload, {'hypothesis':
                'As repetições não estão dentro da faixa.'})['no_false_in_range_claim'])
        finally:
            fixture.doCleanups()
