import contextlib
import io
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from fitness_agent.tools import resolve_period, weekly_summary
from fitness_agent.storage import initialize, import_json
from fitness_agent.agent import run_agent
from fitness_agent.__main__ import main

class TestPeriods(unittest.TestCase):
    def test_explicit_weeks(self):
        for phrase in ('semana de 12 de outubro de 2026.', 'semana de 12/10/2026', 'semana de 2026-10-12', 'semana de 14 de outubro de 2026'):
            with self.subTest(phrase=phrase), patch('fitness_agent.tools.date') as clock:
                clock.side_effect = date
                clock.fromisoformat.side_effect = date.fromisoformat
                self.assertEqual(resolve_period(phrase), ('2026-10-12', '2026-10-18'))
                clock.today.assert_not_called()

    def test_relative_weeks(self):
        for phrase, expected in [('semana passada', ('2026-10-12', '2026-10-18')), ('esta semana', ('2026-10-19', '2026-10-25'))]:
            for today in (date(2026,10,19), date(2026,10,25)):
                self.assertEqual(resolve_period(phrase, today), expected)
        self.assertEqual(resolve_period('semana passada', date(2027,1,1)), ('2026-12-21','2026-12-27'))

    def test_intervals(self):
        for phrase in ('de 12/10/2026 até 18/10/2026', 'entre 2026-10-12 e 2026-10-18', 'de 12 a 18 de outubro de 2026', 'de 12 de outubro de 2026 a 18 de outubro de 2026'):
            self.assertEqual(resolve_period(phrase), ('2026-10-12','2026-10-18'))
        self.assertEqual(resolve_period('de 14/10/2026 a 16/10/2026'), ('2026-10-14','2026-10-16'))

    def test_missing_year_and_invalid(self):
        for phrase in ('semana de 12 de outubro', 'semana de 31/02/2026', 'de 18/10/2026 a 12/10/2026', 'semana de 12/10'):
            with self.subTest(phrase=phrase), self.assertRaises(ValueError):
                resolve_period(phrase)
        self.assertIsNone(resolve_period('Analise meus treinos'))

    def test_numbers_that_are_not_dates_do_not_trigger_period_error(self):
        for phrase in ('Compare 80 kg por semana.', 'Tenho 5 treinos por semana.',
                       'O que 3 séries por semana mostram?',
                       'A semana agora contém cinco sessões, de 26 a 31/10.'):
            with self.subTest(phrase=phrase):
                self.assertIsNone(resolve_period(phrase))

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name)/'test.sqlite'
        initialize(self.db)
        sessions = []
        for day in ('2026-10-11','2026-10-12','2026-10-18','2026-10-19'):
            for origin in ('real','simulated'):
                sessions.append({'date': day, 'routine': 'A', 'origin': origin, 'exercises': [{'name':'Teste', 'sets':[{'load_kg':10,'reps':5}]}]})
        filename = Path(self.temp.name)/'data.json'
        filename.write_text(json.dumps({'sessions':sessions}), encoding='utf8')
        import_json(self.db, filename)

    def test_agent_corrects_model_dates_and_origin(self):
        for origin in ('real','simulated'):
            replies = iter([
                {'role':'assistant','tool_calls':[{'function':{'name':'list_sessions', 'arguments':{'start_date':'2020-01-01','end_date':'2030-01-01','origin':'wrong'}}}]},
                {'role':'assistant','content':'ok'}])
            result = run_agent('Analise meus treinos da semana de 12 de outubro de 2026.', self.db, origin=origin, backend=lambda *a:next(replies), verbose=False)
            self.assertEqual(result['tool_calls'][0]['result']['session_count'], 2)
            data = result['tool_calls'][1]['result']
            self.assertEqual(data['origin'], origin)
            self.assertEqual([s['performed_on'] for s in data['sessions']], ['2026-10-12','2026-10-18'])

    def test_no_data_without_model(self):
        with patch('fitness_agent.agent.ollama_chat', side_effect=AssertionError('no model')):
            result = run_agent('semana de 12 de outubro de 2020', self.db, verbose=False)
        self.assertIn('Não há registros', result['answer'])

    def test_explicit_interval_not_expanded(self):
        result = run_agent('de 13/10/2026 a 17/10/2026', self.db, verbose=False)
        self.assertFalse(result['tool_calls'][0]['result']['has_data'])

    def test_cli_reference_offline(self):
        with patch('fitness_agent.__main__.run_agent', side_effect=lambda *a, **kw: run_agent(*a, **kw, backend=lambda *args: {'content':'Dados simulados.'})), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(['--db',str(self.db),'ask','Analise meus treinos da semana de 12 de outubro de 2026.','--origin','simulated']), 0)
        self.assertIn('2026-10-12 a 2026-10-18', out.getvalue())
        self.assertIn('origem=simulated', out.getvalue())

    def test_weekly_cli_contract(self):
        self.assertEqual(weekly_summary(self.db,'2026-10-12')['session_count'],2)
