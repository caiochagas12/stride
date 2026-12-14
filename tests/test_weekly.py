import copy
import json
import unittest
from contextlib import closing
from datetime import datetime, timezone
import test_planning
import test_tracker
from fitness_agent.weekly import due_week, schedule_weekly, list_weekly
from fitness_agent.analysis import process_next
from fitness_agent.storage import connect
from fitness_agent.tracker_storage import execute_command, load_state
from fitness_agent.planning import list_proposals, decide


class TestWeekly(unittest.TestCase):
    setUp = test_tracker.TestTracker.setUp
    fixture = test_planning.TestPlanning.fixture

    def clock(self, day=4, hour=23):
        return datetime(2026, 10, day, hour, tzinfo=timezone.utc)

    def process(self):
        def backend(messages, tools, model):
            options = json.loads(messages[-1]['content'])['options']
            return {'content': json.dumps({'suggestion_id': next(iter(options))})}
        while process_next(self.db, backend):
            pass

    def test_sunday_boundary_brasilia_and_monday_catchup(self):
        self.assertEqual(str(due_week(self.clock(hour=11))[1]), '2026-09-27')
        self.assertEqual(str(due_week(self.clock(hour=11).replace(minute=59, second=59))[1]), '2026-09-27')
        self.assertEqual(tuple(map(str, due_week(self.clock(hour=12)))), ('2026-09-28', '2026-10-04'))
        self.assertEqual(due_week(self.clock(5, 1)), due_week(self.clock()))
        with self.assertRaises(ValueError): due_week(datetime(2026, 10, 4))

    def test_no_early_run_no_duplicate_and_preserves_records(self):
        self.fixture()
        before = load_state(self.db)
        self.assertFalse(schedule_weekly(self.db, self.clock(hour=11)))
        self.assertTrue(schedule_weekly(self.db, self.clock(hour=12)))
        self.assertFalse(schedule_weekly(self.db, self.clock(5, 1)))
        self.assertEqual(load_state(self.db), before)
        summary = list_weekly(self.db)[0]['summary']
        self.assertEqual((summary['sessions'], summary['working_sets'], summary['total_reps']), (1, 2, 18))
        self.assertEqual(list_weekly(self.db)[0]['status'], 'pending')
        self.process()
        self.assertEqual(list_weekly(self.db)[0]['status'], 'completed')

    def test_all_routines_in_week_eligible_and_explicit_approval(self):
        routine, item = self.fixture()
        other = copy.deepcopy(routine); other['id'] = 'r2'; other['name'] = 'Ficha B'
        execute_command(self.db, {'action': 'addRoutine', 'routine': other})
        second = copy.deepcopy(item); second.update(id='second', routineId='r2', routine='Ficha B', date='2026-10-02')
        execute_command(self.db, {'action': 'addSession', 'session': second})
        before = load_state(self.db)
        schedule_weekly(self.db, self.clock())
        self.process()
        proposals = [p for p in list_proposals(self.db) if p['status'] == 'pending']
        self.assertEqual({p['payload']['routine_id'] for p in proposals}, {'r1', 'r2'})
        self.assertEqual(load_state(self.db), before)
        for proposal in proposals: decide(self.db, proposal['id'], 'approve')
        self.assertTrue(all(p['status'] == 'approved' for p in list_proposals(self.db)))
        self.assertEqual(load_state(self.db)['sessions'], before['sessions'])

    def test_edit_other_historical_session_invalidates_weekly_proposal(self):
        _, item = self.fixture()
        older = copy.deepcopy(item); older.update(id='older', date='2026-09-20')
        execute_command(self.db, {'action': 'addSession', 'session': older})
        schedule_weekly(self.db, self.clock()); self.process()
        proposal = next(p for p in list_proposals(self.db) if p['status'] == 'pending')
        older['exercises'][0]['sets'][0]['reps'] = 7
        execute_command(self.db, {'action': 'updateSession', 'session': older})
        decide(self.db, proposal['id'], 'approve')
        self.assertEqual(next(p for p in list_proposals(self.db) if p['id'] == proposal['id'])['status'], 'stale')

    def test_weekly_totals_exclude_previous_week_and_unknown_rir(self):
        _, item = self.fixture(rir=None)
        older = copy.deepcopy(item); older.update(id='older', date='2026-09-27')
        execute_command(self.db, {'action': 'addSession', 'session': older})
        schedule_weekly(self.db, self.clock())
        summary = list_weekly(self.db)[0]['summary']
        self.assertEqual(summary['sessions'], 1)
        self.assertEqual(summary['missing_rir'], 2)
        self.process()
        self.assertEqual([p for p in list_proposals(self.db) if p['status'] == 'pending'], [])

    def test_failed_model_is_visible_and_records_remain(self):
        self.fixture(); schedule_weekly(self.db, self.clock())
        before = load_state(self.db)
        while process_next(self.db, lambda *args: {'content': 'invalid'}): pass
        self.assertEqual(list_weekly(self.db)[0]['status'], 'failed')
        self.assertEqual(load_state(self.db), before)
    def test_no_replanning_from_week_when_newer_workout_exists(self):
        _, item = self.fixture()
        newer = copy.deepcopy(item); newer.update(id='newer', date='2026-10-05')
        execute_command(self.db, {'action': 'addSession', 'session': newer})
        schedule_weekly(self.db, self.clock(5, 12))
        with closing(connect(self.db)) as db:
            row = db.execute("SELECT payload FROM workout_analyses WHERE revision LIKE 'weekly:%'").fetchone()
            self.assertEqual(json.loads(row['payload'])['proposals'], [])

    def test_repeated_routine_uses_latest_exposure_and_inclusive_sunday(self):
        _, item = self.fixture()
        last = copy.deepcopy(item); last.update(id='sunday', date='2026-10-04')
        execute_command(self.db, {'action': 'addSession', 'session': last})
        schedule_weekly(self.db, self.clock())
        summary = list_weekly(self.db)[0]['summary']
        self.assertEqual(summary['sessions'], 2)
        self.assertEqual(len(summary['analysis_ids']), 1)
        with closing(connect(self.db)) as db:
            row = db.execute('SELECT session_key FROM workout_analyses WHERE id=?', (summary['analysis_ids'][0],)).fetchone()
            self.assertEqual(row['session_key'], 'sunday')

    def test_report_endpoint(self):
        from fastapi.testclient import TestClient
        from fitness_agent.api import create_app
        self.fixture(); schedule_weekly(self.db, self.clock())
        with TestClient(create_app(self.db, start_worker=False, port=8767), base_url='http://127.0.0.1:8767') as client:
            response = client.get('/api/weekly-reviews')
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()[0]['week_start'], '2026-09-28')

    def test_late_session_refreshes_same_week_without_duplicate_ticks(self):
        _, item = self.fixture()
        schedule_weekly(self.db, self.clock(hour=12))
        old_id = list_weekly(self.db)[0]['summary']['analysis_ids'][0]
        later = copy.deepcopy(item); later.update(id='late-sunday', date='2026-10-04')
        execute_command(self.db, {'action': 'addSession', 'session': later})
        self.assertTrue(schedule_weekly(self.db, self.clock()))
        reviews = list_weekly(self.db)
        self.assertEqual(len(reviews), 1)
        self.assertEqual(reviews[0]['summary']['sessions'], 2)
        new_id = reviews[0]['summary']['analysis_ids'][0]
        self.assertNotEqual(new_id, old_id)
        self.assertFalse(schedule_weekly(self.db, self.clock()))
        with closing(connect(self.db)) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM weekly_reviews').fetchone()[0], 1)
            self.assertEqual(db.execute('SELECT session_key FROM workout_analyses WHERE id=?', (new_id,)).fetchone()[0], 'late-sunday')

    def test_historical_edit_refreshes_and_invalidates_only_pending_decisions(self):
        _, item = self.fixture()
        older = copy.deepcopy(item); older.update(id='older', date='2026-09-20')
        execute_command(self.db, {'action': 'addSession', 'session': older})
        schedule_weekly(self.db, self.clock()); self.process()
        pending = next(p for p in list_proposals(self.db) if p['status'] == 'pending')
        decided = {}
        with closing(connect(self.db)) as db, db:
            for status in ('approved', 'rejected', 'reverted'):
                cursor = db.execute('INSERT INTO training_proposals(analysis_id,option_key,payload,status) VALUES (?,?,?,?)',
                                    (pending['analysis_id'], 'already-' + status, json.dumps(pending['payload']), status))
                decided[cursor.lastrowid] = status
        older['exercises'][0]['sets'][0]['reps'] = 7
        execute_command(self.db, {'action': 'updateSession', 'session': older})
        self.assertTrue(schedule_weekly(self.db, self.clock()))
        proposals = list_proposals(self.db)
        self.assertEqual(next(p for p in proposals if p['id'] == pending['id'])['status'], 'stale')
        self.assertEqual({p['id']: p['status'] for p in proposals if p['id'] in decided}, decided)
        self.assertFalse(schedule_weekly(self.db, self.clock()))

    def test_refresh_supersedes_running_snapshot_without_reusing_its_identity(self):
        _, item = self.fixture()
        schedule_weekly(self.db, self.clock())
        old_id = list_weekly(self.db)[0]['summary']['analysis_ids'][0]
        def finish_obsolete_request(*args):
            edited = copy.deepcopy(item); edited['exercises'][0]['sets'][0]['reps'] = 9
            execute_command(self.db, {'action': 'updateSession', 'session': edited})
            self.assertTrue(schedule_weekly(self.db, self.clock()))
            return {'content': '{"suggestion_id":"maintain"}'}
        self.assertTrue(process_next(self.db, finish_obsolete_request))
        new_id = list_weekly(self.db)[0]['summary']['analysis_ids'][0]
        self.assertNotEqual(new_id, old_id)
        with closing(connect(self.db)) as db:
            old = db.execute('SELECT status,answer FROM workout_analyses WHERE id=?', (old_id,)).fetchone()
            self.assertEqual((old['status'], old['answer']), ('superseded', None))
            self.assertEqual(db.execute('SELECT COUNT(*) FROM training_proposals WHERE analysis_id=?', (old_id,)).fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT status FROM workout_analyses WHERE id=?', (new_id,)).fetchone()[0], 'queued')

    def test_new_week_session_and_plan_approval_do_not_restart_old_week(self):
        _, item = self.fixture()
        schedule_weekly(self.db, self.clock()); self.process()
        proposal = next(p for p in list_proposals(self.db) if p['status'] == 'pending')
        decide(self.db, proposal['id'], 'approve')
        self.assertFalse(schedule_weekly(self.db, self.clock()))
        later = copy.deepcopy(item); later.update(id='monday', date='2026-10-05')
        execute_command(self.db, {'action': 'addSession', 'session': later})
        self.assertFalse(schedule_weekly(self.db, self.clock(5, 12)))

    def test_legacy_summary_upgrades_without_replaying_unchanged_analysis(self):
        self.fixture(); schedule_weekly(self.db, self.clock()); self.process()
        with closing(connect(self.db)) as db, db:
            row = db.execute('SELECT week_start,payload FROM weekly_reviews').fetchone()
            old = json.loads(row['payload'])
            for key in ('source_signature', 'profile_version', 'generation'):
                old.pop(key, None)
            db.execute('UPDATE weekly_reviews SET payload=? WHERE week_start=?', (json.dumps(old), row['week_start']))
            count = db.execute('SELECT COUNT(*) FROM workout_analyses').fetchone()[0]
        self.assertFalse(schedule_weekly(self.db, self.clock()))
        self.assertEqual(list_weekly(self.db)[0]['summary']['analysis_ids'], old['analysis_ids'])
        with closing(connect(self.db)) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM workout_analyses').fetchone()[0], count)

    def test_correcting_date_outside_week_refreshes_to_empty_summary(self):
        _, item = self.fixture()
        schedule_weekly(self.db, self.clock())
        item['date'] = '2026-10-05'
        execute_command(self.db, {'action': 'updateSession', 'session': item})
        self.assertTrue(schedule_weekly(self.db, self.clock(5, 12)))
        review = list_weekly(self.db)[0]
        self.assertEqual(review['summary']['sessions'], 0)
        self.assertEqual(review['summary']['analysis_ids'], [])
        self.assertEqual(review['status'], 'no_data')
        self.assertEqual(len(load_state(self.db)['sessions']), 1)
        self.assertFalse(schedule_weekly(self.db, self.clock(5, 12)))
