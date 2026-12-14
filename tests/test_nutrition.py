import json
import tempfile
import unittest
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from fitness_agent.api import create_app
from fitness_agent.agent import run_agent
from fitness_agent.measurements import initialize_measurements, save_measurement
from fitness_agent.nutrition import (body_measurement_context, body_measurement_context_text, initialize_nutrition, save_entry, report, entries,
    save_nutrition_profile, resting_energy, day_value, nutrition_profile, local_today, record_body_measurement)
from fitness_agent.storage import initialize, connect


class TestNutrition(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / 'nutrition.sqlite'
        initialize(self.db)
        initialize_measurements(self.db)
        initialize_nutrition(self.db)
        self.ref = date(2026, 10, 20)

    def weight(self, day, value, **extra):
        return save_entry(self.db, {'kind': 'weight', 'date': str(day), 'value': value, 'source': 'user', **extra}, today=self.ref)

    def fill(self, count, value, offset=0):
        for i in range(count):
            self.weight(self.ref - timedelta(days=i + offset), value)

    def test_resting_energy_and_no_invented_targets(self):
        self.assertEqual(resting_energy(91.5, 171, 28, 'male'), 1848.75)
        save_nutrition_profile(self.db, {'age': 28, 'height_cm': 171, 'equation_sex': 'male', 'reference_weight_kg': 91.5})
        value = report(self.db, reference=self.ref)
        self.assertEqual(value['ree_kcal_day'], 1848.75)
        self.assertIsNone(value['latest_weight'])
        self.assertIsNone(value['profile'].get('reference_date'))
        self.assertIsNone(value['tdee_kcal_day'])
        self.assertIsNone(value['calorie_target'])

    def test_constant_week(self):
        self.fill(7, 91.5)
        self.assertEqual(report(self.db, reference=self.ref)['recent']['mean_kg'], 91.5)

    def test_body_context_contains_only_available_real_measurements_from_last_thirty_days(self):
        self.weight(self.ref - timedelta(days=29), 92)
        self.weight(self.ref - timedelta(days=30), 93)
        save_entry(self.db, {'kind': 'waist', 'date': str(self.ref - timedelta(days=2)), 'value': 104,
                             'location': 'umbigo', 'source': 'user'}, today=self.ref)
        context = body_measurement_context(self.db, reference=self.ref)
        self.assertEqual(context['period'], {'start': '2026-09-21', 'end': '2026-10-20', 'requested_days': 30,
                                             'available_start': '2026-09-21'})
        self.assertEqual(context['weight'], [{'date': '2026-09-21', 'kg': 92}])
        self.assertEqual(context['waist'], [{'date': '2026-10-18', 'cm': 104, 'location': 'umbigo'}])
        self.assertIn('2026-09-21: 92 kg', body_measurement_context_text(context))

    def test_body_context_endpoint_and_agent_tool_expose_thirty_day_measurements(self):
        self.weight(self.ref, 91.5)
        with TestClient(create_app(self.db, start_worker=False, port=8767), base_url='http://127.0.0.1:8767') as client:
            context = client.get('/api/nutrition/body-context', params={'reference': str(self.ref)}).json()
        self.assertEqual(context['weight'], [{'date': '2026-10-20', 'kg': 91.5}])
        result = run_agent('Como está minha evolução corporal?', self.db, backend=lambda *_: None,
                           verbose=False, verified_only=True, reference_day=self.ref)
        self.assertEqual(result['tool_calls'][1]['tool'], 'body_measurement_context')
        self.assertEqual(result['tool_calls'][1]['result']['weight'], [{'date': '2026-10-20', 'kg': 91.5}])

    def test_coverage_four_vs_three(self):
        self.fill(3, 91.5)
        self.assertFalse(report(self.db, reference=self.ref)['recent']['sufficient'])
        self.fill(1, 91.5, 3)
        self.assertTrue(report(self.db, reference=self.ref)['recent']['sufficient'])
        self.assertFalse(report(self.db, reference=self.ref, minimum=5)['recent']['sufficient'])

    def test_independent_windows(self):
        self.fill(7, 91.2)
        self.fill(7, 91.6, 7)
        result = report(self.db, reference=self.ref)
        self.assertAlmostEqual(result['delta_kg'], -.4)
        self.assertAlmostEqual(result['delta_percent'], -.4366812227)

    def test_one_weight_no_trend(self):
        self.fill(1, 91.5)
        self.assertIsNone(report(self.db, reference=self.ref)['delta_kg'])

    def test_equal_means_no_fat_conclusion(self):
        self.fill(14, 91.5)
        result = report(self.db, reference=self.ref)
        self.assertEqual(result['delta_kg'], 0)
        self.assertEqual(result['hypotheses'], [])

    def test_waist_same_location_different_weeks(self):
        for day, value in [('2026-10-12', 105), ('2026-10-19', 103), ('2026-10-20', 102)]:
            save_entry(self.db, {'kind': 'waist', 'date': day, 'value': value, 'location': 'umbigo', 'source': 'user'}, today=self.ref)
        result = report(self.db, reference=date(2026, 10, 19))
        self.assertEqual(result['waist_delta_cm'], -2)
        self.assertEqual(report(self.db, reference=self.ref)['previous_waist']['date'], '2026-10-12')

    def test_missing_and_unknown_location(self):
        self.assertIsNone(report(self.db, reference=self.ref)['latest_waist'])
        save_measurement(self.db, 'waist', '2026-10-12', 105, today=self.ref)
        save_entry(self.db, {'kind': 'waist', 'date': '2026-10-19', 'value': 103, 'location': 'umbigo', 'source': 'user'}, today=self.ref)
        self.assertIsNone(report(self.db, reference=self.ref)['waist_delta_cm'])

    def test_invalid_values_and_future_never_written(self):
        for value in (-1, float('nan'), float('inf'), 1000, True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.weight(self.ref, value)
        with self.assertRaises(ValueError):
            self.weight(self.ref + timedelta(days=1), 91)
        with self.assertRaises(ValueError):
            resting_energy(91.5, 0, 28, 'male')
        self.assertEqual(entries(self.db, 'real'), [])

    def test_correction_history_and_duplicate_rejection(self):
        self.weight(self.ref, 91.5)
        with self.assertRaises(ValueError):
            self.weight(self.ref, 91)
        self.weight(self.ref, 91, correct=True)
        self.assertEqual(len(entries(self.db, 'real')), 1)
        self.assertEqual(report(self.db, reference=self.ref)['recent']['mean_kg'], 91)
        with closing(connect(self.db)) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM nutrition_journal').fetchone()[0], 2)

    def test_food_unknown_not_zero_and_inconsistency(self):
        base = {'kind': 'food', 'date': str(self.ref), 'source': 'imported'}
        save_entry(self.db, base, today=self.ref)
        self.assertIsNone(entries(self.db, 'real')[0]['kcal'])
        self.assertEqual(report(self.db, reference=self.ref)['food_coverage_days'], 0)
        for extra in ({'protein_g': -1}, {'kcal': 100, 'protein_g': 100, 'fat_g': 100, 'carbs_g': 100}):
            with self.assertRaises(ValueError):
                save_entry(self.db, {**base, **extra, 'correct': True}, today=self.ref)

    def test_origin_isolation(self):
        self.fill(1, 91)
        save_entry(self.db, {'kind': 'weight', 'date': str(self.ref), 'value': 50, 'source': 'test'}, origin='simulated', today=self.ref)
        self.assertEqual(report(self.db, reference=self.ref)['latest_weight']['value'], 91)
        self.assertEqual(report(self.db, reference=self.ref, origin='simulated')['latest_weight']['value'], 50)
        self.assertEqual(nutrition_profile(self.db, 'simulated'), {})

    def test_year_boundary(self):
        self.ref = date(2026, 1, 3)
        self.fill(14, 91.5)
        value = report(self.db, reference=self.ref)
        self.assertEqual(value['recent']['start'], '2025-12-28')
        self.assertEqual(value['previous']['end'], '2025-12-27')
        self.assertEqual(value['recent']['days'], 7)
        with self.assertRaises(ValueError):
            day_value('2026-01-04', self.ref)
        self.assertEqual(local_today(datetime(2026, 1, 1, 2, tzinfo=timezone.utc)), date(2025, 12, 31))

    def test_agent_cannot_overwrite_calculations(self):
        self.fill(14, 91.5)
        def forbidden(*args, **kwargs):
            raise AssertionError('Não deve delegar números ao modelo.')
        value = run_agent('Como está meu peso corporal?', self.db, backend=forbidden, verbose=False, verified_only=True, reference_day=self.ref)
        self.assertEqual(value['tool_calls'][0]['result']['delta_kg'], 0)
        self.assertIn('Variação entre médias: +0.00 kg', value['answer'])

    def test_backup_preserves_existing_measurements(self):
        other = Path(self.temp.name) / 'old.sqlite'
        initialize_measurements(other)
        save_measurement(other, 'weight', '2026-10-01', 80, today=self.ref)
        initialize_nutrition(other)
        backup = Path(str(other) + '.before-nutrition.sqlite')
        self.assertTrue(backup.exists())
        with closing(connect(backup)) as db:
            self.assertEqual(db.execute('SELECT value FROM body_measurements').fetchone()[0], 80)
        initialize_nutrition(other)

    def test_api_token_persistence_export(self):
        for first in (True, False):
            with TestClient(create_app(self.db, start_worker=False, port=8767), base_url='http://127.0.0.1:8767') as client:
                if first:
                    data = {'kind': 'food', 'date': '2026-10-01', 'source': 'user', 'kcal': 2300}
                    self.assertEqual(client.post('/api/nutrition/entries', json=data).status_code, 403)
                    headers = {'X-Log-Token': client.get('/api/token').json()['token']}
                    self.assertEqual(client.post('/api/nutrition/entries', json=data, headers=headers).status_code, 200)
                result = client.get('/api/nutrition/export')
                self.assertEqual(result.status_code, 200)
                self.assertEqual(result.json()['entries'][0]['kcal'], 2300)

    def test_suspicious_change_requires_recorded_confirmation(self):
        self.fill(1, 80)
        with self.assertRaisesRegex(ValueError, 'Oscilação'):
            self.weight(self.ref - timedelta(days=1), 95)
        self.weight(self.ref - timedelta(days=1), 95, confirm_suspect=True)
        self.assertTrue(entries(self.db, 'real')[0]['suspect_confirmed'])

    def test_waist_locations_never_mix_and_hypothesis_is_labeled(self):
        self.fill(14, 91.5)
        for day, value, location in [('2026-10-05', 110, 'ponto médio'),
                                      ('2026-10-12', 105, 'umbigo'), ('2026-10-19', 103, 'umbigo')]:
            save_entry(self.db, {'kind': 'waist', 'date': day, 'value': value, 'location': location, 'source': 'user'}, today=self.ref)
        value = report(self.db, reference=self.ref)
        self.assertEqual(value['waist_delta_cm'], -2)
        self.assertIn('Possível', value['hypotheses'][0])

    def test_four_weeks_review_does_not_change_calories(self):
        self.fill(28, 91.5)
        value = report(self.db, reference=self.ref)
        self.assertTrue(any('revisar dados e rotina' in text for text in value['next_data']))
        self.assertIsNone(value['calorie_target'])
        self.assertEqual(value['food_coverage_days'], 0)

    def test_legacy_correction_preserves_original_in_journal(self):
        save_measurement(self.db, 'weight', str(self.ref), 80, today=self.ref)
        self.weight(self.ref, 81, correct=True)
        save_measurement(self.db, 'weight', str(self.ref), 82, today=self.ref)
        with closing(connect(self.db)) as db:
            values = [json.loads(row[0])['value'] for row in db.execute('SELECT payload FROM nutrition_journal ORDER BY id')]
        self.assertEqual(values, [80, 81, 82])
        self.assertEqual(report(self.db, reference=self.ref)['latest_weight']['value'], 82)

    def test_measurement_confirmation_reads_current_value_without_writing(self):
        data = {'kind': 'weight', 'date': str(self.ref), 'value': 80}
        self.assertEqual(record_body_measurement(self.db, data, today=self.ref)['status'], 'saved')
        proposal = record_body_measurement(self.db, {**data, 'value': 81}, today=self.ref)
        self.assertEqual(proposal['status'], 'confirmation_required')
        self.assertEqual(proposal['current'], 80)
        self.assertEqual(report(self.db, reference=self.ref)['latest_weight']['value'], 80)
        record_body_measurement(self.db, {**data, 'value': 81}, confirmed=True, expected=proposal['token'], today=self.ref)
        self.assertEqual(report(self.db, reference=self.ref)['latest_weight']['value'], 81)
        with closing(connect(self.db)) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM nutrition_journal').fetchone()[0], 2)

    def test_measurement_stale_confirmation_requires_approval_again(self):
        data = {'kind': 'waist', 'date': str(self.ref), 'value': 100, 'location': 'umbigo'}
        record_body_measurement(self.db, data, today=self.ref)
        proposal = record_body_measurement(self.db, {**data, 'value': 99}, today=self.ref)
        save_entry(self.db, {**data, 'value': 101, 'source': 'user', 'correct': True}, today=self.ref)
        result = record_body_measurement(self.db, {**data, 'value': 99}, confirmed=True, expected=proposal['token'], today=self.ref)
        self.assertTrue(result['changed'])
        self.assertEqual(result['current'], 101)
        self.assertEqual(report(self.db, reference=self.ref)['latest_waist']['value'], 101)

    def test_measurement_suspicion_is_contextual_confirmation_not_checkbox(self):
        self.weight(self.ref - timedelta(days=1), 80)
        data = {'kind': 'weight', 'date': str(self.ref), 'value': 95}
        result = record_body_measurement(self.db, data, today=self.ref)
        self.assertTrue(result['suspect'])
        self.assertIsNone(result['current'])
        self.assertEqual(report(self.db, reference=self.ref)['recent']['days'], 1)
        record_body_measurement(self.db, data, confirmed=True, expected=result['token'], today=self.ref)
        self.assertTrue(entries(self.db, 'real')[-1]['suspect_confirmed'])

    def test_measurement_endpoint_token_confirmation_and_invalid_values(self):
        with TestClient(create_app(self.db, start_worker=False, port=8767), base_url='http://127.0.0.1:8767') as client:
            data = {'kind': 'weight', 'date': '2026-10-01', 'value': 80}
            endpoint = '/api/nutrition/measurement'
            self.assertEqual(client.post(endpoint, json=data).status_code, 403)
            headers = {'X-Log-Token': client.get('/api/token').json()['token']}
            self.assertEqual(client.post(endpoint, json=data, headers=headers).json(), {'status': 'saved'})
            confirmation = client.post(endpoint, json={**data, 'value': 81}, headers=headers).json()
            self.assertEqual(confirmation['current'], 80)
            result = client.post(endpoint, json={**data, 'value': 81, 'confirmed': True, 'expected': confirmation['token']}, headers=headers)
            self.assertEqual(result.json(), {'status': 'saved'})
            for bad in ({**data, 'kind': 'food'}, {**data, 'value': -1}, {**data, 'date': '2099-01-01'}):
                self.assertEqual(client.post(endpoint, json=bad, headers=headers).status_code, 400)
