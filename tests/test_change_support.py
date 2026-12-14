import copy
import json
import unittest

import test_tracker
import test_planning
import test_coach_review
from fitness_agent.analysis import list_analyses, process_next
from fitness_agent.change_support import numeric_support
from fitness_agent.coach_review import review_plan, validate_review
from fitness_agent.planning import list_proposals
from fitness_agent.tracker_storage import execute_command, load_state


class TestChangeSupport(unittest.TestCase):
    setUp = test_tracker.TestTracker.setUp
    fixture = test_planning.TestPlanning.fixture
    response = test_coach_review.TestCoachReview.response

    def prepare(self, reps=(12, 12), rir=1, previous=True):
        routine, session = self.fixture(rir=rir)
        for work_set, count in zip(session['exercises'][0]['sets'], reps):
            work_set['reps'] = count
        execute_command(self.db, {'action': 'updateSession', 'session': session})
        if previous:
            second = copy.deepcopy(session)
            second.update(id='second', date='2026-10-02')
            execute_command(self.db, {'action': 'addSession', 'session': second})
        return list_analyses(self.db)[0]['evidence']

    def patch(self, values):
        domains = {
            'sets': 'acsm2026',
            'restSeconds': 'rest2018',
            'minReps': 'acsm2026',
            'maxReps': 'acsm2026',
            'targetRirMin': 'acsm2026',
            'targetRirMax': 'acsm2026',
        }
        return self.response(evidence_ids=['plan.volume', 'session.effort', 'history.progression'],
                             reference_ids=sorted({domains[field] for field in values if field in domains}),
                             changes=[{'action': 'edit_exercise', 'routine_id': 'r1',
                                       'exercise_id': 'custom-test', 'values': values}])

    def test_positive_volume_change_keeps_exact_target_sets_dates_and_condition(self):
        payload = self.prepare()
        proposal = validate_review(self.patch({'sets': 3}), payload)
        evidence = proposal['evidence']['validated_numeric_changes'][0]
        self.assertEqual(evidence['fields']['sets'], {'before': 2, 'after': 3,
                         'condition': 'two_comparable_exposures_at_top'})
        self.assertEqual(evidence['observations']['current']['sets'], payload['session']['exercises'][0]['sets'])
        self.assertEqual(evidence['observations']['previous']['date'], '2026-10-01')
        self.assertEqual(evidence['routine_id'], 'r1')
        self.assertEqual(evidence['exercise_id'], 'custom-test')

    def test_isolated_dip_does_not_support_more_volume_despite_valid_citations(self):
        payload = self.prepare()
        for s in payload['session']['exercises'][0]['sets']:
            s['reps'] = 11
        with self.assertRaisesRegex(ValueError, 'sets.*sem fundamento'):
            validate_review(self.patch({'sets': 3}), payload)

    def test_two_failures_support_reduction_but_not_increase(self):
        payload = self.prepare(reps=(6, 5), rir=0)
        proposal = validate_review(self.patch({'sets': 1}), payload)
        self.assertEqual(proposal['evidence']['validated_numeric_changes'][0]['fields']['sets']['condition'],
                         'two_comparable_exposures_below_range')
        with self.assertRaisesRegex(ValueError, 'sem fundamento'):
            validate_review(self.patch({'sets': 3}), payload)

    def test_rest_requires_exact_recalculated_option_not_any_number(self):
        payload = self.prepare(reps=(6, 5), rir=0)
        proposal = validate_review(self.patch({'restSeconds': 150}), payload)
        self.assertEqual(proposal['after']['routines'][0]['exercises'][0]['restSeconds'], 150)
        for seconds in (90, 180):
            with self.subTest(seconds=seconds), self.assertRaisesRegex(ValueError, 'restSeconds.*sem fundamento'):
                validate_review(self.patch({'restSeconds': seconds}), payload)

    def test_rest_change_needs_a_rest_reference(self):
        payload = self.prepare(reps=(6, 5), rir=0)
        response = self.patch({'restSeconds': 150})
        response['reference_ids'] = ['progression2002']
        with self.assertRaisesRegex(ValueError, 'set_rest'):
            validate_review(response, payload)

    def test_unknown_target_rir_is_not_replaced_by_known_rir_from_another_exercise(self):
        payload = self.prepare(previous=False)
        for s in payload['session']['exercises'][0]['sets']:
            s['rir'] = None
        other = copy.deepcopy(payload['session']['exercises'][0])
        other.update(exerciseId='custom-other', name='Machine Row')
        for s in other['sets']:
            s['rir'] = 0
        payload['session']['exercises'].append(other)
        payload['rir_counts'] = {'0': 2, 'unknown': 2}
        payload['working_sets'] = 4
        with self.assertRaisesRegex(ValueError, 'targetRir.*sem fundamento'):
            validate_review(self.response(), payload)

    def test_direction_of_rir_adjustment_requires_matching_observations(self):
        payload = self.prepare(previous=False)
        with self.assertRaisesRegex(ValueError, 'sem fundamento'):
            validate_review(self.patch({'targetRirMin': 0}), payload)
        for s in payload['session']['exercises'][0]['sets']:
            s['rir'] = 3
        self.assertIsNotNone(validate_review(self.patch({'targetRirMin': 0}), payload))
        with self.assertRaisesRegex(ValueError, 'sem fundamento'):
            validate_review(self.response(), payload)

    def test_unknown_or_different_convention_missing_target_and_duplicates_block(self):
        original = self.prepare(previous=False)
        for variant in ('unknown', 'different', 'missing', 'duplicate', 'wrong_routine'):
            payload = copy.deepcopy(original)
            if variant in ('unknown', 'different'):
                payload['session']['exercises'][0]['load_convention'] = ('unknown' if variant == 'unknown'
                                                                         else 'Anilhas por lado')
            elif variant == 'missing':
                payload['session']['exercises'][0]['name'] = 'Machine Row'
            elif variant == 'duplicate':
                payload['session']['exercises'].append(copy.deepcopy(payload['session']['exercises'][0]))
            else:
                payload['session']['routineId'] = 'another'
            with self.subTest(variant=variant), self.assertRaisesRegex(ValueError, 'Sem observações compatíveis'):
                validate_review(self.response(), payload)

    def test_simulated_future_and_same_day_history_cannot_support_volume_change(self):
        original = self.prepare()
        for variant in ('origin', 'future', 'same_day'):
            payload = copy.deepcopy(original)
            if variant == 'origin':
                payload['recent_history'][0]['origin'] = 'simulated'
            else:
                payload['recent_history'][0]['date'] = ('2026-10-03' if variant == 'future' else '2026-10-02')
            with self.subTest(variant=variant), self.assertRaisesRegex(ValueError, 'sem fundamento'):
                validate_review(self.patch({'sets': 3}), payload)

    def test_latest_incomparable_exposure_is_not_skipped_to_use_older_good_one(self):
        payload = self.prepare()
        older = copy.deepcopy(payload['recent_history'][0])
        older.update(id='older', date='2026-09-30')
        payload['recent_history'].append(older)
        payload['recent_history'][0]['exercises'][0]['sets'][0]['load_kg'] = 7
        with self.assertRaisesRegex(ValueError, 'sem fundamento'):
            validate_review(self.patch({'sets': 3}), payload)

    def test_matching_exposure_from_another_routine_supports_numeric_change(self):
        payload = self.prepare()
        payload['recent_history'][0]['routineId'] = 'previous-routine'
        proposal = validate_review(self.patch({'sets': 3}), payload)
        evidence = proposal['evidence']['validated_numeric_changes'][0]
        self.assertEqual(evidence['observations']['previous']['routine'], 'Ficha de teste')

    def test_remove_and_recreate_existing_movement_cannot_bypass_numeric_check(self):
        payload = self.prepare(previous=False)
        values = copy.deepcopy(payload['routines'][0]['exercises'][0])
        values.pop('exerciseId')
        values['sets'] = 3
        response = self.patch({})
        response['reference_ids'] = ['acsm2026', 'equipment2023']
        response['changes'] = [
            {'action': 'remove_exercise', 'routine_id': 'r1', 'exercise_id': 'custom-test', 'values': {}},
            {'action': 'add_exercise', 'routine_id': 'r1', 'exercise_id': 'custom-new', 'values': values}]
        with self.assertRaisesRegex(ValueError, 'sets.*sem fundamento'):
            validate_review(response, payload)

    def test_model_receives_targeted_error_and_can_remove_unsupported_change(self):
        payload = self.prepare(previous=False)
        calls = []
        def backend(messages, *args):
            calls.append(copy.deepcopy(messages))
            response = self.patch({'sets': 3}) if len(calls) == 1 else self.response()
            return {'content': json.dumps(response)}
        result = review_plan(payload, backend, structured=False)
        self.assertEqual(len(calls), 2)
        self.assertIn('custom-test', calls[1][-1]['content'])
        self.assertIn('sets', calls[1][-1]['content'])
        self.assertEqual(set(result['proposal']['evidence']['validated_numeric_changes'][0]['fields']),
                         {'targetRirMin', 'targetRirMax'})

    def test_repeated_numeric_failure_is_not_saved_as_proposal(self):
        self.prepare(previous=False)
        before = load_state(self.db)
        process_next(self.db, backend=lambda *args: {'content': '{"suggestion_id":"maintain"}'},
                     reviewer=lambda *args: {'content': json.dumps(self.patch({'sets': 3}))}, structured_review=False)
        self.assertEqual(list_analyses(self.db)[0]['review']['status'], 'failed')
        self.assertEqual(load_state(self.db), before)
        self.assertFalse(any(p['payload'].get('kind') == 'plan' for p in list_proposals(self.db)))

    def test_catalogue_is_derived_from_records_not_model_or_cached_options(self):
        payload = self.prepare(previous=False)
        payload['proposals'] = [{'invented': 'not used'}]
        catalogue = numeric_support(payload)
        self.assertNotIn('two_comparable_exposures_at_top', catalogue[0]['conditions'])
        self.assertEqual(catalogue[0]['observations']['current']['date'], '2026-10-01')

    def test_explicit_unknown_equipment_cannot_bypass_numeric_validation(self):
        from fitness_agent.change_support import validate_numeric_changes
        payload = self.prepare()
        for routine in payload['routines']:
            for exercise in routine['exercises']:
                exercise['equipment'] = 'unknown'
        after = {'routines': copy.deepcopy(payload['routines'])}
        after['routines'][0]['exercises'][0]['sets'] += 1
        with self.assertRaisesRegex(ValueError, 'Sem observações compatíveis'):
            validate_numeric_changes(after, payload)
