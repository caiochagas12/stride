import copy
import json
import unittest
import test_tracker
import test_interventions
from fitness_agent.analysis import list_analyses
from fitness_agent.coach_review import DOMAINS, review_plan
from fitness_agent.followups import intervention_assessments
from fitness_agent.tracker_storage import execute_command, load_state

class TestFollowupFeedback(unittest.TestCase):
    setUp = test_tracker.TestTracker.setUp
    fixture = test_interventions.TestInterventionIntegration.fixture

    def test_python_keeps_the_recorded_target_status_out_of_the_model_contract(self):
        observed = self.fixture()
        second = {**copy.deepcopy(observed),'id':'second','date':'2026-10-04'}
        execute_command(self.db,{'action':'addSession','session':second})
        payload = list_analyses(self.db)[0]['evidence']
        before = load_state(self.db)
        calls = []
        def backend(messages,*args):
            calls.append(copy.deepcopy(messages))
            response = {'decision':'maintain','assessment':{d:'maintain' for d in DOMAINS},
                        'hypothesis':'no_broad_change','uncertainties':['rir_unknown'],
                        'evidence_ids':['history.interventions'],
                        'reference_ids':[],'changes':[],'schedule':None}
            return {'content':json.dumps(response)}
        result = review_plan(payload,backend)
        self.assertEqual(len(calls),1)
        self.assertEqual(result['intervention_assessments'],intervention_assessments(payload))
        self.assertEqual(load_state(self.db),before)

    def test_source_is_bound_without_rewriting_model_response(self):
        observed = self.fixture()
        second = {**copy.deepcopy(observed),'id':'second','date':'2026-10-04'}
        execute_command(self.db,{'action':'addSession','session':second})
        payload = list_analyses(self.db)[0]['evidence']
        response = {'decision':'maintain','assessment':{d:'maintain' for d in DOMAINS},
                    'hypothesis':'no_broad_change','uncertainties':['rir_unknown'],
                    'evidence_ids':['profile.goal'],'reference_ids':[],'changes':[],'schedule':None}
        original = copy.deepcopy(response)
        result = review_plan(payload,lambda *args:{'content':json.dumps(response)})
        self.assertEqual(response,original)
        self.assertEqual(result['program_bound_evidence_ids'],['history.interventions'])
        self.assertTrue(any(item['id']=='history.interventions' for item in result['recorded_facts']))
