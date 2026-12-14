import copy,json,unittest
from contextlib import closing
from datetime import datetime,timezone
import test_tracker,test_planning
from fitness_agent.storage import connect
from fitness_agent.profile import load_profile,save_profile
from fitness_agent.analysis import list_analyses,retry_analysis
from fitness_agent.tracker_storage import load_state,execute_command
from fitness_agent.weekly import schedule_weekly,list_weekly

class TestRetryContext(unittest.TestCase):
    setUp=test_tracker.TestTracker.setUp
    fixture=test_planning.TestPlanning.fixture

    def fail(self, analysis_id):
        with closing(connect(self.db)) as db,db:
            payload=json.loads(db.execute('SELECT payload FROM workout_analyses WHERE id=?',(analysis_id,)).fetchone()[0])
            payload['coach_review']={'status':'failed','validation_error':'availability conflict'}
            db.execute("UPDATE workout_analyses SET status='completed',payload=? WHERE id=?",(json.dumps(payload),analysis_id))

    def update_profile(self):
        profile=load_profile(self.db)['profile']
        save_profile(self.db,{**profile,'available_days':5},confirmed=True)

    def test_retry_refreshes_profile_and_routines_but_keeps_old_snapshot(self):
        routine,_=self.fixture(profile={'goal':'Test','available_days':4})
        old=list_analyses(self.db)[0]['id']
        self.fail(old)
        other=copy.deepcopy(routine);other.update(id='r2',name='New routine')
        execute_command(self.db,{'action':'addRoutine','routine':other})
        self.update_profile()
        before=load_state(self.db)
        retry_analysis(self.db,old)
        current=list_analyses(self.db)[0]
        self.assertNotEqual(current['id'],old)
        self.assertEqual(current['status'],'queued')
        self.assertEqual(current['evidence']['profile']['profile']['available_days'],5)
        self.assertEqual(len(current['evidence']['routines']),2)
        self.assertEqual(load_state(self.db),before)
        with closing(connect(self.db)) as db:
            row=db.execute('SELECT status,payload FROM workout_analyses WHERE id=?',(old,)).fetchone()
            self.assertEqual(row['status'],'superseded')
            self.assertEqual(json.loads(row['payload'])['profile']['profile']['available_days'],4)

    def test_weekly_refresh_keeps_same_period_and_invalidates_old_generation(self):
        self.fixture(profile={'goal':'Test','available_days':4})
        schedule_weekly(self.db,datetime(2026,10,4,12,tzinfo=timezone.utc))
        before=list_weekly(self.db)[0]
        old=before['summary']['analysis_ids'][0]
        self.fail(old)
        self.update_profile()
        records=load_state(self.db)
        retry_analysis(self.db,old)
        after=list_weekly(self.db)
        self.assertEqual(len(after),1)
        self.assertEqual(after[0]['week_start'],before['week_start'])
        self.assertNotIn(old,after[0]['summary']['analysis_ids'])
        self.assertEqual(after[0]['summary']['profile_version'],load_profile(self.db)['version'])
        self.assertEqual(after[0]['status'],'pending')
        self.assertEqual(load_state(self.db),records)

    def test_old_workout_summary_does_not_call_model_or_claim_a_current_plan_decision(self):
        from unittest.mock import Mock
        from fitness_agent.coach_review import review_plan
        self.fixture(profile={'goal':'Test','available_days':4})
        payload=list_analyses(self.db)[0]['evidence']
        payload['latest_recorded_date']='2026-10-05'
        backend=Mock(side_effect=AssertionError('Historical summaries must not ask for a new plan'))
        result=review_plan(payload,backend)
        backend.assert_not_called()
        self.assertEqual(result['review_scope'],'historical_records')
        self.assertEqual(result['hypothesis_source'],'program_historical_records')
        self.assertEqual(result['decision'],'insufficient_data')
        self.assertIsNone(result['proposal'])
