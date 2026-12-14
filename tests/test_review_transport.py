import json
import unittest
from io import BytesIO
from unittest.mock import patch

from fitness_agent.agent import ollama_review, review_change_schema


class TestReviewTransport(unittest.TestCase):
    def send(self, response, data=None):
        messages = [{'role': 'system', 'content': 'Review'},
                    {'role': 'user', 'content': json.dumps(data or {})}]
        fake = BytesIO(json.dumps(response).encode())
        with patch('fitness_agent.agent.urlopen', return_value=fake) as transport:
            result = ollama_review(messages, [], 'qwen3:4b')
        return result, json.loads(transport.call_args.args[0].data)

    def test_review_grammar_has_typed_values_for_every_supported_action(self):
        schema = review_change_schema({})
        variants = {v['properties']['action']['enum'][0]: v for v in schema['anyOf']}
        self.assertEqual(set(variants), {'edit_exercise', 'replace_exercise', 'remove_exercise',
            'add_exercise', 'rename_routine', 'remove_routine', 'add_routine'})
        for variant in variants.values():
            self.assertFalse(variant['additionalProperties'])
            self.assertFalse(variant['properties']['values']['additionalProperties'])
        edit = variants['edit_exercise']['properties']['values']
        self.assertEqual(edit['properties']['sets']['maximum'], 8)
        self.assertEqual(edit['properties']['maxReps']['maximum'], 30)
        self.assertEqual(edit['properties']['restSeconds']['maximum'], 600)
        self.assertNotIn('nextTargets', edit['properties'])
        replacement = variants['replace_exercise']['properties']['values']
        self.assertEqual(set(replacement['required']), {'name', 'muscle', 'load_convention'})
        addition = variants['add_routine']['properties']['values']['properties']['exercises']
        self.assertEqual(addition['maxItems'], 12)
        self.assertIn('exerciseId', addition['items']['required'])
        self.assertFalse(addition['items']['additionalProperties'])

    def test_no_change_grammar_cannot_generate_changes_or_a_schedule(self):
        expected = {'role': 'assistant', 'content': '{}'}
        result, request = self.send({'message': expected, 'done_reason': 'stop'})
        self.assertEqual(result, expected)
        proposed, unchanged = request['format']['anyOf']
        self.assertEqual(proposed['properties']['changes']['maxItems'], 40)
        self.assertEqual(unchanged['properties']['changes']['maxItems'], 0)
        self.assertEqual(unchanged['properties']['schedule'], {'type': 'null'})
        self.assertEqual(proposed['properties']['schedule']['anyOf'][1]['maxItems'], 7)
        self.assertEqual(request['options']['num_predict'], 5000)
        self.assertEqual(request['options']['num_ctx'], 16384)
        self.assertFalse(request['think'])
        self.assertFalse(request['stream'])

    def test_truncated_output_has_explicit_diagnostic_before_json_parsing(self):
        with self.assertRaisesRegex(ValueError, 'limite de saída de 5000 tokens'):
            self.send({'message': {'content': '{"decision":"propo'}, 'done_reason': 'length'})

    def test_existing_long_metadata_is_not_excluded_by_text_bound(self):
        name = 'x' * 400
        schema = review_change_schema({'plan': {'routines': [{'exercises': [{
            'exerciseId': 'custom-' + 'x' * 100, 'name': name}]}]}})
        addition = next(v for v in schema['anyOf'] if v['properties']['action']['enum'] == ['add_exercise'])
        self.assertEqual(addition['properties']['values']['properties']['name']['maxLength'], 400)
        self.assertEqual(addition['properties']['exercise_id']['maxLength'], 107)


if __name__ == '__main__':
    unittest.main()
