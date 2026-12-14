import copy
import json
import unittest
from datetime import date
from unittest.mock import patch
import test_tracker
import test_planning
from fitness_agent.analysis import list_analyses, process_next, schedule_review
from fitness_agent.coach_review import validate_review, DOMAINS
from fitness_agent.planning import list_proposals, decide
from fitness_agent.tracker_storage import execute_command, load_state
from fitness_agent.profile import save_profile


class TestCoachReview(unittest.TestCase):
    setUp = test_tracker.TestTracker.setUp
    fixture = test_planning.TestPlanning.fixture

    def setup_review(self):
        self.fixture(profile={'goal': 'Objetivo de teste', 'available_days': 4,
                              'excluded_exercises': ['Overhead triceps extension', 'Leg Press']})
        return list_analyses(self.db)[0]['evidence']

    def response(self, **updates):
        result = {'decision': 'propose', 'assessment': {k: 'maintain' for k in DOMAINS},
            'hypothesis': 'Experimentar RIR um pouco maior e avaliar as próximas execuções, sem presumir fadiga.',
            'uncertainties': ['Recuperação e execução atuais não foram medidas.'],
            'evidence_ids': ['session.effort', 'profile.goal'], 'reference_ids': ['acsm2026'],
            'changes': [{'action': 'edit_exercise', 'routine_id': 'r1', 'exercise_id': 'custom-test',
                         'values': {'targetRirMin': 2, 'targetRirMax': 3}}], 'schedule': None}
        result['assessment']['rir'] = 'propose'
        return {**result, **updates}

    def finish(self, response):
        process_next(self.db, backend=lambda *args: {'content': '{"suggestion_id":"maintain"}'},
                     reviewer=lambda *args: {'content': json.dumps(response)}, structured_review=False)

    def test_full_plan_requires_approval_and_supports_undo(self):
        payload = self.setup_review(); before = load_state(self.db)
        self.finish(self.response())
        self.assertEqual(list_analyses(self.db)[0]['review']['status'], 'completed')
        proposal = list_proposals(self.db)[0]
        self.assertEqual(proposal['payload']['kind'], 'plan')
        self.assertEqual(load_state(self.db), before)
        decide(self.db, proposal['id'], 'approve')
        after = load_state(self.db)
        self.assertEqual(after['sessions'], before['sessions'])
        self.assertEqual(after['routines'][0]['exercises'][0]['targetRirMin'], 2)
        decide(self.db, proposal['id'], 'undo')
        self.assertEqual(load_state(self.db), before)

    def test_new_split_and_weekly_rest_are_staged_not_applied(self):
        payload = self.setup_review()
        new_exercise = copy.deepcopy(payload['routines'][0]['exercises'][0])
        response = self.response(changes=[
            {'action': 'add_routine', 'routine_id': 'custom-new', 'exercise_id': '',
             'values': {'name': 'Nova divisão de teste', 'exercises': [new_exercise]}},
            {'action': 'remove_routine', 'routine_id': 'r1', 'exercise_id': '', 'values': {}}],
            schedule=[{'day': 3, 'routine_id': 'custom-new'}],
            evidence_ids=['profile.availability', 'plan.volume', 'history.weeks'])
        self.finish(response)
        self.assertEqual(load_state(self.db)['routines'][0]['id'], 'r1')
        proposal = list_proposals(self.db)[0]
        decide(self.db, proposal['id'], 'approve')
        self.assertEqual(load_state(self.db)['schedule'], [{'day': 3, 'routine_id': 'custom-new'}])
        self.assertEqual(load_state(self.db)['sessions'][0]['routineId'], 'r1')
        decide(self.db, proposal['id'], 'undo')
        self.assertEqual(load_state(self.db)['routines'][0]['id'], 'r1')
        self.assertEqual(load_state(self.db)['schedule'], [])

    def test_bad_actions_fake_evidence_and_exclusions_are_rejected(self):
        payload = self.setup_review()
        invalid = [self.response(evidence_ids=['invented']), self.response(reference_ids=['fake-paper']),
                   self.response(changes=[{'action': 'delete_history', 'routine_id': 'r1', 'exercise_id': '', 'values': {}}]),
                   self.response(changes=[{'action': 'replace_exercise', 'routine_id': 'r1', 'exercise_id': 'custom-test',
                                          'values': {'name': 'Overhead triceps extension', 'muscle': 'Triceps', 'load_convention': 'Por halter'}}]),
                   self.response(changes=[{'action': 'edit_exercise', 'routine_id': 'r1', 'exercise_id': 'custom-test', 'values': {'sets': 20}}]),
                   self.response(schedule=[{'day': 0, 'routine_id': 'r1'}, {'day': 0, 'routine_id': 'r1'}]),
                   self.response(decision='maintain')]
        before = load_state(self.db)
        for response in invalid:
            with self.subTest(response=response), self.assertRaises(ValueError): validate_review(response, payload)
        self.assertEqual(load_state(self.db), before)

    def test_rejects_a_valid_but_unrelated_reference(self):
        payload = self.setup_review()
        with self.assertRaisesRegex(ValueError, 'rir'):
            validate_review(self.response(reference_ids=['rest2018']), payload)

    def test_reference_scope_error_is_returned_for_one_correction(self):
        from fitness_agent.coach_review import review_plan
        payload = self.setup_review()
        calls = []
        def backend(messages, *args):
            calls.append(copy.deepcopy(messages))
            response = self.response(reference_ids=['rest2018'] if len(calls) == 1 else ['acsm2026'])
            return {'content': json.dumps(response)}
        result = review_plan(payload, backend, structured=False)
        self.assertEqual(len(calls), 2)
        self.assertIn('rir', calls[1][-1]['content'])
        self.assertEqual(result['proposal']['sources'], ['https://pubmed.ncbi.nlm.nih.gov/41843416/'])
        self.assertEqual(result['proposal']['reference_library']['references']['acsm2026']['reviewed_on'], '2026-11-04')

    def test_maintain_cannot_ignore_explicitly_excluded_exercise(self):
        self.fixture(name='Overhead triceps extension', profile={'goal':'Teste', 'available_days':4,
            'excluded_exercises':['Overhead triceps extension'], 'accepted_exercises':['Triceps pushdown']})
        payload=list_analyses(self.db)[0]['evidence']
        with self.assertRaisesRegex(ValueError, 'EXPLICITAMENTE EXCLUÍDO'):
            validate_review(self.response(decision='maintain', changes=[], assessment={k:'maintain' for k in DOMAINS}),payload)

    def test_free_load_targets_and_unknown_movements_are_rejected(self):
        payload = self.setup_review()
        for patch in ({'nextTargets': [{'load_kg': 100, 'reps': 8}] * 2}, {'origin': 'simulated'}):
            with self.assertRaises(ValueError):
                validate_review(self.response(changes=[{'action': 'edit_exercise', 'routine_id': 'r1', 'exercise_id': 'custom-test', 'values': patch}]), payload)
        with self.assertRaises(ValueError):
            validate_review(self.response(changes=[{'action': 'replace_exercise', 'routine_id': 'r1', 'exercise_id': 'custom-test',
                'values': {'name': 'Invented exercise', 'muscle': 'Biceps', 'load_convention': 'Por halter'}}]), payload)

    def test_missing_data_is_recorded_without_fake_proposal(self):
        self.setup_review()
        self.finish(self.response(decision='insufficient_data', assessment={k: 'insufficient_data' for k in DOMAINS}, changes=[]))
        review = list_analyses(self.db)[0]['review']
        self.assertEqual(review['decision'], 'insufficient_data')
        self.assertFalse(any(p['payload'].get('kind') == 'plan' for p in list_proposals(self.db)))

    def test_invalid_wide_review_keeps_saved_session_and_marks_failure(self):
        self.setup_review(); before = load_state(self.db)
        self.finish({'decision': 'invented'})
        self.assertEqual(list_analyses(self.db)[0]['status'], 'completed')
        self.assertEqual(list_analyses(self.db)[0]['review']['status'], 'failed')
        self.assertEqual(load_state(self.db), before)

    def test_manual_plan_change_blocks_approval_of_entire_plan(self):
        self.setup_review(); self.finish(self.response())
        proposal = list_proposals(self.db)[0]
        routine = load_state(self.db)['routines'][0]; routine['name'] = 'Alteração manual'
        execute_command(self.db, {'action': 'updateRoutine', 'routine': routine})
        decide(self.db, proposal['id'], 'approve')
        self.assertEqual(list_proposals(self.db)[0]['status'], 'stale')
        self.assertEqual(load_state(self.db)['routines'][0]['name'], 'Alteração manual')

    def test_weekly_review_queues_once_and_profile_change_restarts_context(self):
        self.setup_review()

        process_next(self.db, backend=lambda *args: {'content': '{"suggestion_id":"maintain"}'})
        self.assertTrue(schedule_review(self.db, today=date(2026, 10, 20)))
        self.assertFalse(schedule_review(self.db, today=date(2026, 10, 20)))
        self.finish(self.response(decision='maintain', changes=[], assessment={k: 'maintain' for k in DOMAINS}))
        self.assertFalse(schedule_review(self.db, today=date(2026, 10, 20)))
        self.assertTrue(schedule_review(self.db, today=date(2026, 10, 27)))
        self.assertFalse(schedule_review(self.db, today=date(2026, 10, 27)))
        save_profile(self.db, {'goal': 'Novo objetivo', 'available_days': 3}, confirmed=True)
        self.assertTrue(schedule_review(self.db, trigger='profile_update', today=date(2026, 10, 27)))

    def test_ollama_schema_requires_all_review_domains(self):
        from io import BytesIO
        from unittest.mock import patch
        from fitness_agent.agent import ollama_review
        fake = BytesIO(json.dumps({'message': {'content': '{}'}}).encode())
        with patch('fitness_agent.agent.urlopen', return_value=fake) as request:
            ollama_review([], [], 'qwen3:4b')
        sent = json.loads(request.call_args.args[0].data)
        self.assertTrue(all(branch['properties']['assessment']['required'] == list(DOMAINS) for branch in sent['format']['anyOf']))
        self.assertFalse(sent['think'])
        self.assertEqual({decision for branch in sent['format']['anyOf'] for decision in branch['properties']['decision']['enum']}, {'maintain', 'propose', 'insufficient_data'})

    def test_repeated_rejected_full_plan_is_not_requested_again(self):
        with patch('fitness_agent.analysis.date', wraps=date) as clock:
            clock.today.return_value = date(2026, 10, 20)
            self.setup_review()
        self.finish(self.response())
        proposal = list_proposals(self.db)[0]
        decide(self.db, proposal['id'], 'reject')
        self.assertTrue(schedule_review(self.db, today=date(2026, 10, 27)))
        self.finish(self.response())
        self.assertEqual(len([p for p in list_proposals(self.db) if p['payload'].get('kind') == 'plan']), 1)
        self.assertEqual(list_analyses(self.db)[0]['review']['decision'], 'maintain')

    def test_weight_versions_keep_dates_and_do_not_duplicate_measurements(self):
        self.setup_review()
        save_profile(self.db, {'goal': 'Teste', 'weight_kg': 92, 'weight_date': '2026-10-01'}, confirmed=True)
        save_profile(self.db, {'goal': 'Teste', 'weight_kg': 92, 'weight_date': '2026-10-01'}, confirmed=True)
        save_profile(self.db, {'goal': 'Teste', 'weight_kg': 91, 'weight_date': '2026-10-15'}, confirmed=True)
        self.assertTrue(schedule_review(self.db))
        self.assertEqual(list_analyses(self.db)[0]['evidence']['weight_measurements'], [
            {'date':'2026-10-01','kg':92}, {'date':'2026-10-15','kg':91}])

    def test_review_assessment_only_marks_domains_actually_changed(self):
        from fitness_agent.coach_review import review_plan
        payload=self.setup_review()
        response=self.response(assessment={k:'propose' for k in DOMAINS})
        result=review_plan(payload,lambda *args:{'content':json.dumps(response)}, structured=False)
        self.assertEqual(result['assessment']['rir'],'propose')
        self.assertEqual(result['assessment']['split'],'maintain')
        self.assertEqual(result['assessment']['body_goal'],'insufficient_data')

    def test_availability_conflict_cannot_be_ignored(self):
        payload=self.setup_review()
        payload['profile']['profile']['available_days']=1
        extra=copy.deepcopy(payload['routines'][0]);extra['id']='extra';payload['routines'].append(extra)
        with self.assertRaisesRegex(ValueError,'disponibilidade'):
            validate_review(self.response(decision='maintain',changes=[],assessment={k:'maintain' for k in DOMAINS}),payload)

    def test_new_exercise_or_routine_cannot_smuggle_load_targets(self):
        payload = self.setup_review()
        for field, value in [('nextTargets', [{'load_kg': 100, 'reps': 8}] * 2), ('loadStepKg', 2)]:
            for action in ('add_exercise', 'add_routine'):
                with self.subTest(field=field, action=action):
                    exercise = copy.deepcopy(payload['routines'][0]['exercises'][0])
                    exercise.update(exerciseId='custom-new', **{field: value})
                    change = ({'action': action, 'routine_id': 'r1', 'exercise_id': 'custom-new',
                               'values': {k: v for k, v in exercise.items() if k != 'exerciseId'}}
                              if action == 'add_exercise' else
                              {'action': action, 'routine_id': 'custom-new', 'exercise_id': '',
                               'values': {'name': 'Nova ficha', 'exercises': [exercise]}})
                    with self.assertRaisesRegex(ValueError, 'Carga e incremento'):
                        validate_review(self.response(changes=[change]), payload)

    def test_existing_confirmed_load_metadata_survives_unrelated_review(self):
        payload = self.setup_review()
        exercise = payload['routines'][0]['exercises'][0]
        exercise['loadStepKg'] = 0.5
        exercise['nextTargets'] = [{'load_kg': 6.5, 'reps': 10}] * 2
        proposal = validate_review(self.response(), payload)
        self.assertEqual(proposal['after']['routines'][0]['exercises'][0]['nextTargets'], exercise['nextTargets'])

    def test_missing_goal_and_unknown_effort_are_not_confirmed_maintenance(self):
        from fitness_agent.coach_review import review_plan
        payload = self.setup_review()
        response = self.response(decision='maintain', changes=[], assessment={k: 'maintain' for k in DOMAINS})
        backend = lambda *args: {'content': json.dumps(response)}
        payload['rir_counts'] = {'unknown': payload['working_sets']}
        result = review_plan(payload, backend, structured=False)
        self.assertEqual(result['assessment']['rir'], 'insufficient_data')
        self.assertIn('desconhecido', ' '.join(result['uncertainties']))
        payload['profile']['profile']['goal'] = None
        result = review_plan(payload, backend, structured=False)
        self.assertEqual(result['decision'], 'insufficient_data')
        self.assertTrue(all(v == 'insufficient_data' for v in result['assessment'].values()))
        self.assertIsNone(result['proposal'])

    def test_goal_alone_does_not_support_rir_change(self):
        payload = self.setup_review()
        with self.assertRaisesRegex(ValueError, 'Evidência incompatível.*rir'):
            validate_review(self.response(evidence_ids=['profile.goal']), payload)

    def test_volume_and_rest_require_matching_evidence(self):
        payload = self.setup_review()
        for values, domain in [({'sets': 3}, 'volume'), ({'restSeconds': 90}, 'set_rest')]:
            with self.subTest(domain=domain), self.assertRaisesRegex(ValueError, domain):
                validate_review(self.response(changes=[{'action': 'edit_exercise', 'routine_id': 'r1',
                    'exercise_id': 'custom-test', 'values': values}]), payload)

    def test_unknown_rir_cannot_support_rir_adjustment(self):
        payload = self.setup_review()
        payload['rir_counts'] = {'unknown': payload['working_sets']}
        with self.assertRaisesRegex(ValueError, 'RIR desconhecido'):
            validate_review(self.response(), payload)

    def test_evidence_error_is_returned_to_model_before_accepting_correction(self):
        from fitness_agent.coach_review import review_plan
        payload = self.setup_review()
        before = load_state(self.db)
        calls = []
        def backend(messages, *args):
            calls.append(copy.deepcopy(messages))
            response = (self.response(evidence_ids=['profile.goal']) if len(calls) == 1
                        else self.response())
            return {'content': json.dumps(response)}
        result = review_plan(payload, backend, structured=False)
        self.assertEqual(len(calls), 2)
        self.assertIn('session.effort', calls[1][-1]['content'])
        self.assertEqual(result['proposal']['evidence']['validated_support'],
                         [{'domain': 'rir', 'evidence_ids': ['session.effort']}])
        self.assertEqual(load_state(self.db), before)

    def test_repeated_unsupported_change_is_failed_without_plan_or_data_changes(self):
        self.setup_review()
        before = load_state(self.db)
        self.finish(self.response(evidence_ids=['profile.goal']))
        self.assertEqual(list_analyses(self.db)[0]['review']['status'], 'failed')
        self.assertFalse(any(p['payload'].get('kind') == 'plan' for p in list_proposals(self.db)))
        self.assertEqual(load_state(self.db), before)
