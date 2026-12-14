import copy
import json
import unittest
import test_tracker
import test_planning
import test_coach_review
from evaluate_phase1 import prepare
from fitness_agent.analysis import process_next
from fitness_agent.coach_review import validate_review
from fitness_agent.planning import candidates, list_proposals
from fitness_agent.review_presentation import proposal_justification
from fitness_agent.tracker_storage import load_state


class TestProposalJustification(unittest.TestCase):
    setUp = test_tracker.TestTracker.setUp
    fixture = test_planning.TestPlanning.fixture
    response = test_coach_review.TestCoachReview.response

    def test_progression_snapshot_has_goal_exact_records_and_target_arithmetic(self):
        payload = prepare(self, 'qualified_progression')
        explanation = payload['proposals'][0]['justification']
        self.assertEqual(explanation['goal']['text'], payload['profile']['profile']['goal'])
        self.assertEqual(explanation['goal']['profile_version'], payload['profile']['version'])
        self.assertEqual([r['date'] for r in explanation['records']], ['2026-10-01', '2026-10-02'])
        self.assertEqual(explanation['records'][-1]['sets'], payload['session']['exercises'][0]['sets'])
        text = ' '.join(c['text'] for c in explanation['calculations'])
        self.assertIn('6.5 → 7 kg (+0.5)', text)
        self.assertIn('12 → 8 (-4)', text)
        self.assertIn('12 + 12 = 24', text)
        self.assertIn('2/2 séries', text)
        self.assertTrue(explanation['approval_required'])
        payload['session']['exercises'][0]['sets'][0]['reps'] = 999
        self.assertEqual(explanation['records'][-1]['sets'][0]['reps'], 12)

    def test_unrelated_origin_future_and_same_day_history_are_not_used(self):
        payload = prepare(self, 'qualified_progression')
        proposal = payload['proposals'][0]
        foreign = copy.deepcopy(payload['recent_history'][0])
        foreign.update(id='foreign', origin='simulated')
        future = copy.deepcopy(foreign); future.update(id='future', origin='real', date='2026-10-03')
        same = copy.deepcopy(future); same.update(id='same-day', date=payload['session']['date'])
        other_routine = copy.deepcopy(foreign); other_routine.update(id='other', origin='real', routineId='other')
        payload['recent_history'] += [foreign, future, same, other_routine]
        for session in [payload['session'], *payload['recent_history']]:
            session['exercises'].append({'exerciseId':'unrelated','name':'Unrelated exercise', 'load_convention':'Por halter', 'sets':[{'load_kg':999,'reps':1,'rir':0}]})
        explanation = proposal_justification(proposal, payload)
        self.assertEqual(len(explanation['records']),2)
        self.assertTrue(all(r['exercise'] == 'Preacher Curl' for r in explanation['records']))
        self.assertNotIn('999', json.dumps(explanation))
        self.assertNotIn('foreign', json.dumps(explanation))

    def test_unknown_rir_remains_unknown_and_no_goal_is_invented(self):
        payload = prepare(self, 'unknown_rir')
        planned = payload['routines'][0]['exercises'][0]
        proposal = {'routine_id':'r1','exercise_id':planned['exerciseId'], 'before':planned,
                    'after':{**planned,'restSeconds':150}}
        payload['profile']['confirmed_at'] = None
        explanation = proposal_justification(proposal,payload)
        self.assertIsNone(explanation['goal']['text'])
        self.assertIsNone(explanation['goal']['profile_version'])
        self.assertIsNone(explanation['records'][0]['sets'][0]['rir'])
        self.assertTrue(any('RIR desconhecido' in s for s in explanation['uncertainties']))
        self.assertIn('120 → 150; diferença = +30', ' '.join(c['text'] for c in explanation['calculations']))

    def test_different_convention_is_not_explained_as_equivalent(self):
        payload = prepare(self, 'different_conventions')
        planned=payload['routines'][0]['exercises'][0]
        proposal={'routine_id':'r1','exercise_id':planned['exerciseId'],'before':planned,'after':{**planned,'restSeconds':150}}
        explanation=proposal_justification(proposal,payload)
        self.assertEqual([r['date'] for r in explanation['records']],['2026-10-01'])
        self.assertTrue(any('incompatível' in s for s in explanation['uncertainties']))
        self.assertNotIn('mesmas cargas',json.dumps(explanation,ensure_ascii=False))

    def test_plan_proposal_gets_verified_fields_without_model_arithmetic(self):
        payload = prepare(self,'short_history')
        result=validate_review(self.response(),payload)
        explanation=result['justification']
        self.assertEqual(explanation['goal']['text'],payload['profile']['profile']['goal'])
        text=' '.join(c['text'] for c in explanation['calculations'])
        self.assertIn('RIR mínimo, 1 → 2; diferença = +1',text)
        self.assertIn('Não é volume semanal realizado',text)
        self.assertEqual(len(explanation['records']),1)

    def test_targets_with_changed_convention_do_not_compare_loads(self):
        payload = prepare(self, 'qualified_progression')
        proposal = copy.deepcopy(payload['proposals'][0])
        proposal['after']['load_convention'] = 'Plates per side'
        explanation = proposal_justification(proposal, payload)
        text = ' '.join(c['text'] for c in explanation['calculations'])
        self.assertIn('7 kg × 8 reps', text)
        self.assertNotIn('Carga: 6.5 → 7', text)

    def test_replacement_cites_confirmed_constraints_without_transferring_load(self):
        self.fixture(name='Overhead triceps extension',profile={'goal':'Teste','available_days':4,'excluded_exercises':['Overhead triceps extension'],'accepted_exercises':['Triceps pushdown']})
        from fitness_agent.analysis import list_analyses
        payload=list_analyses(self.db)[0]['evidence']
        explanation=payload['proposals'][0]['justification']
        text=' '.join(c['text'] for c in explanation['calculations'])
        self.assertIn('explicitamente excluídos',text)
        self.assertIn('explicitamente aceitas',text)
        self.assertIn('Carga não é transferida',text)
        self.assertNotIn('nextTargets',payload['proposals'][0]['after'])

    def test_saved_explanation_does_not_apply_proposal_or_change_execution(self):
        prepare(self,'qualified_progression')
        before=load_state(self.db)
        def choose(messages, *_):
            options=json.loads(messages[-1]['content'])['options']
            selected=next((key for key in options if key.startswith('change_')), 'maintain')
            return {'content':json.dumps({'suggestion_id':selected})}
        while process_next(self.db,backend=choose):
            pass
        proposal=list_proposals(self.db)[0]
        self.assertEqual(proposal['status'],'pending')
        self.assertTrue(proposal['payload']['justification']['approval_required'])
        self.assertEqual(load_state(self.db),before)
