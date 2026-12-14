import copy
import json
import unittest
from io import BytesIO
from unittest.mock import Mock, patch
import test_tracker
import test_planning
import test_coach_review
from fitness_agent.agent import ollama_review
from fitness_agent.analysis import list_analyses, process_next
from fitness_agent.coach_review import DOMAINS, context, review_plan
from fitness_agent.planning import decide, list_proposals
from fitness_agent.review_protocol import decode_response, protocol_context, uncertainty_catalogue
from fitness_agent.tracker_storage import load_state


class TestReviewProtocol(unittest.TestCase):
    setUp = test_tracker.TestTracker.setUp
    fixture = test_planning.TestPlanning.fixture
    response = test_coach_review.TestCoachReview.response
    setup_review = test_coach_review.TestCoachReview.setup_review

    def wire(self, **updates):
        return self.response(hypothesis='supported_change', uncertainties=['recovery_unmeasured'], **updates)

    def maintain(self):
        return {'decision': 'maintain', 'hypothesis': 'no_broad_change', 'uncertainties': [],
                'assessment': {key: 'maintain' for key in DOMAINS}, 'evidence_ids': [],
                'reference_ids': [], 'changes': [], 'schedule': None}

    def test_true_uncertainties_are_built_from_snapshot_including_zero_as_known(self):
        payload = self.setup_review()
        self.assertNotIn('rir_unknown', uncertainty_catalogue(payload))
        payload['session']['exercises'][0]['sets'][0]['rir'] = 0
        self.assertNotIn('rir_unknown', uncertainty_catalogue(payload))
        payload['session']['exercises'][0]['sets'][0]['rir'] = None
        self.assertIn('rir_unknown', uncertainty_catalogue(payload))

    def test_reason_code_must_match_decision_and_free_text_cannot_enter_result(self):
        payload = self.setup_review()
        for bad in ('no_broad_change', 'Foram 999 séries.', 'RIR ausente (0.0).'):
            response = self.wire(); response['hypothesis'] = bad
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                decode_response(response, payload)

    def test_fake_or_duplicate_uncertainty_is_blocked(self):
        payload = self.setup_review()
        for codes in (['rir_unknown'], ['invented'], ['recovery_unmeasured'] * 2, ['RIR ausente.']):
            response = self.wire(); response['uncertainties'] = codes
            with self.subTest(codes=codes), self.assertRaises(ValueError):
                decode_response(response, payload)

    def test_duplicate_uncertainty_gets_a_specific_correction(self):
        from fitness_agent.review_protocol import correction_feedback
        payload = self.setup_review()
        correction = json.loads(correction_feedback(
            ValueError('Use somente códigos únicos de review_protocol.uncertainty_codes; não invente lacunas.'), payload))
        self.assertIn('Remova qualquer repetição', correction['required_correction'])
        self.assertIn('recovery_unmeasured', correction['allowed_uncertainty_codes'])

    def test_checked_changes_are_described_from_numeric_evidence(self):
        payload = self.setup_review(); original = copy.deepcopy(payload)
        response = self.wire()
        result = review_plan(payload, lambda *args: {'content': json.dumps(response)}, structured=True)
        self.assertIn('Preacher Curl', result['hypothesis'])
        self.assertIn('RIR mínimo de 1 para 2', result['hypothesis'])
        self.assertIn('RIR máximo de 2 para 3', result['hypothesis'])
        self.assertEqual(result['hypothesis_source'], 'program_facts_model_decision')
        self.assertEqual(result['proposal']['evidence']['model_reason_code'], 'supported_change')
        self.assertEqual(payload, original)

    def test_structured_text_does_not_bypass_numeric_evidence_checks(self):
        payload = self.setup_review()
        response = self.wire(evidence_ids=['plan.volume', 'history.progression'])
        response['changes'][0]['values'] = {'sets': 3}
        with self.assertRaisesRegex(ValueError, 'sem fundamento'):
            review_plan(payload, lambda *args: {'content': json.dumps(response)}, structured=True)

    def test_error_is_returned_and_second_answer_must_pass_same_checks(self):
        payload = self.setup_review(); calls = []
        def backend(messages, *args):
            calls.append(copy.deepcopy(messages))
            response = self.wire() if len(calls) > 1 else self.response()
            return {'content': json.dumps(response)}
        result = review_plan(payload, backend, structured=True)
        self.assertEqual(len(calls), 2)
        self.assertIn('reason_codes', calls[1][-1]['content'])
        self.assertEqual(result['proposal']['reason_source'], 'program_facts_model_decision')

    def test_production_default_uses_protocol_and_preserves_history_on_approve_and_undo(self):
        self.setup_review(); before = load_state(self.db)
        process_next(self.db, backend=lambda *args: {'content': '{"suggestion_id":"maintain"}'},
                     reviewer=lambda *args: {'content': json.dumps(self.wire())})
        self.assertEqual(list_analyses(self.db)[0]['review']['status'], 'completed')
        proposal = list_proposals(self.db)[0]
        self.assertEqual(proposal['payload']['reason_source'], 'program_facts_model_decision')
        self.assertEqual(load_state(self.db), before)
        decide(self.db, proposal['id'], 'approve')
        self.assertEqual(load_state(self.db)['sessions'], before['sessions'])
        decide(self.db, proposal['id'], 'undo')
        self.assertEqual(load_state(self.db), before)

    def test_free_narrative_in_production_is_failed_not_silently_converted_to_success(self):
        self.setup_review(); before = load_state(self.db)
        process_next(self.db, backend=lambda *args: {'content': '{"suggestion_id":"maintain"}'},
                     reviewer=lambda *args: {'content': json.dumps(self.response())})
        self.assertEqual(list_analyses(self.db)[0]['review']['status'], 'failed')
        self.assertEqual(load_state(self.db), before)
        self.assertFalse(any(p['payload'].get('kind') == 'plan' for p in list_proposals(self.db)))

    def test_missing_goal_and_confirmed_conflicts_cannot_be_hidden_as_maintenance(self):
        payload = self.setup_review()
        payload['profile']['profile']['goal'] = None
        with self.assertRaisesRegex(ValueError, 'Objetivo'):
            decode_response(self.maintain(), payload)
        payload['profile']['profile']['goal'] = 'Teste'
        payload['profile']['profile']['excluded_exercises'] = ['Preacher Curl']
        response = self.maintain()
        response.update(decision='insufficient_data', hypothesis='context_missing')
        with self.assertRaisesRegex(ValueError, 'conflito objetivo'):
            decode_response(response, payload)

    def test_truncated_transport_response_gets_one_correction_with_feedback(self):
        payload = self.setup_review()
        valid = {'content': json.dumps(self.maintain())}
        backend = Mock(side_effect=[ValueError('Resposta cortada pelo limite de saída'), valid])
        result = review_plan(payload, backend, structured=True)
        self.assertEqual(result['decision'], 'maintain')
        self.assertEqual(backend.call_count, 2)
        self.assertIn('limite de saída', backend.call_args.args[0][-1]['content'])
        backend = Mock(side_effect=ValueError('Resposta cortada'))
        with self.assertRaisesRegex(ValueError, 'Resposta cortada'):
            review_plan(payload, backend, structured=True)
        self.assertEqual(backend.call_count, 2)

    def test_schema_restricts_narrative_but_keeps_all_actions(self):
        payload = self.setup_review()
        data = context(payload); data['review_protocol'] = protocol_context(payload)
        fake = BytesIO(json.dumps({'message': {'content': '{}'}}).encode())
        with patch('fitness_agent.agent.urlopen', return_value=fake) as request:
            ollama_review([{'role': 'system', 'content': ''},
                           {'role': 'user', 'content': json.dumps(data)}], [], 'qwen3:4b')
        schema = json.loads(request.call_args.args[0].data)['format']
        schema = schema['anyOf'][0]
        self.assertIn('supported_change', schema['properties']['hypothesis']['enum'])
        self.assertNotIn('rir_unknown', schema['properties']['uncertainties']['items']['enum'])
        self.assertTrue(schema['properties']['uncertainties']['uniqueItems'])
        self.assertEqual(len(schema['properties']['changes']['items']['anyOf']), 7)

    def test_structural_review_still_accepts_new_split_when_evidence_and_limits_pass(self):
        payload = self.setup_review()
        exercise = copy.deepcopy(payload['routines'][0]['exercises'][0])
        response = self.wire(evidence_ids=['profile.availability', 'plan.volume', 'history.weeks'],
            changes=[{'action': 'add_routine', 'routine_id': 'custom-new', 'exercise_id': '',
                      'values': {'name': 'Divisão de teste', 'exercises': [exercise]}},
                     {'action': 'remove_routine', 'routine_id': 'r1', 'exercise_id': '', 'values': {}}],
            schedule=[{'day': 3, 'routine_id': 'custom-new'}])
        result = review_plan(payload, lambda *args: {'content': json.dumps(response)}, structured=True)
        self.assertEqual(result['proposal']['after']['schedule'], [{'day': 3, 'routine_id': 'custom-new'}])

    def test_exclusion_evidence_is_bound_only_to_confirmed_target_without_weakening_checks(self):
        payload = self.setup_review()
        payload['profile']['profile']['excluded_exercises'] = ['Preacher Curl']
        response = self.wire(evidence_ids=['profile.goal'], changes=[{
            'action': 'replace_exercise', 'routine_id': 'r1', 'exercise_id': 'custom-test',
            'values': {'name': 'Hammer Curl', 'muscle': 'Biceps', 'load_convention': 'Por halter'}}])
        payload['schedule'] = [{'day': 0, 'routine_id': 'r1'}]
        response['schedule'] = copy.deepcopy(payload['schedule'])
        result = review_plan(payload, lambda *args: {'content': json.dumps(response)}, structured=True)
        self.assertEqual(result['proposal']['evidence']['program_bound_evidence_ids'], ['profile.exclusions'])
        self.assertEqual(result['proposal']['after']['schedule'], payload['schedule'])
        self.assertEqual(response['evidence_ids'], ['profile.goal'])
        invalid = copy.deepcopy(response); invalid['evidence_ids'].append('invented')
        with self.assertRaisesRegex(ValueError, 'evidência inexistente'):
            review_plan(payload, lambda *args: {'content': json.dumps(invalid)}, structured=True)
        payload['profile']['profile']['excluded_exercises'] = []
        self.assertNotIn('profile.exclusions', decode_response(response, payload)['evidence_ids'])
