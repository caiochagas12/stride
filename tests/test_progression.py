import copy
import unittest
import test_tracker
from fitness_agent.progression import exercise_key, progress_from_sessions, exercise_progress


class TestProgression(unittest.TestCase):
    setUp = test_tracker.TestTracker.setUp
    save = test_tracker.TestTracker.save

    def pair(self):
        a = test_tracker.session()
        a['exercises'][0].update(name='Rosca Scott com halter', load_convention='Por halter')
        b = copy.deepcopy(a)
        b.update(id='second', date='2026-10-02')
        b['exercises'][0].update(name='Preacher Curl', load_convention='Weight per dumbbell')
        b['exercises'][0]['sets'][0]['reps'] += 1
        return a, b

    def test_alias_case_and_portuguese_are_one_identity(self):
        self.assertEqual(exercise_key(' ROSCA SCOTT COM HALTER '), exercise_key('Preacher Curl'))
        a, b = self.pair()
        result = progress_from_sessions([b, a], 'preacher curl')
        group = result['groups'][0]
        self.assertEqual(len(group['exposures']), 2)
        comparison = group['comparisons'][0]
        self.assertEqual(comparison['reps_delta_at_same_recorded_work'], 1)
        self.assertEqual(comparison['rir_delta_by_set'], [0, None])

    def test_conventions_unknowns_and_different_movements_do_not_merge(self):
        a, b = self.pair()
        for value, count in [('Anilhas por lado', 2), ('Não informada', 1)]:
            b['exercises'][0]['load_convention'] = value
            result = progress_from_sessions([a, b], 'Preacher Curl')
            self.assertEqual(len(result['groups']), count)
            self.assertTrue(all(not g['comparisons'] for g in result['groups']))
        b['exercises'][0]['name'] = 'Barbell curl'
        self.assertEqual(len(progress_from_sessions([a, b], 'Preacher Curl')['groups'][0]['exposures']), 1)

    def test_changed_sets_load_or_order_are_not_called_equal_work(self):
        a, b = self.pair()
        for change in ('sets', 'load', 'order'):
            current = copy.deepcopy(b)
            if change == 'sets': current['exercises'][0]['sets'].pop()
            if change == 'load': current['exercises'][0]['sets'][0]['load_kg'] += 1
            if change == 'order':
                other = copy.deepcopy(current['exercises'][0]); other['name'] = 'Other movement'
                current['exercises'].insert(0, other)
            comparison = progress_from_sessions([a, current], 'Preacher Curl')['groups'][0]['comparisons'][0]
            self.assertFalse(comparison['same_loads_sets_and_order'])
            self.assertIsNone(comparison['reps_delta_at_same_recorded_work'])

    def test_tool_filters_origin_dates_and_does_not_write(self):
        a, b = self.pair()
        self.save(a); self.save(b)
        before = self.db.read_bytes()
        result = exercise_progress(self.db, 'Preacher Curl', '2026-10-01', '2026-10-01')
        self.assertEqual(len(result['groups'][0]['exposures']), 1)
        self.assertFalse(exercise_progress(self.db, 'Preacher Curl', '2026-10-01', '2026-10-03', 'simulated')['has_data'])
        self.assertFalse(exercise_progress(self.db, 'Unknown', '2026-10-01', '2026-10-03')['has_data'])
        self.assertEqual(self.db.read_bytes(), before)

    def test_agent_cannot_change_explicit_period_for_progress_tool(self):
        from fitness_agent.agent import run_agent
        a, b = self.pair(); self.save(a); self.save(b)
        def backend(messages, tools, model):
            if messages[-1]['role'] == 'tool':
                import json
                result = json.loads(messages[-1]['content'])
                self.assertEqual(result['start_date'], '2026-10-01')
                self.assertEqual(result['end_date'], '2026-10-01')
                self.assertEqual(len(result['groups'][0]['exposures']), 1)
                return {'role': 'assistant', 'content': 'Uma exposição.'}
            return {'role': 'assistant', 'content': '', 'tool_calls': [{'function': {
                'name': 'exercise_progress', 'arguments': {'exercise_name': 'Preacher Curl',
                    'start_date': '2020-01-01', 'end_date': '2020-01-07', 'origin': 'simulated'}}}]}
        result = run_agent('Compare de 2026-10-01 a 2026-10-01', self.db, backend=backend, verbose=False)
        trace = result['tool_calls'][-1]
        self.assertEqual(trace['result']['start_date'], '2026-10-01')
        self.assertEqual(trace['result']['end_date'], '2026-10-01')
        self.assertEqual(len(trace['result']['groups'][0]['exposures']), 1)
        self.assertIn('RIR não informado', result['answer'])
        self.assertIn('não há duas exposições', result['answer'])

    def test_serve_honors_explicit_database(self):
        from unittest.mock import patch
        from fitness_agent.__main__ import main
        with patch('fitness_agent.logging_ui.serve') as serve:
            self.assertEqual(main(['--db', str(self.db), 'serve', '--port', '8767', '--no-browser']), 0)
            self.assertEqual(serve.call_args.kwargs['db_path'], str(self.db))
