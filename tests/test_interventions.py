import copy
import json
import unittest
from contextlib import closing
from datetime import date

import test_followups
import test_tracker
from fitness_agent.agent import run_agent
from fitness_agent.analysis import list_analyses
from fitness_agent.coach_review import DOMAINS, review_plan
from fitness_agent.followups import intervention_summary, intervention_report, intervention_text
from fitness_agent.planning import candidates
from fitness_agent.storage import connect
from fitness_agent.tracker_storage import execute_command, load_state


class TestInterventionSummary(unittest.TestCase):
    def summarize(self, sessions=(), decisions=None, start='2026-10-01', end='2026-10-10'):
        return intervention_summary(list(sessions), decisions or [test_followups.approval()], start, end)

    def test_waits_for_record_without_claiming_nonadherence(self):
        report = self.summarize()
        item = report['interventions'][0]
        self.assertEqual(item['status'], 'awaiting_execution')
        self.assertEqual(item['execution_assessment'], 'not_recorded')
        self.assertIsNone(item['question'])
        self.assertIn('Ausência de registro não comprova', intervention_text(report))

    def test_one_date_and_multiple_dates_are_distinct_and_rir_stays_separate(self):
        first = test_followups.session()
        duplicate_day = {**copy.deepcopy(first), 'id': 'same-day'}
        item = self.summarize([first, duplicate_day])['interventions'][0]
        self.assertEqual(item['status'], 'one_recorded_date')
        self.assertEqual(item['reassessment']['status'], 'awaiting_another_date')
        second = {**copy.deepcopy(first), 'id': 'second', 'date': '2026-10-04'}
        report = self.summarize([second, first])
        item = report['interventions'][0]
        self.assertEqual(item['status'], 'multiple_recorded_dates')
        self.assertEqual(item['reassessment']['status'], 'ready_for_record_review')
        self.assertEqual(item['observations'][0]['actual_rir'], [0, None])
        self.assertEqual([s['effort_status'] for s in item['observations'][0]['sets']], ['not_met', 'unknown'])
        self.assertIn('RIR não informado', intervention_text(report))

    def test_different_load_does_not_evaluate_the_unperformed_target(self):
        first = test_followups.session()
        first['exercises'][0]['sets'][0]['load_kg'] = 6
        second = {**copy.deepcopy(first), 'id': 'second', 'date': '2026-10-04'}
        item = self.summarize([first, second])['interventions'][0]
        self.assertEqual(item['execution_assessment'], 'different_recorded_load')
        self.assertEqual(item['reassessment']['status'], 'awaiting_execution')
        self.assertEqual(item['reassessment']['target_load_dates'], [])

    def test_question_is_specific_and_unknown_convention_blocks_comparison(self):
        observed = test_followups.session()
        observed['exercises'][0]['load_convention'] = 'Não informada'
        item = self.summarize([observed])['interventions'][0]
        self.assertEqual(item['status'], 'inconclusive')
        self.assertEqual(item['reassessment']['status'], 'needs_context')
        self.assertIn('por lado', item['question'])
        self.assertEqual(item['achieved_sessions'], 0)

    def test_period_origin_future_and_superseded_approvals_are_isolated(self):
        first = test_followups.session()
        future = {**copy.deepcopy(first), 'id': 'future', 'date': '2026-10-12'}
        simulated = {**copy.deepcopy(first), 'id': 'fake', 'origin': 'simulated'}
        decisions = [test_followups.approval(), test_followups.approval(2, decided_at='2026-10-03T18:00:00+00:00')]
        item = self.summarize([first, future, simulated], decisions)['interventions'][0]
        self.assertEqual(item['proposal_id'], 2)
        self.assertEqual(item['observations'], [])
        item = self.summarize([first], start='2026-10-03')['interventions'][0]
        self.assertEqual(item['observations'], [])
        self.assertEqual(self.summarize([], [test_followups.approval(status='reverted')])['interventions'], [])

    def test_same_day_and_different_set_count_request_context_without_guessing(self):
        observed = test_followups.session()
        item = self.summarize([observed], [test_followups.approval(decided_at='2026-10-02T12:00:00-03:00')])['interventions'][0]
        self.assertIn('antes ou depois', item['question'])
        observed['exercises'][0]['sets'].pop()
        item = self.summarize([observed])['interventions'][0]
        self.assertIn('Todas as séries', item['question'])

    def test_long_history_keeps_totals_and_limits_observations_sent_to_model(self):
        sessions = [{**copy.deepcopy(test_followups.session()), 'id': f'day-{n}', 'date': f'2026-10-{n:02d}'}
                    for n in range(2, 10)]
        item = self.summarize(sessions)['interventions'][0]
        self.assertEqual(item['recorded_session_count'], 8)
        self.assertEqual(item['achieved_sessions'], 8)
        self.assertEqual(item['omitted_observations'], 4)
        self.assertEqual(len(item['observations']), 4)
        self.assertIsNone(item['question'])


