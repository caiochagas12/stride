import json
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from fitness_agent.storage import initialize, connect
from fitness_agent.profile import load_profile, save_profile
from fitness_agent.agent import run_agent


class TestProfile(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / 'profile.sqlite'
        initialize(self.db)

    def test_unknown_profile_does_not_migrate_database_during_read(self):
        before = self.db.read_bytes()
        result = load_profile(self.db)
        self.assertIsNone(result['version'])
        self.assertTrue(all(v is None for v in result['profile'].values()))
        self.assertEqual(self.db.read_bytes(), before)

    def test_confirmed_versions_preserve_previous_context(self):
        save_profile(self.db, {'goal': 'Objetivo de teste'}, confirmed=True)
        result = save_profile(self.db, {'goal': 'Outro objetivo de teste'}, confirmed=True)
        self.assertEqual(result['version'], 2)
        self.assertIsNone(result['profile']['weight_kg'])
        with closing(connect(self.db)) as db:
            rows = db.execute('SELECT payload FROM athlete_profile_versions ORDER BY version').fetchall()
        self.assertEqual(json.loads(rows[0][0])['goal'], 'Objetivo de teste')

    def test_invalid_or_unconfirmed_context_is_not_saved(self):
        with self.assertRaises(ValueError):
            save_profile(self.db, {'goal': 'Teste'})
        for value in [{'weight_kg': 80}, {'available_days': 8}, {'age': True},
                      {'weight_kg': float('nan')}, {'goal': ''}, {'unknown': 'x'}]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                save_profile(self.db, value, confirmed=True)
        self.assertIsNone(load_profile(self.db)['version'])

    def test_context_reaches_model_only_for_real_queries(self):
        save_profile(self.db, {'goal': 'Objetivo de teste'}, confirmed=True)
        for origin in ('real', 'simulated'):
            def backend(messages, tools, model):
                text = json.dumps(messages, ensure_ascii=False)
                self.assertEqual('Objetivo de teste' in text, origin == 'real')
                return {'role': 'assistant', 'content': 'Resposta de teste'}
            self.assertEqual(run_agent('Qual meu objetivo?', self.db, origin=origin,
                                      backend=backend, verbose=False)['answer'], 'Resposta de teste')
