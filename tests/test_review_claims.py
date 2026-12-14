import copy
import json
import unittest
import test_tracker
import test_planning
import test_coach_review
from evaluate_long_history import prepare_history
from fitness_agent.coach_review import DOMAINS, review_plan, validate_review
from fitness_agent.review_claims import validate_claims


class TestReviewClaims(unittest.TestCase):
    setUp = test_tracker.TestTracker.setUp
    fixture = test_planning.TestPlanning.fixture
    response = test_coach_review.TestCoachReview.response

    def maintain(self, **updates):
        return self.response(decision='maintain', changes=[], assessment={k: 'maintain' for k in DOMAINS}, **updates)

    def test_known_rir_contradictions_are_blocked_in_hypothesis_and_gaps(self):
        payload = prepare_history(self, 'repeated_decline')
        for text in ('RIR ausente (0.0).', 'RIR não foi registrado.', 'RIR ausente em registros anteriores.'):
            for field in ('hypothesis', 'uncertainties'):
                response = self.maintain(**{field: text if field == 'hypothesis' else [text]})
                with self.subTest(text=text, field=field), self.assertRaisesRegex(ValueError, 'RIR está registrado'):
                    validate_review(response, payload)

    def test_range_denial_of_failure_and_invented_cause_are_blocked(self):
        payload = prepare_history(self, 'repeated_decline')
        for text in ('Carga e repetições estão dentro da faixa prevista.',
                     'Sem sinais de platô ou falha muscular.',
                     'Execução com RIR dentro do alvo.',
                     'A redução é uma tendência natural de progressão.'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                validate_review(self.maintain(hypothesis=text), payload)

    def test_calendar_weeks_are_not_complete_weeks_of_observation(self):
        payload = prepare_history(self, 'stable')
        with self.assertRaisesRegex(ValueError, 'semanas completas'):
            validate_claims(self.maintain(uncertainties=['Histórico de 4 semanas completas.']), payload)
        validate_claims(self.maintain(uncertainties=['Histórico de 3 semanas completas.']), payload)

    def test_observed_duration_and_total_are_checked_but_future_duration_is_allowed(self):
        payload = prepare_history(self, 'stable')
        for text in ('Histórico durante 6 semanas.', 'Foram 999 séries.'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                validate_claims(self.maintain(hypothesis=text), payload)
        for text in ('Histórico durante 3 semanas.', 'Reavaliar em 6 semanas.',
                     'As repetições não estão dentro da faixa.', 'Técnica desconhecida.',
                     'RIR ausente permanece desconhecido, não zero.'):
            with self.subTest(text=text):
                validate_claims(self.maintain(hypothesis=text), payload)

    def test_true_history_rir_gap_is_not_confused_with_known_current_rir(self):
        payload = prepare_history(self, 'stable')
        payload['recent_history'][0]['exercises'][0]['sets'][0]['rir'] = None
        validate_claims(self.maintain(uncertainties=['RIR ausente em registros anteriores.']), payload)
        with self.assertRaisesRegex(ValueError, 'RIR está registrado'):
            validate_claims(self.maintain(hypothesis='RIR ausente nesta sessão.'), payload)

    def test_unknown_rir_cannot_be_reported_as_known_or_unchanged(self):
        payload = prepare_history(self, 'stable')
        payload['session']['exercises'][0]['sets'][0]['rir'] = None
        for text in ('RIR 1 em todas as séries.', 'Execução sem variação de RIR.', 'RIR mantido na execução.'):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, 'RIR'):
                validate_claims(self.maintain(hypothesis=text), payload)
        validate_claims(self.maintain(hypothesis='Meta: RIR 1 em todas as séries.'), payload)

    def test_model_is_given_specific_claim_error_and_corrects_without_silent_rewrite(self):
        payload = prepare_history(self, 'repeated_decline')
        calls = []
        def backend(messages, *args):
            calls.append(copy.deepcopy(messages))
            response = (self.maintain(uncertainties=['RIR ausente (0.0).']) if len(calls) == 1 else
                        self.maintain(hypothesis='Repetições abaixo do mínimo, com RIR 0 registrado. Causa desconhecida.'))
            return {'content': json.dumps(response)}
        result = review_plan(payload, backend, structured=False)
        self.assertEqual(len(calls), 2)
        self.assertIn('RIR está registrado', calls[1][-1]['content'])
        self.assertIn('Causa desconhecida', result['hypothesis'])

    def test_repeated_fact_error_is_raised_instead_of_becoming_maintenance(self):
        payload = prepare_history(self, 'repeated_decline')
        calls = []
        def backend(*args):
            calls.append(1)
            return {'content': json.dumps(self.maintain(uncertainties=['RIR ausente (0.0).']))}
        with self.assertRaisesRegex(ValueError, 'RIR está registrado'):
            review_plan(payload, backend, structured=False)
        self.assertEqual(len(calls), 2)

    def test_offline_audit_preserves_source_and_does_not_turn_previous_failures_into_successes(self):
        from audit_claims import audit
        source = {'results': [
            {'scenario': 'repeated_decline', 'passed': True,
             'result': self.maintain(uncertainties=['RIR ausente (0.0).'])},
            {'scenario': 'stable', 'passed': False,
             'result': self.maintain(hypothesis='Dados insuficientes para alterar a estrutura.')}]}
        before = copy.deepcopy(source)
        result = audit(source, 'long')
        self.assertEqual(source, before)
        self.assertTrue(result['results'][0]['original_passed'])
        self.assertIn('RIR está registrado', result['results'][0]['claims_error'])
        self.assertTrue(all(not r['passed'] for r in result['results']))