class TestInterventionIntegration(unittest.TestCase):
    setUp = test_tracker.TestTracker.setUp

    def fixture(self):
        from fitness_agent.profile import save_profile
        save_profile(self.db, {'goal': 'Perder gordura preservando desempenho'}, confirmed=True)
        exercise = test_followups.exercise()
        exercise.update(muscle='Biceps', sets=2, minReps=8, maxReps=12, restSeconds=120)
        execute_command(self.db, {'action': 'addRoutine', 'routine': {'id': 'a', 'name': 'A', 'exercises': [exercise]}})
        observed = test_followups.session()
        observed['notes'] = ''
        execute_command(self.db, {'action': 'addSession', 'session': observed})
        with closing(connect(self.db)) as db, db:
            job = db.execute('SELECT id FROM workout_analyses LIMIT 1').fetchone()[0]
            decision = test_followups.approval()
            db.execute("INSERT INTO training_proposals(analysis_id,option_key,status,payload,decided_at) VALUES (?,?,'approved',?,?)",
                       (job, 'fixture-approved', json.dumps(decision['payload']), decision['decided_at']))
        return observed

    def test_readonly_query_returns_records_goal_and_no_model_prose(self):
        self.fixture()
        before = load_state(self.db)
        def forbidden(*args):
            raise AssertionError('A consulta determinística não precisa do modelo.')
        result = run_agent('Acompanhar metas de 2026-10-01 a 2026-10-10', self.db,
                           verified_only=True, reference_day=date(2026, 10, 10), verbose=False, backend=forbidden)
        self.assertEqual(result['tool_calls'][0]['tool'], 'intervention_followups')
        self.assertIn('7 kg', result['answer'])
        self.assertIn('RIR 0', result['answer'])
        self.assertEqual(result['context']['goal']['status'], 'confirmed')
        self.assertEqual(load_state(self.db), before)
        self.assertEqual(intervention_report(self.db, '2026-10-01', '2026-10-10', 'simulated')['interventions'], [])

    def test_enqueue_keeps_python_followup_classification_out_of_model_output(self):
        observed = self.fixture()
        second = {**copy.deepcopy(observed), 'id': 'second', 'date': '2026-10-04'}
        execute_command(self.db, {'action': 'addSession', 'session': second})
        payload = next(a['evidence'] for a in list_analyses(self.db) if a['session_key'] == 'second')
        self.assertEqual(payload['interventions']['interventions'][0]['status'], 'multiple_recorded_dates')
        self.assertEqual(payload['goal_tracking']['goal'], 'Perder gordura preservando desempenho')
        before = load_state(self.db)
        calls = []
        def backend(messages, *args):
            calls.append(copy.deepcopy(messages))
            response = {'decision': 'maintain', 'assessment': {d: 'maintain' for d in DOMAINS},
                        'hypothesis': 'no_broad_change', 'uncertainties': ['rir_unknown'],
                        'evidence_ids': ['history.interventions'],
                        'reference_ids': [], 'changes': [], 'schedule': None}
            return {'content': json.dumps(response)}
        result = review_plan(payload, backend)
        self.assertEqual(len(calls), 1)
        self.assertTrue(any(f['id'] == 'history.interventions' for f in result['recorded_facts']))
        self.assertIsNone(result['proposal'])
        self.assertEqual(load_state(self.db), before)

    def test_untested_approved_target_prevents_another_numeric_candidate(self):
        observed = self.fixture()
        second = {**copy.deepcopy(observed), 'id': 'second', 'date': '2026-10-04'}
        for s in second['exercises'][0]['sets']:
            s.update(load_kg=6, reps=10, rir=1)
        execute_command(self.db, {'action': 'addSession', 'session': second})
        payload = next(a['evidence'] for a in list_analyses(self.db) if a['session_key'] == 'second')
        self.assertEqual(candidates(payload), [])
        from fitness_agent.change_support import validate_numeric_changes
        after = {'routines': copy.deepcopy(payload['routines'])}
        after['routines'][0]['exercises'][0]['minReps'] += 1
        with self.assertRaisesRegex(ValueError, 'intervenção aprovada ainda aguarda'):
            validate_numeric_changes(after, payload)

    def test_python_classifies_a_recorded_target_without_model_output(self):
        self.fixture()
        from fitness_agent.followups import intervention_assessments
        report = intervention_report(self.db, '2026-10-01', '2026-10-10')
        payload = list_analyses(self.db)[0]['evidence']
        payload['interventions'] = report
        self.assertEqual(intervention_assessments(payload)[0]['execution_status'], 'target_recorded')

    def test_followup_query_keeps_the_goal_snapshot_of_the_query(self):
        self.fixture()
        from fitness_agent.profile import load_profile
        from unittest.mock import patch
        snapshot = load_profile(self.db)
        snapshot['profile']['goal'] = 'Objetivo congelado no início da consulta'
        with patch('fitness_agent.agent.load_profile', return_value=snapshot):
            result = run_agent('Acompanhar metas', self.db, reference_day=date(2026, 10, 10),
                               verbose=False, verified_only=True)
        self.assertEqual(result['context']['goal']['value'], snapshot['profile']['goal'])
        self.assertEqual(result['tool_calls'][0]['result']['goal_tracking']['goal'], snapshot['profile']['goal'])


