import json
import unittest
from datetime import date, timedelta
from unittest.mock import patch

from scripts import stride_review_mcp


class TestStrideReviewHistoryTool(unittest.TestCase):
    def test_scientific_search_tool_returns_a_bounded_read_only_packet(self):
        result = json.loads(stride_review_mcp.search_training_evidence(
            'O descanso entre séries deve aumentar?', ['set_rest'], 2))

        self.assertEqual(result['returned_references'], 2)
        self.assertIn('rest2018', [match['reference_id'] for match in result['matches']])
        self.assertLessEqual(len(result['matches']), 2)
        self.assertLess(len(json.dumps(result, ensure_ascii=False)), 6000)

    def test_history_tool_size_stays_bounded_as_history_grows(self):
        first_day = date(2025, 1, 1)

        def read_history(count):
            sessions = [{
                'date': (first_day + timedelta(days=index * 7)).isoformat(),
                'routine': 'A — Push', 'origin': 'real',
                'exercises': [{
                    'name': 'Bench Press', 'equipment': 'machine',
                    'load_convention': 'Displayed machine load',
                    'sets': [{'load_kg': 40, 'reps': index + 5, 'rir': 1}],
                }],
            } for index in range(count)]
            sessions.append({
                'date': '2026-12-31', 'routine': 'A — Push', 'origin': 'simulated',
                'exercises': [{
                    'name': 'Bench Press', 'equipment': 'machine',
                    'load_convention': 'Displayed machine load',
                    'sets': [{'load_kg': 40, 'reps': 999, 'rir': 0}],
                }],
            })
            with patch.object(stride_review_mcp, 'read_stride', return_value={'sessions': sessions}):
                text = stride_review_mcp.read_stride_exercise_history('Bench Press')
            return text, json.loads(text)

        short_text, result = read_history(120)
        long_text, longer_result = read_history(1200)

        group, = result['groups']
        self.assertEqual(group['exposure_count'], 120)
        self.assertEqual(group['comparable_count'], 120)
        self.assertEqual(group['omitted_comparable_count'], 116)
        self.assertEqual(group['baseline']['date'], '2025-01-01')
        self.assertEqual([entry['date'] for entry in group['recent']], [
            (first_day + timedelta(days=index * 7)).isoformat()
            for index in (117, 118, 119)
        ])
        self.assertNotIn(999, [entry['sets'][0]['reps'] for entry in [group['baseline'], *group['recent']]])
        self.assertEqual(longer_result['groups'][0]['exposure_count'], 1200)
        self.assertLessEqual(abs(len(long_text) - len(short_text)), 20)

    def test_unknown_equipment_is_retained_without_false_comparison(self):
        sessions = [{
            'date': f'2026-11-{day:02}', 'routine': 'B — Pull', 'origin': 'real',
            'exercises': [{
                'name': 'Row', 'load_convention': 'Displayed machine load',
                'sets': [{'load_kg': 40, 'reps': day, 'rir': 1}],
            }],
        } for day in (10, 11, 12)]

        with patch.object(stride_review_mcp, 'read_stride', return_value={'sessions': sessions}):
            result = json.loads(stride_review_mcp.read_stride_exercise_history('Row'))

        group, = result['groups']
        self.assertEqual(group['equipment'], 'unknown')
        self.assertEqual(group['comparable_count'], 0)
        self.assertIsNone(group['baseline'])
        self.assertEqual(group['recent'], [])

    def test_history_compares_load_changes_when_setup_matches(self):
        first_day = date(2026, 1, 1)
        sessions = []
        for index, position in enumerate((3, 3, 2, 3, 3, 3)):
            exercises = [{'name': 'Other exercise'} for _ in range(position - 1)]
            exercises.append({
                'name': 'Leg Curl', 'equipment': 'machine',
                'load_convention': 'Displayed machine load',
                'sets': [
                    {'load_kg': 20 + index, 'reps': 10, 'rir': 1},
                    {'load_kg': 20 + index, 'reps': 10, 'rir': 1},
                ],
            })
            sessions.append({
                'date': (first_day + timedelta(days=index * 7)).isoformat(),
                'routine': 'E — Lower', 'origin': 'real', 'exercises': exercises,
            })

        with patch.object(stride_review_mcp, 'read_stride', return_value={'sessions': sessions}):
            result = json.loads(stride_review_mcp.read_stride_exercise_history('Leg Curl'))

        group, = result['groups']
        self.assertEqual(group['exposure_count'], 6)
        self.assertEqual(group['comparable_count'], 5)
        self.assertEqual(group['not_comparable_count'], 1)
        self.assertEqual(group['omitted_comparable_count'], 1)
        self.assertEqual(group['baseline']['date'], '2026-01-01')
        self.assertEqual([entry['date'] for entry in group['recent']], [
            '2026-01-22', '2026-01-29', '2026-02-05',
        ])

    def test_workout_tool_limits_each_detailed_query_to_35_days(self):
        start = date(2026, 11, 1)
        with patch.object(stride_review_mcp, 'read_stride') as read_stride:
            with self.assertRaisesRegex(ValueError, 'até 35 dias'):
                stride_review_mcp.read_stride_workouts(start, start + timedelta(days=35))
            read_stride.assert_not_called()

            read_stride.return_value = {'sessions': []}
            result = json.loads(stride_review_mcp.read_stride_workouts(start, start + timedelta(days=34)))

        self.assertEqual(result['session_count'], 0)
        self.assertEqual(result['start_date'], start.isoformat())
        self.assertEqual(result['end_date'], (start + timedelta(days=34)).isoformat())


if __name__ == '__main__':
    unittest.main()
