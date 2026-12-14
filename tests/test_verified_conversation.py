import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from fitness_agent.agent import run_agent
from fitness_agent.api_service import ApiService
from fitness_agent.storage import initialize, import_payload


class TestVerifiedConversation(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / 'conversation.sqlite'
        initialize(self.db)
        sessions = []
        for day, load, rir in [('2026-10-12', 6, 0), ('2026-10-18', 7, None), ('2026-10-19', 8, 1)]:
            for origin in ['real', 'simulated']:
                sessions.append({'date': day, 'routine': 'A', 'origin': origin,
                                 'exercises': [{'name': 'Hammer curl', 'load_convention': 'Weight per dumbbell',
                                                'sets': [{'load_kg': load, 'reps': 10, 'rir': rir}]}]})
        import_payload(self.db, {'sessions': sessions})

    def query(self, question, message, **kwargs):
        return run_agent(question, self.db, backend=lambda *args: message, verified_only=True, verbose=False, **kwargs)

    def test_fabricated_prose_is_not_presented_as_record_fact(self):
        answer = self.query('semana de 12 de outubro de 2026', {'role': 'assistant', 'content': '999 sets and perfect recovery'})
        self.assertNotIn('999', answer['answer'])
        self.assertNotIn('perfect recovery', answer['answer'])
        self.assertIn('2 working sets', answer['answer'])
        self.assertEqual(answer['verification']['status'], 'record_facts')

    def test_no_tool_evidence_returns_explicit_limitation(self):
        answer = self.query('Como estou?', {'role': 'assistant', 'content': 'You gained 10 kg of muscle.'})
        self.assertEqual(answer['verification']['status'], 'insufficient_evidence')
        self.assertNotIn('10 kg', answer['answer'])

    def test_tool_dates_are_pinned_and_only_real_records_are_presented(self):
        message = {'role': 'assistant', 'tool_calls': [{'function': {'name': 'list_sessions',
                   'arguments': {'start_date': '2020-01-01', 'end_date': '2030-01-01', 'origin': 'simulated'}}}]}
        answer = self.query('de 2026-10-12 a 2026-10-18', message)
        self.assertEqual(answer['tool_calls'][-1]['args'], {'start_date': '2026-10-12', 'end_date': '2026-10-18'})
        self.assertEqual(len(answer['tool_calls'][-1]['result']['sessions']), 2)
        self.assertIn('RIR 0.0', answer['answer'])
        self.assertIn('RIR not recorded', answer['answer'])
        self.assertNotIn('2026-10-19', answer['answer'])

    def test_progress_keeps_program_comparisons_instead_of_model_advice(self):
        message = {'role': 'assistant', 'content': 'Increase everything!', 'tool_calls': [{'function': {
            'name': 'exercise_progress', 'arguments': {'exercise_name': 'Hammer curl',
            'start_date': '2026-10-12', 'end_date': '2026-10-18'}}}]}
        answer = self.query('Compare Hammer curl de 2026-10-12 a 2026-10-18', message)
        self.assertIn('Hammer curl', answer['answer'])
        self.assertNotIn('Increase everything', answer['answer'])
        self.assertEqual(answer['verification']['status'], 'record_facts')

    def test_no_data_never_calls_model(self):
        answer = run_agent('de 2026-09-01 a 2026-09-07', self.db, verified_only=True,
                           backend=lambda *args: self.fail('No-data request should not call model'), verbose=False)
        self.assertEqual(answer['verification']['status'], 'no_records')

    def test_english_relative_week_uses_controlled_reference_and_coverage(self):
        observed = []
        def backend(messages, *args):
            observed.extend(messages)
            return {'role': 'assistant', 'content': '999'}
        answer = run_agent('How many sets last week?', self.db, verified_only=True,
                           reference_day=date(2026, 10, 20), backend=backend, verbose=False)
        self.assertEqual(answer['tool_calls'][0]['args'], {'start_date': '2026-10-12', 'end_date': '2026-10-18'})
        context = next(message['content'] for message in observed if 'first_recorded_date' in message['content'])
        self.assertIn('2026-10-20', context)
        self.assertIn('2026-10-12', context)

    def test_api_enables_verified_mode_and_cli_keeps_existing_contract(self):
        with patch('fitness_agent.agent.run_agent', return_value={'answer': 'test'}) as run:
            ApiService(self.db).ask('question')
            self.assertTrue(run.call_args.kwargs['verified_only'])
        answer = run_agent('general question', self.db, backend=lambda *args: {'role': 'assistant', 'content': 'legacy answer'}, verbose=False)
        self.assertEqual(answer['answer'], 'legacy answer')
        self.assertNotIn('verification', answer)

    def test_ambiguous_year_still_requires_clarification(self):
        with self.assertRaises(ValueError):
            self.query('semana de 12 de outubro', {'role': 'assistant', 'content': 'fake'})

    def test_verified_ollama_request_disables_thinking_and_bounds_output(self):
        from fitness_agent.agent import ollama_chat
        from unittest.mock import MagicMock
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps({'message': {'role': 'assistant', 'content': ''}}).encode()
        with patch('fitness_agent.agent.urlopen', return_value=response) as request:
            ollama_chat([], [], 'qwen3:4b', think=False)
            payload = json.loads(request.call_args.args[0].data)
            self.assertFalse(payload['think'])
            self.assertEqual(payload['options']['num_predict'], 512)
        with patch('fitness_agent.agent.urlopen', return_value=response) as request:
            ollama_chat([], [], 'qwen3:4b')
            self.assertNotIn('think', json.loads(request.call_args.args[0].data))

    def test_explicit_exercise_comparison_does_not_depend_on_model_tool_choice(self):
        answer = run_agent('Compare Hammer curl de 2026-10-12 a 2026-10-18', self.db,
                           verified_only=True, verbose=False,
                           backend=lambda *args: self.fail('Known comparison should use the progress tool directly'))
        self.assertEqual(answer['tool_calls'][-1]['tool'], 'exercise_progress')
        self.assertIn('6 kg', answer['answer'])
        self.assertIn('7 kg', answer['answer'])
        self.assertEqual(answer['verification']['status'], 'record_facts')
