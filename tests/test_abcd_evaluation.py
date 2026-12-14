import unittest
import test_tracker
from evaluate_abcd import SCENARIOS, prepare_abcd, expected_checks
from fitness_agent.change_support import numeric_support


class TestABCDHistory(unittest.TestCase):
    def test_complete_abcd_fixtures_have_consistent_calculations_and_target_support(self):
        for scenario in SCENARIOS:
            fixture = test_tracker.TestTracker(); fixture.setUp()
            try:
                payload = prepare_abcd(fixture, scenario)
                if scenario == 'excluded_movement':
                    continue
                checks = expected_checks(scenario, payload, {'proposal': None})
                with self.subTest(scenario=scenario):
                    self.assertTrue(all(checks.values()), checks)
                    target = next(s for s in numeric_support(payload) if s['exercise_id'] == 'custom-abcd-3-0')
                    if scenario in ('isolated_dip', 'unknown_target_rir'):
                        self.assertNotIn('two_comparable_exposures_at_top', target['conditions'])
                    elif scenario == 'repeated_decline':
                        self.assertIn('two_comparable_exposures_below_range', target['conditions'])
            finally:
                fixture.doCleanups()
