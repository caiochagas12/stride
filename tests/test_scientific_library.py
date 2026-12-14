import copy
import unittest

from fitness_agent.scientific_library import (
    LIBRARY_VERSION, REFERENCES, reference_snapshot, search_references, validate_library,
)


class TestScientificLibrary(unittest.TestCase):
    def test_rest_paraphrases_require_a_set_context(self):
        for query in ('Quanto aguardar entre séries?', 'How long to wait between sets?'):
            with self.subTest(query=query):
                result = search_references(query)
                self.assertIn('set_rest', result['inferred_domains'])
                self.assertIn('rest2018', [row['reference_id'] for row in result['matches']])
        self.assertEqual(search_references('aguardar galaxias')['matches'], [])

    def test_uncovered_topics_do_not_return_generic_training_sources(self):
        for query, topic, domain in (
            ('Proteína para força', 'nutrition', 'load_reps'),
            ('Diagnosticar dor durante exercício', 'diagnosis', 'exercise_selection'),
            ('Testosterone dose for strength', 'anabolic_steroids', 'volume'),
        ):
            with self.subTest(query=query):
                result = search_references(query, [domain])
                self.assertEqual(result['matches'], [])
                self.assertIn(topic, result['uncovered_topics'])

    def test_pain_context_does_not_block_supported_modality_question(self):
        result = search_references('Trocar modalidade de exercício sem prometer resolver dor', ['exercise_selection'])
        self.assertTrue(result['matches'])
        self.assertEqual(result['uncovered_topics'], [])

    def test_every_source_declares_a_product_use_and_limits(self):
        validate_library()
        for reference in REFERENCES.values():
            self.assertTrue(reference['product_decisions'])
            self.assertTrue(reference['population'])
            self.assertTrue(reference['outcomes'])
            self.assertTrue(reference['limitations'])
            self.assertRegex(reference['reviewed_on'], r'^\d{4}-\d{2}-\d{2}$')

    def test_snapshot_is_independent_from_a_future_library_edit(self):
        snapshot = reference_snapshot(['acsm2026'])
        original = copy.deepcopy(REFERENCES['acsm2026'])
        try:
            REFERENCES['acsm2026']['limitations'] = 'Texto alterado depois de uma proposta antiga.'
            self.assertEqual(snapshot['version'], LIBRARY_VERSION)
            self.assertEqual(snapshot['references']['acsm2026'], original)
        finally:
            REFERENCES['acsm2026'] = original

    def test_search_returns_only_sources_for_the_requested_decision(self):
        result = search_references('O descanso entre séries deve aumentar?', ['set_rest'])

        self.assertEqual(result['returned_references'], 2)
        self.assertIn('rest2018', [match['reference_id'] for match in result['matches']])
        self.assertTrue(all(match['matched_domains'] == ['set_rest'] for match in result['matches']))

    def test_search_infers_rir_domain_from_failure_question(self):
        result = search_references('Vale levar todas as séries até a falha?')

        self.assertEqual(result['inferred_domains'], ['rir'])
        self.assertEqual(result['matches'][0]['reference_id'], 'failure2023')
        self.assertTrue(all(match['matched_domains'] == ['rir'] for match in result['matches']))

    def test_search_is_bounded_and_rejects_unknown_domains(self):
        result = search_references('carga e repetições', limit=1)
        self.assertEqual(result['returned_references'], 1)
        self.assertEqual(len(result['matches']), 1)

        with self.assertRaisesRegex(ValueError, 'domínio desconhecido'):
            search_references('teste', ['diagnosis'])
