import json
import unittest
from contextlib import closing
from datetime import date

from fastapi.testclient import TestClient
import test_tracker
from fitness_agent.api import create_app
from fitness_agent.measurements import initialize_measurements, load_measurements, save_measurement
from fitness_agent.profile import initialize_profile
from fitness_agent.storage import connect


class TestMeasurements(unittest.TestCase):
    setUp = test_tracker.TestTracker.setUp

    def test_empty_and_old_database_reads_do_not_create_tables(self):
        self.assertEqual(load_measurements(self.db), {'weight': [], 'waist': []})
        with closing(connect(self.db)) as db:
            self.assertIsNone(db.execute("SELECT name FROM sqlite_master WHERE name='body_measurements'").fetchone())

    def test_profile_versions_merge_last_value_per_day_and_explicit_override(self):
        initialize_profile(self.db)
        initialize_measurements(self.db)
        with closing(connect(self.db)) as db, db:
            for day, value in [('2026-10-02', 81), ('2026-10-01', 82), ('2026-10-02', 80)]:
                db.execute('INSERT INTO athlete_profile_versions(confirmed_at,payload) VALUES (?,?)',
                           ('confirmed', json.dumps({'weight_date': day, 'weight_kg': value, 'check_in': 'waist 99'})))
        self.assertEqual(load_measurements(self.db), {'weight': [
            {'date': '2026-10-01', 'value': 82}, {'date': '2026-10-02', 'value': 80}], 'waist': []})
        save_measurement(self.db, 'weight', '2026-10-02', 79, today=date(2026, 10, 2))
        self.assertEqual(load_measurements(self.db)['weight'][-1]['value'], 79)

    def test_invalid_measurements_never_write(self):
        initialize_measurements(self.db)
        cases = [('height', '2026-10-01', 80), ('weight', '2026-10-03', 80),
                 ('weight', '2026-02-30', 80), ('weight', '20261001', 80),
                 ('weight', None, 80), ('weight', '2026-10-01', True),
                 ('weight', '2026-10-01', float('nan')), ('weight', '2026-10-01', float('inf')),
                 ('weight', '2026-10-01', 601), ('waist', '2026-10-01', 301),
                 ('waist', '2026-10-01', 0)]
        for kind, day, value in cases:
            with self.subTest(kind=kind, day=day, value=value), self.assertRaises(ValueError):
                save_measurement(self.db, kind, day, value, today=date(2026, 10, 2))
        self.assertEqual(load_measurements(self.db), {'weight': [], 'waist': []})

    def test_api_token_validation_upsert_and_restart(self):
        app = create_app(self.db, start_worker=False, port=8767)
        with TestClient(app, base_url='http://127.0.0.1:8767') as client:
            data = {'kind': 'waist', 'date': '2026-10-01', 'value': 88.5}
            self.assertEqual(client.post('/api/measurements', json=data).status_code, 403)
            headers = {'X-Log-Token': client.get('/api/token').json()['token']}
            for value in [88.5, 88]:
                response = client.post('/api/measurements', json={**data, 'value': value}, headers=headers)
                self.assertEqual(response.status_code, 200, response.text)
            for bad in [{**data, 'kind': 'height'}, {**data, 'value': -1}, {**data, 'date': '2099-01-01'},
                        {**data, 'value': True}, {**data, 'value': '88'}]:
                self.assertEqual(client.post('/api/measurements', json=bad, headers=headers).status_code, 400)
        with TestClient(create_app(self.db, start_worker=False, port=8767), base_url='http://127.0.0.1:8767') as client:
            self.assertEqual(client.get('/api/measurements').json(),
                             {'weight': [], 'waist': [{'date': '2026-10-01', 'value': 88}]})
        with closing(connect(self.db)) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM body_measurements').fetchone()[0], 1)

    def test_analysis_receives_explicit_weight_records(self):
        initialize_measurements(self.db)
        save_measurement(self.db, 'weight', '2026-09-30', 80, today=date(2026, 10, 2))
        save_measurement(self.db, 'weight', '2026-10-02', 79, today=date(2026, 10, 2))
        test_tracker.execute_command(self.db, {'action': 'addSession', 'session': test_tracker.session()})
        with closing(connect(self.db)) as db:
            payload = json.loads(db.execute('SELECT payload FROM workout_analyses').fetchone()['payload'])
        self.assertEqual(payload['weight_measurements'], [
            {'date': '2026-09-30', 'kg': 80}, {'date': '2026-10-02', 'kg': 79}])
