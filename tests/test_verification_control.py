"""Isolamento e evidências do helper. Fluxo de navegador é provado separadamente."""
from contextlib import closing
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fitness_agent.storage import connect
from fitness_agent.tracker_storage import initialize_tracker, execute_command, load_state

HELPER = Path(__file__).resolve().parents[1] / '.agents/skills/verify-fitness-agent/scripts/control.py'
spec = importlib.util.spec_from_file_location('verification_control', HELPER)
control = importlib.util.module_from_spec(spec)
spec.loader.exec_module(control)


class TestVerificationControl(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.run = self.root / 'run-test'
        self.run.mkdir()
        (self.run / 'scratch').mkdir()
        (self.run / 'evidence').mkdir()
        self.db = self.run / 'scratch/verification.sqlite'
        initialize_tracker(self.db)
        self.fixture = {'routine': 'VERIFICATION ONLY - UI persistence', 'date': '2026-10-01',
                        'exercise': 'Hammer curl', 'load_convention': 'Weight per dumbbell',
                        'sets': [{'load_kg': 6.5, 'reps': 10, 'rir': 0},
                                 {'load_kg': 7, 'reps': 8, 'rir': None}]}
        control.write_json(self.run / 'fixture.json', self.fixture)
        self.instance = {'db': str(self.db), 'port': 12345, 'url': 'http://127.0.0.1:12345'}
        control.write_json(self.run / 'instance.json', self.instance)
        patcher = patch.object(control, 'RUNS', self.root)
        patcher.start()
        self.addCleanup(patcher.stop)

    def save(self):
        execute_command(self.db, {'action': 'addSession', 'session': {
            'id': 'verification-test', 'routineId': '', 'routine': self.fixture['routine'],
            'date': self.fixture['date'], 'origin': 'real', 'notes': 'Fixture descartável',
            'exercises': [{'exerciseId': 'hammer', 'name': self.fixture['exercise'],
                           'load_convention': self.fixture['load_convention'], 'muscle': 'Biceps',
                           'sets': self.fixture['sets']}]}})

    def test_rejects_external_run_and_database(self):
        with self.assertRaises(ValueError):
            control.run_dir(self.root.parent)
        self.assertEqual(control.run_dir(self.run), self.run)
        self.instance['db'] = str(self.root / 'personal.sqlite')
        control.write_json(self.run / 'instance.json', self.instance)
        with self.assertRaises(ValueError):
            control.manifest(self.run)

    def test_rejects_remote_url(self):
        self.instance['url'] = 'https://example.com'
        control.write_json(self.run / 'instance.json', self.instance)
        with self.assertRaises(ValueError):
            control.manifest(self.run)

    def test_checks_real_rows_and_keeps_zero_distinct_from_null(self):
        self.save()
        with patch.object(control, 'get', return_value=load_state(self.db)):
            self.assertEqual(control.verify(self.run)['passed'], 8)
        proof = json.loads((self.run / 'evidence/sqlite-proof.json').read_text(encoding='utf-8'))
        self.assertEqual([s['rir'] for s in proof['sets']], [0, None])

    def test_changed_database_fails_even_if_api_still_matches_fixture(self):
        self.save()
        previous = load_state(self.db)
        with closing(connect(self.db)) as db, db:
            db.execute('UPDATE work_sets SET rir=0 WHERE rir IS NULL')
        with patch.object(control, 'get', return_value=previous), self.assertRaises(RuntimeError):
            control.verify(self.run)
        proof = json.loads((self.run / 'evidence/sqlite-proof.json').read_text(encoding='utf-8'))
        self.assertFalse(proof['checks']['exact_sets_null_and_zero_preserved'])

    def test_empty_database_is_not_success(self):
        with patch.object(control, 'get', return_value=load_state(self.db)), self.assertRaises(RuntimeError):
            control.verify(self.run)

    def test_cleanup_preserves_proof_and_other_files(self):
        (self.run / 'stopped').write_text('server exited', encoding='utf-8')
        proof = self.run / 'evidence/proof.json'
        proof.write_text('{}', encoding='utf-8')
        outside = self.root / 'keep.txt'
        outside.write_text('keep', encoding='utf-8')
        result = control.stop(self.run)
        self.assertTrue(result['scratch_removed'])
        self.assertTrue(proof.exists())
        self.assertEqual(outside.read_text(), 'keep')
        self.assertEqual(control.stop(self.run), result)
