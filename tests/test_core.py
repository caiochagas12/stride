"""Testes sem API ou internet: banco, cálculos, segurança e ciclo de ferramentas."""
import json
import sqlite3
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from fitness_agent.storage import initialize, import_json, import_payload
from fitness_agent.tools import list_sessions, weekly_summary, call_tool, period_summary
from fitness_agent.agent import run_agent


class TestFitnessCoach(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / 'test.sqlite'
        initialize(self.db)
        self.demo = Path(__file__).resolve().parents[1] / 'demo' / 'exemplo_SIMULADO.json'

    def test_demo_never_appears_as_real(self):
        import_json(self.db, self.demo)
        real = weekly_summary(self.db, '2026-10-12')
        self.assertEqual(real['working_sets'], 0)
        self.assertEqual(real['session_count'], 0)
        self.assertFalse(real['has_data'])

    def test_demo_math_and_null_rir(self):
        import_json(self.db, self.demo)
        result = weekly_summary(self.db, '2026-10-12', origin='simulated')
        self.assertEqual(result['working_sets'], 7)
        self.assertEqual(result['session_count'], 2)
        self.assertEqual(result['by_exercise']['Puxada demonstrativa']['reps'], 31)
        self.assertEqual(result['by_exercise']['Puxada demonstrativa']['missing_rir'], 1)
        self.assertEqual(result['by_exercise']['Puxada demonstrativa']['recorded_rir'], 2)

    def test_import_is_idempotent(self):
        first = import_json(self.db, self.demo)
        again = import_json(self.db, self.demo)
        self.assertEqual(first['imported_sessions'], 2)
        self.assertEqual(again['imported_sessions'], 0)
        self.assertEqual(again['duplicates_skipped'], 2)

    def test_invalid_rir_rejected_before_import(self):
        demo = json.loads(self.demo.read_text(encoding='utf8'))
        demo['sessions'][0]['exercises'][0]['sets'][0]['rir'] = -1
        bad_path = Path(self.tmp.name) / 'invalid.json'
        bad_path.write_text(json.dumps(demo), encoding='utf8')
        with self.assertRaises(ValueError):
            import_json(self.db, bad_path)
        self.assertEqual(weekly_summary(self.db, '2026-10-12', origin='simulated')['working_sets'], 0)

    def test_unknown_tool_blocked(self):
        with self.assertRaisesRegex(ValueError, 'não autorizada'):
            call_tool('delete_all_workouts', {}, self.db)

    def test_long_period_includes_last_record_and_preserves_origin(self):
        from fitness_agent.progression import exercise_progress
        sessions = [{'date': str(date(2026, 1, 1) + timedelta(days=i)),
                     'routine': 'Long history', 'origin': 'real', 'notes': '',
                     'exercises': [{'name': 'Hammer curl', 'load_convention': 'Por halter',
                                    'sets': [{'load_kg': 10, 'reps': 10 + i, 'rir': None}]}]}
                    for i in range(101)]
        import_payload(self.db, {'sessions': sessions})
        import_payload(self.db, {'sessions': [{**sessions[-1], 'origin': 'simulated'}]})
        summary = period_summary(self.db, '2026-01-01', '2026-04-11')
        self.assertEqual(summary['session_count'], 101)
        self.assertEqual(summary['working_sets'], 101)
        self.assertEqual(summary['by_muscle']['Biceps']['reps'], sum(10 + i for i in range(101)))
        progress = exercise_progress(self.db, 'Hammer curl', '2026-01-01', '2026-04-11')
        self.assertEqual(len(progress['groups'][0]['exposures']), 101)
        self.assertEqual(progress['groups'][0]['exposures'][-1]['date'], '2026-04-11')
        self.assertEqual(period_summary(self.db, '2026-01-01', '2026-04-11', 'simulated')['session_count'], 1)

    def test_agent_uses_tool_instead_of_guessing(self):
        import_json(self.db, self.demo)
        seen = []
        def fake_model(messages, tools, model):
            seen.append(messages)
            if len(seen) == 1:
                return {'role':'assistant', 'content':'', 'tool_calls': [
                    {'type':'function', 'function': {'name':'weekly_summary', 'arguments': {'week_start':'2026-10-12'}}}]}
            tool_output = json.loads(messages[-1]['content'])
            return {'role':'assistant', 'content':f"{tool_output['working_sets']} séries encontradas."}
        result = run_agent('Analise a semana', self.db, origin='simulated', backend=fake_model, verbose=False)
        self.assertEqual(result['answer'], '7 séries encontradas.')
        self.assertEqual(result['tool_calls'][0]['tool'], 'weekly_summary')


if __name__ == '__main__':
    unittest.main()
