import unittest

from datetime import date

from fitness_agent.jhony_review import cycle_history, review_period


class TestJhonyCycle(unittest.TestCase):
    def test_history_keeps_load_changes_when_setup_matches(self):
        def session(day, reps, origin='real', load=40):
            return {
                'date': day, 'routine': 'A — Push', 'origin': origin,
                'exercises': [{
                    'name': 'Bench Press', 'equipment': 'machine',
                    'load_convention': 'Displayed machine load',
                    'sets': [{'load_kg': load, 'reps': reps, 'rir': 1}],
                }],
            }

        current = session('2026-11-09', 11)
        history = [
            session('2026-10-01', 5),
            session('2026-10-20', 10),
            session('2026-10-25', 15, origin='simulated'),
            session('2026-11-01', 8, load=45),
            session('2026-11-10', 12),
        ]
        comparisons = cycle_history({'sessions': history + [current]}, [current], date(2026, 11, 9))
        result, = comparisons['Bench Press']
        self.assertEqual(result['comparable_history_count'], 3)
        self.assertEqual(result['oldest']['reps_delta_at_same_recorded_work'], 6)
        self.assertEqual(result['recent_comparisons'][0]['reps_delta_at_same_recorded_work'], 1)
        self.assertEqual(result['recent_comparisons'][-1]['limitations'], ['different_loads'])
        self.assertIsNone(result['recent_comparisons'][-1]['reps_delta_at_same_recorded_work'])

    def test_cycle_packet_caps_comparable_history_at_oldest_and_three_recent(self):
        def session(day, reps):
            return {
                'date': day, 'routine': 'A — Push', 'origin': 'real',
                'exercises': [{
                    'name': 'Bench Press', 'equipment': 'machine',
                    'load_convention': 'Displayed machine load',
                    'sets': [{'load_kg': 40, 'reps': reps, 'rir': 1}],
                }],
            }

        history = [session(f'2026-10-{day:02}', reps) for day, reps in zip(range(1, 6), range(5, 10))]
        current = session('2026-11-09', 11)
        result, = cycle_history({'sessions': history + [current]}, [current], date(2026, 11, 9))['Bench Press']

        self.assertEqual(result['comparable_history_count'], 5)
        self.assertEqual(result['oldest']['reps_delta_at_same_recorded_work'], 6)
        self.assertEqual(
            [item['previous_date'] for item in result['recent_comparisons']],
            ['2026-10-03', '2026-10-04', '2026-10-05'],
        )

    def test_monday_e_closes_the_previous_cycle(self):
        routines = [{'id': letter, 'name': f'{letter} — Routine'} for letter in 'ABCDE']
        sessions = [
            {'id': str(index), 'routineId': letter, 'date': day, 'origin': 'real'}
            for index, (letter, day) in enumerate(zip('ABCDEAB', (
                '2026-11-03', '2026-11-04', '2026-11-05', '2026-11-08',
                '2026-11-09', '2026-11-10', '2026-11-11',
            )))
        ]
        start, end, selected = review_period({'routines': routines, 'sessions': sessions})
        self.assertEqual((str(start), str(end)), ('2026-11-03', '2026-11-09'))
        self.assertEqual(selected, sessions[:5])
        start, end, selected = review_period({'routines': routines, 'sessions': sessions[1:]})
        self.assertEqual((str(start), str(end)), ('2026-11-04', '2026-11-09'))
        self.assertEqual(selected, sessions[1:5])
        with self.assertRaisesRegex(ValueError, 'Registre o treino E'):
            review_period({'routines': routines, 'sessions': sessions[:4] + sessions[5:]})
