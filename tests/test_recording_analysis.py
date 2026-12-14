import copy
import unittest
from datetime import datetime, timezone
import test_tracker
import test_planning
import test_followups
from fitness_agent.followups import evaluate_followups
from fitness_agent.analysis import list_analyses
from fitness_agent.tracker_storage import execute_command, load_state
from fitness_agent.progression import progress_from_sessions
from fitness_agent.planning import candidates
from fitness_agent.change_support import exercise_observations
from fitness_agent.load_reference import load_reference
from fitness_agent.profile import save_profile
from fitness_agent.tools import list_sessions, period_summary
from fitness_agent.weekly import schedule_weekly, list_weekly


class TestRecordingAnalysis(unittest.TestCase):
    setUp = test_tracker.TestTracker.setUp
    fixture = test_planning.TestPlanning.fixture

    def test_warmup_excluded_from_agent_totals_tools_and_reference(self):
        routine, first = self.fixture()
        item = copy.deepcopy(first)
        item['id'] = 'with-warmup'; item['date'] = '2026-10-02'
        item['exercises'][0]['sets'].insert(0, {'set_type':'warmup','load_kg':100,'reps':20,'rir':None})
        item['exercises'][0]['sets'][1]['rir'] = 1
        item['exercises'][0]['sets'][2]['rir'] = 1
        item['cardio'] = [{'modality':'Walk','duration_seconds':600,'speed_kmh':4.5}]
        execute_command(self.db, {'action':'addSession','session':item})
        payload = list_analyses(self.db)[0]['evidence']
        self.assertEqual((payload['working_sets'],payload['total_reps']), (2,18))
        self.assertEqual(payload['recording_context']['warmup_sets_excluded'], 1)
        self.assertEqual(len(payload['recorded_session']['exercises'][0]['sets']),3)
        self.assertEqual(payload['session']['cardio'],item['cardio'])
        from fitness_agent.coach_review import context
        self.assertEqual(context(payload)['facts']['session.recording_context']['cardio'], item['cardio'])
        self.assertTrue(any('Aquecimento e cardio' in text for text in context(payload)['limitations']))
        self.assertEqual(len(payload['proposals']),1)
        summary=period_summary(self.db,'2026-10-02','2026-10-02')
        self.assertEqual(summary['working_sets'],2)
        queried=list_sessions(self.db,'2026-10-02','2026-10-02')['sessions'][0]
        self.assertEqual(queried['cardio'],item['cardio'])
        self.assertEqual(queried['exercises'][0]['sets'][0]['set_type'],'warmup')
        state=load_state(self.db)
        reference=load_reference(routine,routine['exercises'][0],state['sessions'])
        self.assertEqual(reference['loads'],[6.5,6.5])

    def test_drop_counts_as_work_but_blocks_automatic_progression(self):
        routine, item=self.fixture()
        item['id']='drop';item['date']='2026-10-02'
        item['exercises'][0]['sets'][1]['set_type']='drop'
        execute_command(self.db,{'action':'addSession','session':item})
        payload=list_analyses(self.db)[0]['evidence']
        self.assertEqual(payload['working_sets'],2)
        self.assertEqual(payload['proposals'],[])
        self.assertIsNone(exercise_observations(payload,routine,routine['exercises'][0]))
        progression=payload['progression'][0]['groups'][0]['comparisons'][-1]
        self.assertFalse(progression['same_loads_sets_and_order'])
        self.assertIn('special_technique_not_comparable',progression['limitations'])

    def test_superset_blocks_numeric_changes_and_preserves_group_in_tools(self):
        routine,item=self.fixture()
        item['id']='superset';item['date']='2026-10-02'
        other=copy.deepcopy(item['exercises'][0]);other.update(exerciseId='other',name='Other exercise')
        item['exercises'].append(other)
        for exercise in item['exercises']:exercise['superset_group']='A'
        execute_command(self.db,{'action':'addSession','session':item})
        payload=list_analyses(self.db)[0]['evidence']
        self.assertEqual(payload['proposals'],[])
        self.assertEqual(payload['recording_context']['superset_groups'],['A'])
        self.assertIsNone(exercise_observations(payload,routine,routine['exercises'][0]))
        queried=list_sessions(self.db,'2026-10-02','2026-10-02')['sessions'][0]
        self.assertTrue(all(e['superset_group']=='A' for e in queried['exercises']))

    def test_all_warmups_have_zero_strength_totals_and_no_progress(self):
        routine,item=self.fixture()
        item['id']='warmups';item['date']='2026-10-02'
        for entry in item['exercises'][0]['sets']:entry['set_type']='warmup'
        execute_command(self.db,{'action':'addSession','session':item})
        payload=list_analyses(self.db)[0]['evidence']
        self.assertEqual((payload['working_sets'],payload['total_reps']),(0,0))
        self.assertEqual(payload['proposals'],[])
        self.assertFalse(progress_from_sessions([item],item['exercises'][0]['name'])['has_data'])
        schedule_weekly(self.db,datetime(2026,10,4,23,tzinfo=timezone.utc))
        summary=list_weekly(self.db)[0]['summary']
        self.assertEqual(summary['working_sets'],2)
        self.assertEqual(summary['total_reps'],18)

    def test_followup_ignores_warmup_but_special_work_is_inconclusive(self):
        actual = test_followups.session()
        actual['exercises'][0]['sets'].insert(0, {'load_kg':2, 'reps':20, 'rir':None, 'set_type':'warmup'})
        observed = evaluate_followups(actual, [test_followups.approval()])[0]
        self.assertEqual(observed['status'], 'achieved')
        self.assertEqual(observed['actual_rir'], [0, None])
        actual['exercises'][0]['sets'][-1]['set_type'] = 'drop'
        observed = evaluate_followups(actual, [test_followups.approval()])[0]
        self.assertEqual(observed['status'], 'inconclusive')
        self.assertIn('special_technique_not_comparable', observed['reason_codes'])
        self.assertTrue(all(s['load_reps_met'] is None for s in observed['sets']))
