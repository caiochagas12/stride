import tempfile
import unittest
from pathlib import Path

from ppl_ul_scenarios import SCENARIOS, fixture_checks, load_option_checks, prepare


class TestPplUlScenarios(unittest.TestCase):
    def test_good_progression_compares_the_same_routine_despite_shared_exercises(self):
        with tempfile.TemporaryDirectory() as directory:
            jobs = prepare(Path(directory) / 'ppl.sqlite', 'improving')
            options = {j['routine']: load_option_checks(j['evidence'], 'improving') for j in jobs}
            for routine, exercise in [('A — Push', 'Rope Pushdown'), ('B — Pull', 'Row - Plate-loaded'),
                                      ('D — Upper', 'Lat Pulldown'), ('C — Legs', 'Leg Curl')]:
                with self.subTest(routine=routine, exercise=exercise):
                    self.assertTrue(options[routine][exercise])

    def test_all_scenarios_are_isolated_from_personal_records(self):
        for scenario in SCENARIOS:
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as directory:
                db = Path(directory) / 'ppl.sqlite'
                jobs = prepare(db, scenario)
                self.assertTrue(all(fixture_checks(db, scenario, jobs).values()))

    def test_eight_week_history_is_generated_without_personal_records(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / 'ppl.sqlite'
            jobs = prepare(db, 'repeated_decline', weeks=8)
            self.assertTrue(all(fixture_checks(db, 'repeated_decline', jobs, weeks=8).values()))
            self.assertTrue(all(all(load_option_checks(job['evidence'], 'repeated_decline', weeks=8).values())
                                for job in jobs))

    def test_unknown_rir_or_convention_does_not_generate_a_load_option(self):
        with tempfile.TemporaryDirectory() as directory:
            jobs = prepare(Path(directory) / 'ppl.sqlite', 'missing_rir')
            self.assertTrue(all(all(load_option_checks(j['evidence'], 'missing_rir').values()) for j in jobs))

    def test_incomplete_week_preserves_the_missing_record_without_inventing_a_session(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / 'ppl.sqlite'
            jobs = prepare(db, 'incomplete_week')
            self.assertTrue(all(fixture_checks(db, 'incomplete_week', jobs).values()))
            self.assertEqual({job['routine'] for job in jobs}, {'A — Push', 'B — Pull', 'C — Legs', 'D — Upper'})

    def test_isolated_dip_does_not_create_a_load_reduction(self):
        with tempfile.TemporaryDirectory() as directory:
            jobs = prepare(Path(directory) / 'ppl.sqlite', 'isolated_dip')
            self.assertTrue(all(all(load_option_checks(job['evidence'], 'isolated_dip').values()) for job in jobs))
            self.assertTrue(all(not job['evidence']['proposals'] for job in jobs))

    def test_different_equipment_does_not_create_a_cross_variant_load_target(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / 'ppl.sqlite'
            jobs = prepare(db, 'different_equipment')
            push = next(job for job in jobs if job['routine'] == 'A — Push')
            self.assertTrue(all(fixture_checks(db, 'different_equipment', jobs).values()))
            self.assertTrue(load_option_checks(push['evidence'], 'different_equipment')['Lateral Raise'])
            self.assertFalse(any(p['exercise_id'] == 'ppl-lateral-raise' for p in push['evidence']['proposals']))
