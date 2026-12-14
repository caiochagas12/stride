import json
import unittest
from pathlib import Path
from unittest.mock import patch

from evaluate_rag import evaluate
from fitness_agent.scientific_library import REFERENCES


class TestRagEvaluation(unittest.TestCase):
    def test_fixture_has_unique_cases_and_existing_reference_ids(self):
        cases = json.loads(Path(__file__).with_name('fixtures').joinpath('rag_cases.json').read_text(encoding='utf-8'))
        self.assertEqual(len(cases), len({case['id'] for case in cases}))
        for case in cases:
            self.assertTrue(case['query'].strip())
            self.assertEqual(case['expect_empty'], not bool(case['expected_any']))
            self.assertTrue(set(case['expected_any']) <= REFERENCES.keys())

    @patch('evaluate_rag.search_references')
    def test_wrong_source_and_unsupported_answer_fail(self, search):
        search.return_value = {'matches': [{'reference_id': 'loads2021'}]}
        cases = [
            {'id': 'wrong', 'query': 'descanso', 'domains': [], 'expected_any': ['rest2018'], 'expect_empty': False},
            {'id': 'unsupported', 'query': 'diagnóstico', 'domains': [], 'expected_any': [], 'expect_empty': True},
        ]
        self.assertEqual(evaluate(cases)['passed'], 0)

    @patch('evaluate_rag.search_references')
    def test_empty_result_passes_only_when_expected(self, search):
        search.return_value = {'matches': []}
        case = {'id': 'empty', 'query': 'astronomia', 'domains': [], 'expected_any': [], 'expect_empty': True}
        self.assertEqual(evaluate([case])['passed'], 1)
        case.update(expected_any=['rest2018'], expect_empty=False)
        self.assertEqual(evaluate([case])['passed'], 0)

    @patch('evaluate_rag.search_references')
    def test_relevant_result_above_budget_fails(self, search):
        search.return_value = {'matches': [{'reference_id': 'rest2018'}] * 4}
        case = {'id': 'budget', 'query': 'descanso', 'domains': [], 'expected_any': ['rest2018'], 'expect_empty': False}
        self.assertEqual(evaluate([case])['passed'], 0)
