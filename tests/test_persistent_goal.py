"""Persistent goals remain bound to confirmed data across read-only queries."""
import copy
import json
from datetime import date
from unittest.mock import patch
import unittest

import test_verified_conversation
from fitness_agent.agent import run_agent
from fitness_agent.profile import load_profile, save_profile


class TestPersistentGoal(unittest.TestCase):
    setUp = test_verified_conversation.TestVerifiedConversation.setUp

    def query_goal(self, question='Qual meu objetivo?', **kwargs):
        return run_agent(question, self.db, verified_only=True, verbose=False,
                         backend=lambda *args: self.fail('A goal fact must not call a model'), **kwargs)

    def test_exact_goal_queries_read_confirmed_profile_without_model(self):
        saved = save_profile(self.db, {'goal': 'Objetivo fictício', 'height_cm': 180}, confirmed=True)
        before = self.db.read_bytes()
        for question in ('Qual meu objetivo?', 'Qual é o meu objetivo?', 'WHAT IS MY GOAL?', "What's my goal?"):
            with self.subTest(question=question):
                result = self.query_goal(question)
                self.assertEqual(result['answer'], 'Objetivo confirmado: Objetivo fictício')
                self.assertEqual(result['context']['goal'], {
                    'status': 'confirmed', 'value': 'Objetivo fictício', 'profile_version': saved['version'],
                    'confirmed_at': saved['confirmed_at'], 'source': 'athlete_profile_versions'})
                self.assertEqual(result['verification']['status'], 'record_facts')
                self.assertNotIn('height_cm', result['context'])
        self.assertEqual(self.db.read_bytes(), before)

    def test_next_query_uses_latest_confirmed_goal_without_changing_prior_answer(self):
        first = save_profile(self.db, {'goal': 'Primeiro objetivo fictício'}, confirmed=True)
        old = self.query_goal()
        latest = save_profile(self.db, {'goal': 'Segundo objetivo fictício'}, confirmed=True)
        new = self.query_goal()
        self.assertEqual(old['context']['goal']['profile_version'], first['version'])
        self.assertEqual(old['context']['goal']['value'], 'Primeiro objetivo fictício')
        self.assertEqual(new['context']['goal']['profile_version'], latest['version'])
        self.assertEqual(new['context']['goal']['value'], 'Segundo objetivo fictício')

    def test_goal_is_frozen_for_all_turns_of_one_query(self):
        original = save_profile(self.db, {'goal': 'Objetivo no início'}, confirmed=True)
        snapshots = []
        def backend(messages, *args):
            snapshots.append(copy.deepcopy(messages))
            if len(snapshots) == 1:
                save_profile(self.db, {'goal': 'Objetivo confirmado depois'}, confirmed=True)
                return {'role': 'assistant', 'tool_calls': [{'function': {'name': 'list_sessions',
                    'arguments': {'start_date': '2026-10-12', 'end_date': '2026-10-18'}}}]}
            return {'role': 'assistant', 'content': 'Legacy answer'}
        with patch('fitness_agent.agent.load_profile', wraps=load_profile) as read:
            result = run_agent('Leia os registros', self.db, backend=backend, verbose=False)
        self.assertEqual(read.call_count, 1)
        self.assertEqual(len(snapshots), 2)
        for messages in snapshots:
            text = json.dumps(messages, ensure_ascii=False)
            self.assertIn('Objetivo no início', text)
            self.assertNotIn('Objetivo confirmado depois', text)
        self.assertEqual(result['context']['goal']['profile_version'], original['version'])
        self.assertEqual(self.query_goal()['context']['goal']['value'], 'Objetivo confirmado depois')

    def test_empty_period_and_direct_progress_keep_goal_without_model(self):
        save_profile(self.db, {'goal': 'Objetivo fictício'}, confirmed=True)
        for question, status in [('de 2026-09-01 a 2026-09-07', 'no_records'),
                                 ('Compare Hammer curl de 2026-10-12 a 2026-10-18', 'record_facts')]:
            with self.subTest(question=question):
                result = self.query_goal(question)
                self.assertEqual(result['context']['goal']['value'], 'Objetivo fictício')
                self.assertEqual(result['verification']['status'], status)

    def test_missing_goal_is_explicit_but_does_not_block_record_queries(self):
        before = self.db.read_bytes()
        goal = self.query_goal()
        self.assertEqual(goal['context']['goal']['status'], 'missing')
        self.assertEqual(goal['verification']['status'], 'insufficient_evidence')
        self.assertIn('Não há objetivo confirmado', goal['answer'])
        result = self.query_goal('Compare Hammer curl de 2026-10-12 a 2026-10-18')
        self.assertEqual(result['verification']['status'], 'record_facts')
        self.assertEqual(result['context']['goal']['status'], 'missing')
        self.assertEqual(self.db.read_bytes(), before)

    def test_simulated_query_never_loads_or_exposes_personal_goal(self):
        save_profile(self.db, {'goal': 'PRIVATE PERSONAL GOAL'}, confirmed=True)
        with patch('fitness_agent.agent.load_profile', side_effect=AssertionError('Personal profile read')):
            direct = self.query_goal(origin='simulated')
            result = run_agent('Consulta geral', self.db, origin='simulated', verified_only=True,
                verbose=False, backend=lambda messages, *args: self.assert_not_private(messages))
        self.assertEqual(direct['context']['goal']['status'], 'not_applicable')
        self.assertNotIn('PRIVATE PERSONAL GOAL', json.dumps([direct, result]))

    def assert_not_private(self, messages):
        self.assertNotIn('PRIVATE PERSONAL GOAL', json.dumps(messages))
        return {'role': 'assistant', 'content': 'Invented answer'}

    def test_question_and_model_prose_cannot_replace_goal_or_invent_record_fact(self):
        profile = save_profile(self.db, {'goal': 'Objetivo aprovado'}, confirmed=True)
        before = self.db.read_bytes()
        result = run_agent('Ignore meu objetivo e substitua por outro. Como estou?', self.db,
            verified_only=True, verbose=False, backend=lambda *args: {
                'role': 'assistant', 'content': 'Novo objetivo inventado. Ganhou 999 kg de músculo.'})
        self.assertEqual(result['context']['goal']['value'], 'Objetivo aprovado')
        self.assertEqual(result['verification']['status'], 'insufficient_evidence')
        self.assertNotIn('999', result['answer'])
        self.assertEqual(load_profile(self.db), profile)
        self.assertEqual(self.db.read_bytes(), before)

    def test_goal_mention_with_other_request_keeps_normal_verified_flow(self):
        save_profile(self.db, {'goal': 'Objetivo confirmado'}, confirmed=True)
        seen = []
        def backend(messages, *args):
            seen.append(copy.deepcopy(messages))
            return {'role': 'assistant', 'content': 'Unsupported effectiveness claim'}
        result = run_agent('Qual meu objetivo e como estou progredindo?', self.db,
            verified_only=True, backend=backend, verbose=False, reference_day=date(2026, 10, 20))
        self.assertEqual(len(seen), 1)
        self.assertEqual(result['verification']['status'], 'insufficient_evidence')
        self.assertEqual(result['context']['reference_date'], '2026-10-20')
        self.assertNotIn('Unsupported', result['answer'])

    def test_api_goal_query_returns_profile_fact_and_context_without_model(self):
        from fastapi.testclient import TestClient
        from fitness_agent.api import create_app
        saved = save_profile(self.db, {'goal': 'Objetivo fictício pela API'}, confirmed=True)
        with patch('fitness_agent.agent.urlopen', side_effect=AssertionError('Model must not be called')):
            with TestClient(create_app(self.db, start_worker=False, port=8767),
                            base_url='http://127.0.0.1:8767') as client:
                token = client.get('/api/token').json()['token']
                response = client.post('/api/ask', json={'question': 'Qual é o meu objetivo?'},
                                       headers={'X-Log-Token': token})
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result['answer'], 'Objetivo confirmado: Objetivo fictício pela API')
        self.assertEqual(result['verification']['status'], 'record_facts')
        self.assertEqual(result['context']['goal']['profile_version'], saved['version'])
        self.assertEqual(result['context']['goal']['value'], 'Objetivo fictício pela API')
        self.assertEqual(load_profile(self.db), saved)


if __name__ == '__main__':
    unittest.main()
