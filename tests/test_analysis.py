import json
import unittest
from unittest.mock import patch
import test_tracker
from fitness_agent.analysis import list_analyses, process_next, retry_analysis
from fitness_agent.profile import save_profile
from fitness_agent.tracker_storage import execute_command, load_state


class TestAutomaticAnalysis(unittest.TestCase):
    setUp = test_tracker.TestTracker.setUp
    save = test_tracker.TestTracker.save

    def test_save_queues_once_and_survives_reopening(self):
        self.save()
        self.save()
        jobs = list_analyses(self.db)
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]['status'], 'queued')
        self.assertEqual(jobs[0]['evidence']['working_sets'], 2)
        self.assertEqual(jobs[0]['evidence']['total_reps'], 18)
        self.assertEqual(jobs[0]['evidence']['rir_counts'], {'0': 1, 'unknown': 1})
        self.assertEqual(jobs[0]['evidence']['by_muscle']['Other']['missing_rir'], 1)
        test_tracker.initialize_tracker(self.db)
        self.assertEqual(list_analyses(self.db), jobs)

    def test_catalog_selection_uses_structured_backend_without_changing_injected_backend_contract(self):
        self.save()
        with patch('fitness_agent.agent.ollama_selection', return_value={'content': '{"suggestion_id":"maintain"}'}) as backend, \
                patch('fitness_agent.coach_review.review_plan', return_value={'proposal': None, 'decision': 'maintain'}):
            self.assertTrue(process_next(self.db))
        self.assertEqual(backend.call_args.kwargs, {})
        self.assertEqual(list_analyses(self.db)[0]['status'], 'completed')

    def test_ollama_selection_request_restricts_output_to_original_catalogue(self):
        from io import BytesIO
        from fitness_agent.agent import ollama_selection
        messages = [{'role': 'system', 'content': 'Only select'},
                    {'role': 'user', 'content': json.dumps({'options': {'maintain': 'Keep', 'change_1': 'Change'}})},
                    {'role': 'user', 'content': 'Correction feedback'}]
        expected = {'content': '{"suggestion_id":"change_1"}'}
        fake = BytesIO(json.dumps({'message': expected}).encode())
        with patch('fitness_agent.agent.urlopen', return_value=fake) as transport:
            self.assertEqual(ollama_selection(messages, [], 'qwen3:4b'), expected)
        request = transport.call_args.args[0]
        sent = json.loads(request.data)
        self.assertEqual(sent['format']['properties']['suggestion_id']['enum'], ['maintain', 'change_1'])
        self.assertEqual(sent['format']['required'], ['suggestion_id'])
        self.assertFalse(sent['format']['additionalProperties'])
        self.assertFalse(sent['think'])
        self.assertFalse(sent['stream'])
        self.assertNotIn('tools', sent)
        self.assertEqual(sent['messages'], messages)
        self.assertEqual(sent['options']['num_predict'], 512)
        self.assertEqual(sent['options']['num_ctx'], 8192)
        self.assertEqual(transport.call_args.kwargs['timeout'], 180)

    def test_model_uses_saved_snapshot_and_cannot_modify_workouts(self):
        save_profile(self.db, {'goal': 'Objetivo inicial'}, confirmed=True)
        self.save()
        save_profile(self.db, {'goal': 'Objetivo posterior'}, confirmed=True)
        before = load_state(self.db)
        def backend(messages, tools, model):
            evidence = json.loads(messages[-1]['content'])
            self.assertEqual(evidence['profile']['profile']['goal'], 'Objetivo inicial')
            self.assertEqual(evidence['rir_counts']['0'], 1)
            self.assertEqual(tools, [])
            return {'content': '{"suggestion_id":"maintain"}'}
        self.assertTrue(process_next(self.db, backend))
        self.assertEqual(list_analyses(self.db)[0]['status'], 'completed')
        self.assertEqual(load_state(self.db), before)
        self.assertFalse(process_next(self.db, backend))

    def test_failure_keeps_workout_and_supports_retry(self):
        self.save()
        def unavailable(*args):
            raise RuntimeError('Modelo indisponível')
        process_next(self.db, unavailable)
        job = list_analyses(self.db)[0]
        self.assertEqual(job['status'], 'failed')
        self.assertEqual(len(load_state(self.db)['sessions']), 1)
        retry_analysis(self.db, job['id'])
        process_next(self.db, lambda *args: {'content': '{"suggestion_id":"maintain"}'})
        self.assertIn('Manter a ficha', list_analyses(self.db)[0]['answer'])
        with self.assertRaises(ValueError):
            retry_analysis(self.db, job['id'])

    def test_edit_supersedes_old_analysis(self):
        self.save()
        changed = test_tracker.session()
        changed['exercises'][0]['sets'][0]['reps'] = 11
        execute_command(self.db, {'action': 'updateSession', 'session': changed})
        self.assertEqual(len(list_analyses(self.db)), 1)
        self.assertEqual(list_analyses(self.db)[0]['evidence']['total_reps'], 19)
        execute_command(self.db, {'action': 'updateSession', 'session': test_tracker.session()})
        self.assertEqual(len(list_analyses(self.db)), 1)
        self.assertEqual(list_analyses(self.db)[0]['evidence']['total_reps'], 18)

    def test_queue_and_save_are_atomic_and_invalid_sessions_do_not_queue(self):
        with patch('fitness_agent.tracker_storage.enqueue', side_effect=RuntimeError('Falha da fila')):
            with self.assertRaises(RuntimeError):
                self.save()
        self.assertEqual(load_state(self.db)['sessions'], [])
        self.assertEqual(list_analyses(self.db), [])
        invalid = test_tracker.session()
        invalid['origin'] = 'simulated'
        with self.assertRaises(ValueError):
            self.save(invalid)
        self.assertEqual(list_analyses(self.db), [])

    def test_future_history_is_excluded_and_tool_calls_are_rejected(self):
        future = test_tracker.session()
        future.update(id='later', date='2026-10-02')
        self.save(future)
        self.save()
        current = list_analyses(self.db)[0]
        self.assertEqual(current['evidence']['recent_history'], [])
        process_next(self.db, lambda *args: {'content': 'Mudar ficha', 'tool_calls': [{'function': {'name': 'delete'}}]})
        self.assertEqual(list_analyses(self.db)[1]['status'], 'failed')
        self.assertEqual(len(load_state(self.db)['sessions']), 2)

    def test_unapproved_suggestion_is_rejected(self):
        self.save()
        process_next(self.db, lambda *args: {'content': '{"suggestion_id":"increase_load"}'})
        self.assertEqual(list_analyses(self.db)[0]['status'], 'failed')
        self.assertIsNone(list_analyses(self.db)[0]['answer'])
