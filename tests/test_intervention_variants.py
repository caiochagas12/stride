import copy
import unittest
import test_followups
from fitness_agent.followups import intervention_summary, evaluate_followups, awaiting_intervention

class TestInterventionVariants(unittest.TestCase):
    def pair(self):
        machine = {**test_followups.exercise('Row'), 'exerciseId':'row-machine', 'equipment':'machine', 'load_convention':'Plates per side'}
        cable = {**copy.deepcopy(machine), 'exerciseId':'row-cable', 'equipment':'cable'}
        for target in cable['nextTargets']:
            target['load_kg'] = 9
        decisions = [test_followups.approval(1,machine),test_followups.approval(2,cable)]
        session = test_followups.session()
        session['exercises'] = [{**copy.deepcopy(machine), 'sets':copy.deepcopy(session['exercises'][0]['sets'])},
                                {**copy.deepcopy(cable), 'sets':copy.deepcopy(session['exercises'][0]['sets'])}]
        return machine,cable,decisions,session

    def test_both_equipment_targets_survive_and_observations_are_not_swapped(self):
        machine,cable,decisions,first = self.pair()
        second = {**copy.deepcopy(first), 'id':'second', 'date':'2026-10-04'}
        summary = intervention_summary([first,second], decisions, '2026-10-01','2026-10-10')
        self.assertEqual(len(summary['interventions']),2)
        items = {item['proposal_id']:item for item in summary['interventions']}
        self.assertEqual(items[1]['execution_assessment'],'target_recorded')
        self.assertEqual(items[1]['reassessment']['status'],'ready_for_record_review')
        self.assertEqual(items[2]['execution_assessment'],'different_recorded_load')
        self.assertEqual(items[2]['reassessment']['status'],'awaiting_execution')
        self.assertFalse(awaiting_intervention({'interventions':summary},'a',machine))
        self.assertTrue(awaiting_intervention({'interventions':summary},'a',cable))
        self.assertEqual(items[1]['observations'][0]['actual_rir'],[0,None])

    def test_other_equipment_cannot_count_as_the_approved_target(self):
        machine,cable,decisions,session = self.pair()
        session['exercises'] = session['exercises'][1:]
        result = evaluate_followups(session,decisions[:1])[0]
        self.assertEqual(result['status'],'inconclusive')
        self.assertIn('different_equipment',result['reason_codes'])

    def test_old_saved_followup_still_blocks_a_new_change_without_guessing_equipment(self):
        machine,_,_,_ = self.pair()
        old = {'interventions':{'interventions':[{'routine_id':'a','exercise':'Row','reassessment':{'status':'awaiting_execution'}}]}}
        self.assertTrue(awaiting_intervention(old,'a',machine))

    def test_python_preserves_each_equipment_target(self):
        from fitness_agent.followups import intervention_assessments
        _,_,decisions,first = self.pair()
        summary = intervention_summary([first],decisions,'2026-10-01','2026-10-10')
        payload = {'interventions':summary}
        expected = intervention_assessments(payload)
        self.assertEqual(sorted((item['proposal_id'], item['equipment']) for item in expected), [(1, 'machine'), (2, 'cable')])
