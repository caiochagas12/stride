import unittest

from fitness_agent.review_cycle import completed_cycle


class TestReviewCycle(unittest.TestCase):
    def test_closes_after_the_final_planned_session(self):
        for order, repetitions, count in [('ABCDE', 1, 5), ('ABC', 2, 6), ('AB', 8, 16)]:
            with self.subTest(order=order, repetitions=repetitions):
                events = [{'routine_id': key, 'status': 'recorded'} for key in order * repetitions]
                self.assertIsNone(completed_cycle(order, repetitions, events[:-1]))
                self.assertEqual(len(completed_cycle(order, repetitions, events)), count)

    def test_monday_finish_and_explicit_loss(self):
        events = [
            {'routine_id': 'A', 'status': 'record_lost', 'date': '2026-11-03'},
            *({'routine_id': key, 'status': 'recorded', 'date': '2026-11-08'} for key in 'BCD'),
            {'routine_id': 'E', 'status': 'recorded', 'date': '2026-11-09'},
        ]
        self.assertIsNone(completed_cycle('ABCDE', 1, events[1:]))
        self.assertIsNone(completed_cycle('ABCDE', 1, [{**events[0], 'status': 'not_done'}, *events[1:]]))
        self.assertEqual(completed_cycle('ABCDE', 1, events), tuple(events))
