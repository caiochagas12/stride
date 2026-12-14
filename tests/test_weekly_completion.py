import copy
import unittest
from unittest.mock import patch
from datetime import datetime, timezone
from fitness_agent.weekly import completed_week, schedule_weekly, list_weekly
from fitness_agent.tracker_storage import execute_command, load_state
import test_tracker
import test_planning

class TestCompletionTrigger(unittest.TestCase):
    def state(self):
        return {'routines': [{'id': key} for key in 'ABCDE'], 'schedule': [],
                'sessions': [{'id': key, 'routineId': key, 'origin': 'real', 'date': '2026-10-23'} for key in 'ABCDE']}

    def clock(self):
        return datetime(2026, 10, 24, 12, tzinfo=timezone.utc)

    def test_five_distinct_routines_trigger_without_waiting_for_saturday(self):
        clock = self.clock().replace(day=23)
        self.assertEqual(tuple(map(str, completed_week(self.state(), clock))), ('2026-10-19', '2026-10-25'))

    def test_incomplete_or_repeated_routine_does_not_finish_week(self):
        state = self.state()
        state['sessions'].pop()
        self.assertIsNone(completed_week(state, self.clock()))
        state['sessions'].append({**state['sessions'][0], 'id': 'repeat'})
        self.assertIsNone(completed_week(state, self.clock()))

    def test_other_week_origin_and_future_date_do_not_fill_missing_routine(self):
        for field, value in [('date', '2026-10-18'), ('date', '2026-10-25'), ('origin', 'simulated')]:
            state = self.state()
            state['sessions'][-1][field] = value
            self.assertIsNone(completed_week(state, self.clock()))

    def test_schedule_controls_required_occurrences_and_ignores_unused_routines(self):
        state = self.state()
        state['schedule'] = [{'day': 0, 'routine_id': 'A'}, {'day': 3, 'routine_id': 'A'}]
        self.assertIsNone(completed_week(state, self.clock()))
        state['sessions'].append({**state['sessions'][0], 'id': 'second-A', 'date': '2026-10-24'})
        self.assertIsNotNone(completed_week(state, self.clock()))

    def test_empty_plan_and_naive_clock(self):
        self.assertIsNone(completed_week({'routines': [], 'sessions': [], 'schedule': []}, self.clock()))
        with self.assertRaises(ValueError):
            completed_week(self.state(), datetime(2026, 10, 24))

    def test_restart_in_next_week_catches_up_completed_week(self):
        self.assertEqual(completed_week(self.state(), self.clock().replace(day=27)), completed_week(self.state(), self.clock()))

class TestCompletionPersistence(unittest.TestCase):
    setUp = test_tracker.TestTracker.setUp
    fixture = test_planning.TestPlanning.fixture

    def test_worker_uses_completion_trigger(self):
        from fitness_agent.analysis import AnalysisWorker
        worker = AnalysisWorker(self.db)
        with patch('fitness_agent.weekly.schedule_weekly') as schedule, patch(
                'fitness_agent.analysis.process_next', side_effect=lambda *_: worker.stop.set()):
            worker.run()
        schedule.assert_called_once_with(self.db, when_complete=True)

    def test_last_save_queues_once_and_updates_same_week_after_correction(self):
        routine, item = self.fixture()
        other = copy.deepcopy(routine)
        other.update(id='r2', name='Other routine')
        execute_command(self.db, {'action': 'addRoutine', 'routine': other})
        now = datetime(2026, 10, 2, 15, tzinfo=timezone.utc)
        self.assertFalse(schedule_weekly(self.db, now, when_complete=True))
        second = copy.deepcopy(item)
        second.update(id='second', routineId='r2', routine='Other routine', date='2026-10-02')
        execute_command(self.db, {'action': 'addSession', 'session': second})
        before = load_state(self.db)
        self.assertTrue(schedule_weekly(self.db, now, when_complete=True))
        self.assertFalse(schedule_weekly(self.db, now, when_complete=True))
        self.assertEqual(load_state(self.db), before)
        self.assertEqual(len(list_weekly(self.db)), 1)
        second['date'] = '2026-10-05'
        execute_command(self.db, {'action': 'updateSession', 'session': second})
        self.assertTrue(schedule_weekly(self.db, now, when_complete=True))
        self.assertEqual(len(list_weekly(self.db)), 1)
        self.assertEqual(list_weekly(self.db)[0]['summary']['sessions'], 1)
