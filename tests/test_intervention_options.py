import copy
import json
import tempfile
import unittest
from pathlib import Path
from ppl_ul_scenarios import prepare
from fitness_agent.intervention_options import observed_pattern, eligible_options
from fitness_agent.intervention_options import bind_selection, trial_followups, pending_trial
from fitness_agent.coach_review import review_plan, DOMAINS

class TestInterventionOptions(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / 'synthetic.sqlite'
        jobs = prepare(self.db, 'stagnant')
        self.payload = next(j['evidence'] for j in jobs if j['routine'] == 'A — Push')
        self.routine = next(r for r in self.payload['routines'] if r['id'] == 'ppl-a')
        self.exercise = self.routine['exercises'][0]
        self.exercise['restSeconds'] = 120

    def test_pattern_and_bound_choice_without_free_form_evidence(self):
        before = copy.deepcopy(self.payload)
        pattern = observed_pattern(self.payload, self.routine, self.exercise)
        self.assertEqual(pattern['status'], 'recorded_stagnation')
        options = eligible_options(self.payload)
        option = next(o for o in options if o['change']['exercise_id'] == self.exercise['exerciseId'])
        self.assertEqual(option['change']['values'], {'restSeconds': 150})
        response = {'decision': 'propose', 'assessment': {d: 'maintain' for d in DOMAINS},
            'hypothesis': 'supported_change', 'uncertainties': ['performed_rest_unknown'],
            'evidence_ids': [], 'reference_ids': [], 'changes': [], 'schedule': None,
            'selected_alternatives': [option['id']]}
        result = review_plan(self.payload, lambda *args: {'content': json.dumps(response)})
        self.assertIsNotNone(result['proposal'])
        self.assertEqual(result['proposal']['monitoring'][0]['minimum_comparable_dates'], 2)
        self.assertEqual(result['proposal']['evidence']['program_bound_evidence_ids'], option['evidence_ids'])
        self.assertEqual(self.payload, before)

    def test_absent_rir_and_different_convention_break_stagnation(self):
        for change in ('rir', 'load_convention', 'origin'):
            payload = copy.deepcopy(self.payload)
            if change == 'origin':
                payload['session']['origin'] = 'simulated'
            elif change == 'rir':
                payload['session']['exercises'][0]['sets'][0]['rir'] = None
            else:
                payload['session']['exercises'][0]['load_convention'] = 'Weight per dumbbell'
            self.assertNotEqual(observed_pattern(payload, self.routine, self.exercise)['status'], 'recorded_stagnation')

    def test_invalid_choice_rejected_and_refusal_allowed(self):
        response = {'decision': 'maintain', 'assessment': {d: 'maintain' for d in DOMAINS},
            'hypothesis': 'no_broad_change', 'uncertainties': [], 'evidence_ids': [],
            'reference_ids': [], 'changes': [], 'schedule': None, 'selected_alternatives': []}
        self.assertIsNone(review_plan(self.payload, lambda *args: {'content': json.dumps(response)})['proposal'])
        response.update(decision='propose', hypothesis='supported_change', selected_alternatives=['invented'])
        with self.assertRaisesRegex(ValueError, 'Unknown'):
            review_plan(self.payload, lambda *args: {'content': json.dumps(response)})

    def test_exact_catalogue_patch_is_bound_but_nearby_values_are_not(self):
        option = eligible_options(self.payload)[0]
        response = {'decision': 'propose', 'changes': [copy.deepcopy(option['change'])],
                    'schedule': None, 'evidence_ids': [], 'selected_alternatives': []}
        bound = bind_selection(response, self.payload)
        self.assertEqual(bound[0]['selection_source'], 'model_exact_catalogue_change')
        self.assertEqual(response['evidence_ids'], option['evidence_ids'])
        response['selected_alternatives'] = []
        response['changes'][0]['values']['restSeconds'] += 1
        self.assertEqual(bind_selection(response, self.payload), [])

    def test_zero_rir_is_known_and_changed_work_is_not_stagnation(self):
        payload = copy.deepcopy(self.payload)
        for session in [payload['session'], *payload['recent_history']]:
            for exercise in session['exercises']:
                for entry in exercise['sets']:
                    entry['rir'] = 0
        self.assertEqual(observed_pattern(payload, self.routine, self.exercise)['status'], 'recorded_stagnation')
        payload['session']['exercises'][0]['sets'][0]['load_kg'] += 1
        self.assertEqual(observed_pattern(payload, self.routine, self.exercise)['status'], 'insufficient_comparable_records')

    def test_trial_waits_for_two_post_approval_dates_and_reversion_clears_it(self):
        option = next(o for o in eligible_options(self.payload) if o['change']['exercise_id'] == self.exercise['exerciseId'])
        monitor = {**option['monitoring'], 'routine_id': self.routine['id'], 'exercise_id': self.exercise['exerciseId']}
        proposal = {'kind': 'plan', 'monitoring': [monitor], 'after': {'routines': [self.routine]}}
        decision = {'id': 1, 'status': 'approved', 'decided_at': '2026-09-22T12:00:00+00:00', 'payload': proposal}
        session = copy.deepcopy(self.payload['session'])
        session['date'] = '2026-09-23'
        first = trial_followups([session], [decision], '2026-09-30')
        self.assertTrue(pending_trial({'plan_trials': first}, self.routine['id'], self.exercise['exerciseId']))
        second = copy.deepcopy(session)
        second['date'] = '2026-09-24'
        ready = trial_followups([session, second], [decision], '2026-09-30')
        self.assertEqual(ready[0]['status'], 'ready_for_record_review')
        decision['status'] = 'reverted'
        self.assertEqual(trial_followups([session, second], [decision], '2026-09-30'), [])

    def test_monitoring_persists_and_only_explicit_approval_changes_plan(self):
        from fitness_agent.analysis import process_next
        from fitness_agent.planning import list_proposals, decide
        from fitness_agent.tracker_storage import load_state
        before = load_state(self.db)
        def reviewer(messages, *_):
            data = json.loads(messages[1]['content'])
            options = data['eligible_alternatives']
            response = {'decision': 'propose' if options else 'maintain',
                'assessment': {d: 'maintain' for d in DOMAINS},
                'hypothesis': 'supported_change' if options else 'no_broad_change',
                'uncertainties': ['performed_rest_unknown'], 'evidence_ids': [], 'reference_ids': [],
                'changes': [], 'schedule': None, 'selected_alternatives': [options[0]['id']] if options else []}
            return {'content': json.dumps(response)}
        while process_next(self.db, backend=lambda *_: {'content': '{"suggestion_id":"maintain"}'}, reviewer=reviewer):
            pass
        self.assertEqual(load_state(self.db), before)
        proposal = next(p for p in list_proposals(self.db) if p['payload'].get('kind') == 'plan')
        self.assertTrue(proposal['payload']['monitoring'])
        decide(self.db, proposal['id'], 'approve')
        after = load_state(self.db)
        self.assertEqual(after['sessions'], before['sessions'])
        self.assertNotEqual(after['routines'], before['routines'])
        decide(self.db, proposal['id'], 'undo')
        self.assertEqual(load_state(self.db), before)
