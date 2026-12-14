"""Combined context scenarios using disposable records and controlled responses."""
import copy
import json
import unittest

import test_planning
import test_tracker
from fitness_agent.analysis import list_analyses
from fitness_agent.coach_review import DOMAINS, context, review_plan
from fitness_agent.planning import list_proposals
from fitness_agent.review_protocol import uncertainty_catalogue
from fitness_agent.tracker_storage import load_state


class TestContextUncertainty(unittest.TestCase):
    setUp = test_tracker.TestTracker.setUp
    fixture = test_planning.TestPlanning.fixture

    def payload(self, rir=1):
        self.fixture(rir=rir, profile={'goal': 'Objetivo fictício', 'available_days': 4})
        return list_analyses(self.db)[0]['evidence']

    @staticmethod
    def maintain(**updates):
        return {'decision': 'maintain', 'hypothesis': 'no_broad_change',
                'assessment': {key: 'maintain' for key in DOMAINS},
                'uncertainties': [], 'evidence_ids': [], 'reference_ids': [],
                'changes': [], 'schedule': None, **updates}

    def run_review(self, payload, response):
        original = copy.deepcopy(payload)
        state, proposals = load_state(self.db), list_proposals(self.db)
        result = review_plan(payload, lambda *args: {'content': json.dumps(response)})
        self.assertEqual(payload, original)
        self.assertEqual(load_state(self.db), state)
        self.assertEqual(list_proposals(self.db), proposals)
        return result

    def test_missing_goal_takes_priority_without_hiding_confirmed_exclusion(self):
        payload = self.payload()
        payload['profile']['profile'].update(goal=None, excluded_exercises=['Preacher Curl'])
        self.assertEqual(len(context(payload)['constraint_violations']), 1)
        result = self.run_review(payload, self.maintain(decision='insufficient_data',
            hypothesis='context_missing', uncertainties=['goal_missing']))
        self.assertEqual(result['decision'], 'insufficient_data')
        self.assertIsNone(result['proposal'])
        self.assertTrue(all(value == 'insufficient_data' for value in result['assessment'].values()))
        self.assertIn('Objetivo confirmado ausente.', result['uncertainties'])
        self.assertEqual(len(context(payload)['constraint_violations']), 1)

    def test_partial_unknown_rir_does_not_erase_zero_or_confirm_performed_rest(self):
        payload = self.payload()
        sets = payload['session']['exercises'][0]['sets']
        sets[0]['rir'], sets[1]['rir'] = 0, None
        payload['rir_counts'] = {'0': 1, 'unknown': 1}
        self.assertEqual(payload['routines'][0]['exercises'][0]['restSeconds'], 120)
        facts = context(payload)['facts']['session.effort']
        self.assertEqual(facts, {'0': 1, 'unknown': 1})
        result = self.run_review(payload, self.maintain(uncertainties=[
            'rir_unknown', 'performed_rest_unknown', 'recovery_unmeasured']))
        self.assertTrue(any('nessas séries' in text for text in result['uncertainties']))
        self.assertIn('O descanso efetivamente realizado não foi registrado.', result['uncertainties'])
        self.assertIn('Sono, dor e recuperação atuais não foram medidos nesta análise.', result['uncertainties'])
        self.assertIsNone(result['proposal'])
        self.assertEqual(result['decision'], 'maintain')
        self.assertEqual(result['assessment']['rir'], 'maintain')
        self.assertEqual(payload['rir_counts'], {'0': 1, 'unknown': 1})

    def test_all_missing_rir_contradiction_is_returned_to_model_before_acceptance(self):
        payload = self.payload(rir=None)
        original, state = copy.deepcopy(payload), load_state(self.db)
        calls, stages = [], []
        def backend(messages, *args):
            calls.append(copy.deepcopy(messages))
            response = self.maintain(uncertainties=['rir_unknown'])
            if len(calls) > 1:
                response['assessment']['rir'] = 'insufficient_data'
            return {'content': json.dumps(response)}
        result = review_plan(payload, backend, structured=True,
                             observer=lambda stage, attempt: stages.append((stage, attempt)))
        self.assertEqual(len(calls), 2)
        self.assertIn('assessment.rir', calls[1][-1]['content'])
        self.assertIn(('review_rejected', 1), stages)
        self.assertIn(('review_verified', 2), stages)
        self.assertEqual(result['decision'], 'maintain')
        self.assertEqual(result['assessment']['rir'], 'insufficient_data')
        self.assertEqual(result['assessment']['split'], 'maintain')
        self.assertIsNone(result['proposal'])
        self.assertEqual(payload, original)
        self.assertEqual(load_state(self.db), state)
        self.assertEqual(list_proposals(self.db), [])

    def test_repeated_missing_rir_contradiction_blocks_instead_of_silent_fix(self):
        payload = self.payload(rir=None)
        calls = []
        def backend(*args):
            calls.append(1)
            return {'content': json.dumps(self.maintain(uncertainties=['rir_unknown']))}
        with self.assertRaisesRegex(ValueError, 'assessment.rir'):
            review_plan(payload, backend, structured=True)
        self.assertEqual(len(calls), 2)
        self.assertEqual(list_proposals(self.db), [])

    def test_zero_rir_is_known_without_forcing_effort_refusal(self):
        payload = self.payload(rir=0)
        self.assertNotIn('rir_unknown', uncertainty_catalogue(payload))
        result = self.run_review(payload, self.maintain())
        self.assertEqual(result['decision'], 'maintain')
        self.assertEqual(result['assessment']['rir'], 'maintain')

    def test_all_unknown_rir_blocks_target_change_and_preserves_plan(self):
        payload = self.payload(rir=None)
        response = self.maintain(decision='propose', hypothesis='supported_change',
            uncertainties=['rir_unknown'], evidence_ids=['session.effort'],
            changes=[{'action': 'edit_exercise', 'routine_id': 'r1', 'exercise_id': 'custom-test',
                      'values': {'targetRirMin': 2, 'targetRirMax': 3}}])
        response['assessment']['rir'] = 'propose'
        before, original = load_state(self.db), copy.deepcopy(payload)
        calls = []
        def backend(*args):
            calls.append(1)
            return {'content': json.dumps(response)}
        with self.assertRaisesRegex(ValueError, 'RIR desconhecido'):
            review_plan(payload, backend)
        self.assertEqual(len(calls), 2)
        self.assertEqual(payload, original)
        self.assertEqual(load_state(self.db), before)
        self.assertEqual(list_proposals(self.db), [])

    def test_repeated_same_day_weight_does_not_count_as_two_dates(self):
        original = self.payload()
        for second_date, unknown in [('2026-10-01', True), ('2026-10-02', False)]:
            with self.subTest(second_date=second_date):
                payload = copy.deepcopy(original)
                payload['weight_measurements'] = [{'date': '2026-10-01', 'value': 90},
                                                   {'date': second_date, 'value': 91}]
                self.assertEqual('body_trend_unknown' in uncertainty_catalogue(payload), unknown)
                codes = ['body_trend_unknown'] if unknown else []
                result = self.run_review(payload, self.maintain(uncertainties=codes))
                self.assertEqual(result['assessment']['body_goal'], 'insufficient_data' if unknown else 'maintain')
                self.assertIsNone(result['proposal'])

    def test_confirmed_availability_conflict_requires_a_concrete_correction(self):
        payload = self.payload()
        payload['profile']['profile']['available_days'] = 1
        extra = copy.deepcopy(payload['routines'][0])
        extra['id'] = 'extra'
        payload['routines'].append(extra)
        self.assertNotIn('availability_unknown', uncertainty_catalogue(payload))
        for decision, reason in [('maintain', 'no_broad_change'), ('insufficient_data', 'context_missing')]:
            with self.subTest(decision=decision), self.assertRaisesRegex(ValueError, 'conflito objetivo'):
                self.run_review(payload, self.maintain(decision=decision, hypothesis=reason))
        response = self.maintain(decision='propose', hypothesis='supported_change',
            uncertainties=['recovery_unmeasured'],
            evidence_ids=['profile.availability', 'plan.volume', 'history.weeks'],
            changes=[{'action': 'remove_routine', 'routine_id': 'extra', 'exercise_id': '', 'values': {}}])
        response['assessment']['split'] = 'propose'
        result = self.run_review(payload, response)
        self.assertEqual(result['decision'], 'propose')
        self.assertEqual([r['id'] for r in result['proposal']['after']['routines']], ['r1'])

    def test_availability_feedback_explains_structural_repair_with_confirmed_facts(self):
        payload = self.payload()
        payload['profile']['profile']['available_days'] = 1
        extra = copy.deepcopy(payload['routines'][0]); extra['id'] = 'extra'
        payload['routines'].append(extra)
        before = load_state(self.db)
        calls = []
        def backend(messages, *args):
            calls.append(copy.deepcopy(messages))
            if len(calls) == 1:
                response = self.maintain(decision='propose', hypothesis='supported_change',
                    evidence_ids=['history.progression'], uncertainties=['recovery_unmeasured'],
                    changes=[{'action': 'edit_exercise', 'routine_id': 'r1', 'exercise_id': 'custom-test',
                              'values': {'restSeconds': 120}}])
            else:
                response = self.maintain(decision='propose', hypothesis='supported_change',
                    evidence_ids=['profile.availability', 'plan.volume', 'history.weeks'],
                    uncertainties=['recovery_unmeasured'],
                    changes=[{'action': 'remove_routine', 'routine_id': 'extra', 'exercise_id': '', 'values': {}}])
            response['assessment']['split'] = 'propose'
            return {'content': json.dumps(response)}
        result = review_plan(payload, backend)
        feedback = json.loads(calls[1][-1]['content'])
        constraints = feedback['confirmed_constraints']
        self.assertEqual(constraints['available_days'], 1)
        self.assertEqual(constraints['routine_ids'], ['r1', 'extra'])
        self.assertEqual(constraints['scheduled_days'], [])
        self.assertIn('profile.availability', feedback['evidence_ids'])
        self.assertIn('remove_routine', feedback['required_correction'])
        self.assertEqual(result['decision'], 'propose')
        self.assertEqual(len(result['proposal']['after']['routines']), 1)
        self.assertEqual(load_state(self.db), before)
        self.assertEqual(list_proposals(self.db), [])

    def test_citing_availability_alone_cannot_approve_an_unrelated_edit(self):
        payload = self.payload()
        payload['profile']['profile']['available_days'] = 1
        extra = copy.deepcopy(payload['routines'][0]); extra['id'] = 'extra'
        payload['routines'].append(extra)
        response = self.maintain(decision='propose', hypothesis='supported_change',
            evidence_ids=['profile.availability', 'plan.volume', 'history.weeks'],
            uncertainties=['recovery_unmeasured'],
            changes=[{'action': 'edit_exercise', 'routine_id': 'r1', 'exercise_id': 'custom-test',
                      'values': {'restSeconds': 120}}])
        response['assessment']['split'] = 'propose'
        with self.assertRaisesRegex(ValueError, 'Quantidade de fichas'):
            self.run_review(payload, response)

    def test_invented_unknown_rir_is_returned_for_correction_before_acceptance(self):
        payload = self.payload(rir=0)
        before = copy.deepcopy(payload)
        calls, stages = [], []
        def backend(messages, *args):
            calls.append(copy.deepcopy(messages))
            codes = ['rir_unknown'] if len(calls) == 1 else ['performed_rest_unknown']
            return {'content': json.dumps(self.maintain(uncertainties=codes))}
        result = review_plan(payload, backend, observer=lambda stage, attempt: stages.append((stage, attempt)))
        self.assertEqual(len(calls), 2)
        self.assertIn('não invente lacunas', calls[1][-1]['content'])
        self.assertIn(('review_rejected', 1), stages)
        self.assertIn(('review_verified', 2), stages)
        self.assertEqual(result['uncertainties'], ['O descanso efetivamente realizado não foi registrado.'])
        self.assertEqual(payload, before)
        self.assertEqual(list_proposals(self.db), [])

    def test_repeated_context_contradiction_stops_after_two_attempts(self):
        payload = self.payload(rir=0)
        before = load_state(self.db)
        stages, calls = [], []
        def backend(*args):
            calls.append(1)
            return {'content': json.dumps(self.maintain(uncertainties=['rir_unknown']))}
        with self.assertRaisesRegex(ValueError, 'não invente lacunas'):
            review_plan(payload, backend, observer=lambda stage, attempt: stages.append((stage, attempt)))
        self.assertEqual(len(calls), 2)
        self.assertEqual([attempt for stage, attempt in stages if stage == 'review_rejected'], [1, 2])
        self.assertFalse(any(stage == 'review_verified' for stage, _ in stages))
        self.assertEqual(load_state(self.db), before)
        self.assertEqual(list_proposals(self.db), [])

    def test_two_scheduled_days_cannot_fit_one_confirmed_available_day(self):
        payload = self.payload()
        payload['profile']['profile']['available_days'] = 1
        payload['schedule'] = [{'day': 0, 'routine_id': 'r1'}, {'day': 3, 'routine_id': 'r1'}]
        with self.assertRaises(ValueError):
            self.run_review(payload, self.maintain())

    def test_availability_uses_distinct_days_without_inventing_availability(self):
        original = self.payload()
        for available, schedule, conflicts in [
            (1, [], False),
            (None, [{'day': 0, 'routine_id': 'r1'}, {'day': 3, 'routine_id': 'r1'}], False),
            (2, [{'day': 0, 'routine_id': 'r1'}, {'day': 3, 'routine_id': 'r1'}], False),
            (1, [{'day': 0, 'routine_id': 'r1'}, {'day': 0, 'routine_id': 'r1'}], False),
        ]:
            with self.subTest(available=available, schedule=schedule):
                payload = copy.deepcopy(original)
                payload['profile']['profile']['available_days'] = available
                payload['schedule'] = schedule
                self.assertEqual(bool(context(payload)['constraint_violations']), conflicts)

    def test_unrelated_proposal_cannot_keep_an_over_capacity_schedule(self):
        payload = self.payload()
        payload['profile']['profile']['available_days'] = 1
        payload['schedule'] = [{'day': 0, 'routine_id': 'r1'}, {'day': 3, 'routine_id': 'r1'}]
        response = self.maintain(decision='propose', hypothesis='supported_change',
            uncertainties=['recovery_unmeasured'],
            evidence_ids=['profile.availability', 'plan.volume', 'history.weeks'],
            changes=[{'action': 'rename_routine', 'routine_id': 'r1', 'exercise_id': '',
                      'values': {'name': 'Nome diferente'}}])
        response['assessment']['split'] = 'propose'
        before, original = load_state(self.db), copy.deepcopy(payload)
        with self.assertRaisesRegex(ValueError, 'agenda resultante'):
            self.run_review(payload, response)
        self.assertEqual(payload, original)
        self.assertEqual(load_state(self.db), before)
        self.assertEqual(list_proposals(self.db), [])

    def test_corrected_schedule_is_staged_without_changing_executed_sets(self):
        payload = self.payload()
        payload['profile']['profile']['available_days'] = 1
        payload['schedule'] = [{'day': 0, 'routine_id': 'r1'}, {'day': 3, 'routine_id': 'r1'}]
        corrected = [{'day': 0, 'routine_id': 'r1'}]
        response = self.maintain(decision='propose', hypothesis='supported_change',
            uncertainties=['recovery_unmeasured'],
            evidence_ids=['profile.availability', 'history.weeks'], schedule=corrected)
        response['assessment']['weekly_rest'] = 'propose'
        result = self.run_review(payload, response)
        self.assertEqual(result['proposal']['after']['schedule'], corrected)
        self.assertEqual(result['proposal']['before']['schedule'], payload['schedule'])

    def test_new_schedule_still_rejects_repeated_routine(self):
        payload = self.payload()
        payload['profile']['profile']['available_days'] = 2
        response = self.maintain(decision='propose', hypothesis='supported_change',
            uncertainties=['recovery_unmeasured'],
            evidence_ids=['profile.availability', 'history.weeks'],
            schedule=[{'day': 0, 'routine_id': 'r1'}, {'day': 3, 'routine_id': 'r1'}])
        response['assessment']['weekly_rest'] = 'propose'
        with self.assertRaisesRegex(ValueError, 'Agenda inválida'):
            self.run_review(payload, response)


if __name__ == '__main__':
    unittest.main()
