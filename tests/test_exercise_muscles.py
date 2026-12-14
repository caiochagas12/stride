import json
import unittest
from contextlib import closing

from fitness_agent.exercise_muscles import APPROVED_GROUPS, exercise_muscle
from fitness_agent.storage import connect
from fitness_agent.tracker_storage import load_state
from fitness_agent.tools import list_sessions, weekly_summary
from fitness_agent.agent import run_agent
import test_tracker


class TestApprovedMuscles(unittest.TestCase):
    def test_all_approved_names_and_unknown_fallback(self):
        for group, names in APPROVED_GROUPS.items():
            for name in names:
                with self.subTest(name=name):
                    self.assertEqual(exercise_muscle(name.lower(), 'Other'), group)
        self.assertEqual(exercise_muscle('Cadeira extensora'), 'Quads')
        self.assertEqual(exercise_muscle('Rosca Scott com halter'), 'Biceps')
        self.assertEqual(exercise_muscle('Unknown movement', 'Custom group'), 'Custom group')
        self.assertEqual(exercise_muscle('Unknown movement'), 'Other')


class TestMuscleProjection(unittest.TestCase):
    setUp = test_tracker.TestTracker.setUp
    save = test_tracker.TestTracker.save

    def test_agent_receives_approved_groups_and_python_totals(self):
        item = test_tracker.session()
        item['exercises'][0].update(name='Cadeira extensora', muscle='Other')
        self.save(item)
        before = self.db.read_bytes()
        listed = list_sessions(self.db, '2026-10-01', '2026-10-01')
        self.assertEqual(listed['sessions'][0]['exercises'][0]['muscle'], 'Quads')
        def backend(messages, tools, model):
            result = json.loads(messages[-1]['content'].split('verificado, sem mudar datas ou origem: ')[1])
            self.assertEqual(result['by_muscle'], {'Quads': {
                'sets': 2, 'reps': 18, 'recorded_rir': 1, 'missing_rir': 1}})
            self.assertEqual(result['by_exercise']['Cadeira extensora']['muscle'], 'Quads')
            return {'role': 'assistant', 'content': 'Quads: 2 séries.'}
        result = run_agent('Resuma de 2026-09-28 a 2026-10-04', self.db,
                           backend=backend, verbose=False)
        self.assertEqual(result['answer'], 'Quads: 2 séries.')
        self.assertEqual(weekly_summary(self.db, '2026-09-28', 'simulated')['by_muscle'], {})
        self.assertEqual(self.db.read_bytes(), before)

    def test_unknown_exercise_is_not_assigned_a_guessed_muscle(self):
        self.save()
        result = weekly_summary(self.db, '2026-09-28')
        self.assertEqual(list(result['by_muscle']), ['Other'])
        self.assertEqual(result['by_muscle']['Other']['sets'], 2)

    def test_approved_muscle_preserves_original_metadata_and_sets(self):
        item = test_tracker.session()
        item['exercises'][0].update(name='Cadeira extensora', muscle='Other')
        self.save(item)
        with closing(connect(self.db)) as db:
            original = db.execute('SELECT exercise_metadata FROM session_details').fetchone()[0]
        result = load_state(self.db)['sessions'][0]
        self.assertEqual(result['exercises'][0]['muscle'], 'Quads')
        self.assertEqual(result['exercises'][0]['sets'], item['exercises'][0]['sets'])
        self.assertEqual(result['notes'], item['notes'])
        with closing(connect(self.db)) as db:
            self.assertEqual(db.execute('SELECT exercise_metadata FROM session_details').fetchone()[0], original)
        self.assertEqual(json.loads(original)[0]['muscle'], 'Other')