class TestGoalEvidence(unittest.TestCase):
    def test_body_signals_keep_goal_separate_from_fat_or_intervention_claims(self):
        from fitness_agent.coaching_context import goal_evidence, goal_evidence_text
        profile = {'profile': {'goal': 'Objetivo confirmado de teste'}, 'version': 3}
        body = {'reference_date': '2026-10-10', 'delta_kg': -.4,
                'waist_delta_cm': None, 'recent': {'days': 5}, 'previous': {'days': 4}}
        evidence = goal_evidence(profile, body, [])
        self.assertEqual(evidence['goal'], profile['profile']['goal'])
        self.assertEqual(evidence['weight']['direction'], 'down')
        self.assertIn('-0.40 kg', goal_evidence_text(evidence))
        self.assertIn('não quantifica gordura', goal_evidence_text(evidence))
        body['delta_kg'] = None
        self.assertEqual(goal_evidence(profile, body, [])['weight']['direction'], 'unknown')

    def test_goal_relation_uses_only_supported_weight_and_comparable_performance(self):
        from fitness_agent.coaching_context import goal_evidence
        profile = {'profile': {'goal': 'Perder gordura preservando desempenho'}, 'version': 1}
        body = {'reference_date': '2026-10-10', 'delta_kg': -.4, 'waist_delta_cm': None,
                'recent': {'days': 5}, 'previous': {'days': 4}}
        progress = [{'exercise': 'Preacher Curl', 'groups': [{'comparisons': [{
            'previous_date': '2026-10-02', 'current_date': '2026-10-04', 'reps_delta_at_same_recorded_work': 1}]}]}]
        self.assertEqual(goal_evidence(profile, body, progress)['goal_relation'], 'signals_consistent')
        progress[0]['groups'][0]['comparisons'][0]['reps_delta_at_same_recorded_work'] = -1
        self.assertEqual(goal_evidence(profile, body, progress)['goal_relation'], 'mixed_signals')
        progress[0]['groups'][0]['comparisons'][0]['reps_delta_at_same_recorded_work'] = None
        self.assertEqual(goal_evidence(profile, body, progress)['goal_relation'], 'insufficient_evidence')
        profile['profile']['goal'] = 'Objetivo não classificado'
        self.assertEqual(goal_evidence(profile, body, progress)['goal_relation'], 'unclassified_goal')
        profile['profile']['goal'] = 'Não quero perder gordura'
        self.assertEqual(goal_evidence(profile, body, progress)['goal_relation'], 'unclassified_goal')
