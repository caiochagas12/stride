import copy
import unittest

from fitness_agent.followups import evaluate_followups


def exercise(name='Preacher Curl', targets=True):
    result = {'exerciseId': 'custom-curl', 'name': name, 'load_convention': 'Por halter',
              'targetRirMin': 1, 'targetRirMax': 2}
    if targets:
        result['nextTargets'] = [{'load_kg': 7, 'reps': 10}, {'load_kg': 7, 'reps': 8}]
    return result


def approval(key=1, target=None, **changes):
    return {'id': key, 'status': 'approved', 'decided_at': '2026-10-01T18:00:00+00:00',
            'payload': {'routine_id': 'a', 'after': target or exercise()}, **changes}


def session():
    return {'id': 'later', 'routineId': 'a', 'date': '2026-10-02', 'routine': 'A', 'origin': 'real',
            'exercises': [{'exerciseId': 'custom-curl', 'name': 'Rosca Scott com halter',
                           'load_convention': 'Weight per dumbbell',
                           'sets': [{'load_kg': 7, 'reps': 11, 'rir': 0}, {'load_kg': 7, 'reps': 8, 'rir': None}]}]}


class TestFollowups(unittest.TestCase):
    def test_aliases_compare_load_reps_and_keep_effort_separate(self):
        observed = session()
        before = copy.deepcopy(observed)
        result = evaluate_followups(observed, [approval()])[0]
        self.assertEqual(result['scope'], 'load_and_reps')
        self.assertEqual(result['status'], 'achieved')
        self.assertEqual(result['targets_met_by_set'], [True, True])
        self.assertEqual(result['actual_rir'], [0, None])
        self.assertEqual([s['effort_status'] for s in result['sets']], ['not_met', 'unknown'])
        self.assertEqual(observed, before)

    def test_missed_target_and_higher_load_are_not_the_same_prescription(self):
        for load, reps in [(7, 9), (8, 10), (6, 12)]:
            observed = session()
            observed['exercises'][0]['sets'][0].update(load_kg=load, reps=reps)
            result = evaluate_followups(observed, [approval()])[0]
            self.assertEqual(result['status'], 'not_achieved')
            self.assertEqual(result['targets_met_by_set'], [False, True])
            self.assertIn('different_load' if load != 7 else 'repetitions_below_target', result['reason_codes'])

    def test_unknown_and_different_conventions_are_inconclusive(self):
        for convention, reason in [('Não informada', 'load_convention_unknown'), ('Anilhas por lado', 'different_load_convention')]:
            observed = session()
            observed['exercises'][0]['load_convention'] = convention
            result = evaluate_followups(observed, [approval()])[0]
            self.assertEqual(result['status'], 'inconclusive')
            self.assertIn(reason, result['reason_codes'])
            self.assertNotIn('targets_met_by_set', result)
            self.assertIsNone(result['sets'][0]['load_reps_met'])

    def test_set_count_missing_and_ambiguous_exercise_are_inconclusive(self):
        for mode in ('sets', 'missing', 'ambiguous'):
            observed = session()
            if mode == 'sets':
                observed['exercises'][0]['sets'].pop()
            elif mode == 'missing':
                observed['exercises'] = []
            else:
                observed['exercises'] *= 2
            self.assertEqual(evaluate_followups(observed, [approval()])[0]['status'], 'inconclusive')

    def test_approval_day_unknown_and_logging_timestamp_do_not_guess_training_time(self):
        observed = session()
        observed['createdAt'] = '2026-10-05T20:00:00+00:00'
        for when, reason in [('2026-10-02T08:00:00-03:00', 'same_day_approval_timing_unknown'),
                             (None, 'approval_time_unknown'), ('invalid', 'approval_time_unknown'),
                             ('2026-10-01T12:00:00', 'approval_time_unknown')]:
            result = evaluate_followups(observed, [approval(decided_at=when)])[0]
            self.assertEqual(result['status'], 'inconclusive')
            self.assertIn(reason, result['reason_codes'])
        self.assertEqual(evaluate_followups(observed, [approval(decided_at='2026-10-03T12:00:00-03:00')]), [])

    def test_approval_uses_brasilia_day(self):
        result = evaluate_followups(session(), [approval(decided_at='2026-10-02T01:00:00+00:00')])[0]
        self.assertEqual(result['status'], 'achieved')

    def test_routine_identity_is_required_and_different_routine_never_transfers_load(self):
        for routine in ('b', ''):
            observed = session()
            observed['routineId'] = routine
            self.assertEqual(evaluate_followups(observed, [approval()]), [])
        observed = session()
        observed['origin'] = 'simulated'
        self.assertEqual(evaluate_followups(observed, [approval()]), [])

    def test_new_specific_approval_overrides_older_full_plan(self):
        plan = approval(payload={'kind': 'plan', 'after': {'routines': [{'id': 'a', 'exercises': [exercise()]}]}})
        target = exercise()
        target['nextTargets'][0]['reps'] = 12
        specific = approval(2, target, decided_at='2026-10-01T20:00:00+00:00')
        result = evaluate_followups(session(), [plan, specific])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]['proposal_id'], 2)
        self.assertEqual(result[0]['status'], 'not_achieved')

    def test_latest_target_wins_but_rejected_target_does_not_override_approval(self):
        target = exercise()
        target['nextTargets'][0]['reps'] = 12
        newer = approval(2, target, decided_at='2026-10-01T20:00:00+00:00')
        result = evaluate_followups(session(), [approval(), newer])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]['proposal_id'], 2)
        self.assertEqual(result[0]['status'], 'not_achieved')
        newer['status'] = 'rejected'
        self.assertEqual(evaluate_followups(session(), [approval(), newer])[0]['proposal_id'], 1)

    def test_reversion_and_approval_without_targets_block_older_target(self):
        for newer in (approval(2, status='reverted'), approval(2, exercise(targets=False))):
            self.assertEqual(evaluate_followups(session(), [approval(), newer]), [])

    def test_full_plan_targets_and_order_are_checked(self):
        target = exercise()
        plan = approval(payload={'kind': 'plan', 'after': {'routines': [{'id': 'a', 'exercises': [target]}]}})
        result = evaluate_followups(session(), [plan])[0]
        self.assertEqual(result['status'], 'achieved')
        observed = session()
        observed['exercises'].insert(0, {'name': 'Lat Pulldown', 'load_convention': 'Indicada na máquina', 'sets': []})
        self.assertIn('different_exercise_order', evaluate_followups(observed, [plan])[0]['reason_codes'])

    def test_new_full_plan_removes_old_targets_and_reverted_plan_never_revives_them(self):
        for routines, status in [([], 'approved'), ([{'id': 'a', 'exercises': [exercise(targets=False)]}], 'approved'),
                                 ([{'id': 'a', 'exercises': [exercise()]}], 'reverted')]:
            plan = approval(2, status=status, payload={'kind': 'plan', 'after': {'routines': routines}})
            self.assertEqual(evaluate_followups(session(), [approval(), plan]), [])

    def test_updated_actual_values_are_recomputed_without_mutating_targets(self):
        decision = approval()
        original = copy.deepcopy(decision)
        observed = session()
        self.assertEqual(evaluate_followups(observed, [decision])[0]['status'], 'achieved')
        observed['exercises'][0]['sets'][0]['reps'] = 4
        self.assertEqual(evaluate_followups(observed, [decision])[0]['status'], 'not_achieved')
        self.assertEqual(decision, original)
