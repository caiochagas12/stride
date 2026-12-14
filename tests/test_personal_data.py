"""Proteção do banco pessoal, sempre com registros fictícios em banco temporário."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from fitness_agent.__main__ import main
from fitness_agent.agent import run_agent
from fitness_agent.storage import initialize, import_json
from fitness_agent.tools import list_sessions, weekly_summary


class TestPersonalData(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / 'fitness.db'
        patcher = patch('fitness_agent.storage.PERSONAL_DB', self.db)
        patcher.start()
        self.addCleanup(patcher.stop)
        initialize(self.db)
        self.demo = Path(__file__).resolve().parents[1] / 'demo' / 'exemplo_SIMULADO.json'

    def test_demo_import_rejected_without_writing(self):
        with self.assertRaisesRegex(ValueError, 'somente dados reais'):
            import_json(self.db, self.demo)
        self.assertFalse(weekly_summary(self.db, '2026-10-12')['has_data'])

    def test_mixed_import_rejected_before_any_write(self):
        payload = json.loads(self.demo.read_text(encoding='utf8'))
        payload['sessions'][0]['origin'] = 'real'
        filename = Path(self.temp.name) / 'mixed.json'
        filename.write_text(json.dumps(payload), encoding='utf8')
        with self.assertRaises(ValueError):
            import_json(self.db, filename)
        self.assertEqual(weekly_summary(self.db, '2026-10-12')['session_count'], 0)

    def test_real_import_and_duplicate_detection(self):
        payload = json.loads(self.demo.read_text(encoding='utf8'))
        for session in payload['sessions']:
            session['origin'] = 'real'
        filename = Path(self.temp.name) / 'test_only.json'
        filename.write_text(json.dumps(payload), encoding='utf8')
        self.assertEqual(import_json(self.db, filename)['imported_sessions'], 2)
        self.assertEqual(import_json(self.db, filename)['duplicates_skipped'], 2)
        self.assertEqual(weekly_summary(self.db, '2026-10-12')['working_sets'], 7)

    def test_simulated_queries_rejected_before_model(self):
        backend = Mock(side_effect=AssertionError('Modelo não deve ser chamado'))
        with self.assertRaises(ValueError):
            list_sessions(self.db, '2026-10-12', '2026-10-18', 'simulated')
        with self.assertRaises(ValueError):
            run_agent('Analise meus treinos', self.db, origin='simulated', backend=backend)
        backend.assert_not_called()

    def test_cli_blocks_simulated_personal_query(self):
        with contextlib.redirect_stderr(io.StringIO()) as error:
            code = main(['--db', str(self.db), 'weekly', '2026-10-12', '--origin', 'simulated'])
        self.assertEqual(code, 1)
        self.assertIn('somente dados reais', error.getvalue())

    def test_separate_demo_still_works(self):
        demo_db = Path(self.temp.name) / 'demo.sqlite'
        initialize(demo_db)
        import_json(demo_db, self.demo)
        self.assertEqual(weekly_summary(demo_db, '2026-10-12', 'simulated')['working_sets'], 7)
