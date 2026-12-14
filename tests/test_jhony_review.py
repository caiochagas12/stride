import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from fitness_agent.analysis import list_analyses
from fitness_agent.jhony_review import build_packet, rest_for, current_rests
from fitness_agent.profile import save_profile
from fitness_agent.storage import connect
from fitness_agent.tracker_storage import archive
from fitness_agent.tracker_storage import execute_command, initialize_tracker, load_state


class TestJhonyReview(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / 'test.sqlite'
        initialize_tracker(self.db)

    def add_real_session(self):
        save_profile(self.db, {'goal': 'Objetivo de teste'}, confirmed=True)
        execute_command(self.db, {'action': 'addRoutine', 'routine': {
            'id': 'routine-1', 'name': 'Ficha de teste', 'exercises': [{
                'exerciseId': 'curl', 'name': 'Preacher Curl', 'muscle': 'Biceps',
                'load_convention': 'Dumbbell', 'sets': 2, 'minReps': 8, 'maxReps': 12,
                'targetRirMin': 1, 'targetRirMax': 2, 'restSeconds': 120,
            }],
        }})
        execute_command(self.db, {'action': 'addSession', 'session': {
            'id': 'session-1', 'routineId': 'routine-1', 'routine': 'Ficha de teste',
            'date': '2026-10-30', 'origin': 'real', 'notes': '', 'exercises': [{
                'exerciseId': 'curl', 'name': 'Preacher Curl', 'muscle': 'Biceps',
                'load_convention': 'Dumbbell', 'sets': [
                    {'load_kg': 10, 'reps': 10, 'rir': 0},
                    {'load_kg': 10, 'reps': 8, 'rir': None},
                ],
            }],
        }})

    def test_packet_contains_calculated_facts_without_writing(self):
        self.add_real_session()
        before_state = load_state(self.db)
        before_analyses = list_analyses(self.db)

        packet = build_packet(self.db)

        self.assertEqual(packet['week'], {
            'start': '2026-10-26', 'end': '2026-11-01', 'workouts': 1, 'training_days': 1,
        })
        self.assertIn('JHONY WEEKLY REVIEW DATA v1', packet['text'])
        self.assertIn('Preacher Curl', packet['text'])
        self.assertNotIn('review_protocol', packet['text'])
        payload_text = packet['text'].split('\n\n', 1)[1]
        self.assertNotIn('\n', payload_text)
        data = json.loads(payload_text)
        self.assertEqual(data['workouts'][0]['exercises'][0]['sets'][0]['rir'], 0)
        self.assertIsNone(data['workouts'][0]['exercises'][0]['sets'][1]['rir'])
        self.assertEqual(data['totals'], {
            'working_sets': 2, 'repetitions': 18, 'rir_zero_sets': 1, 'rir_missing_sets': 1,
        })
        exercise = data['workouts'][0]['exercises'][0]
        self.assertEqual(exercise['equipment'], 'dumbbell')
        self.assertEqual(exercise['rest_seconds'], 120)
        self.assertTrue(exercise['rest_completed'])
        self.assertEqual(data['training_days'], 1)
        self.assertEqual(load_state(self.db), before_state)
        self.assertEqual(list_analyses(self.db), before_analyses)

    def test_packet_requires_real_session(self):
        with self.assertRaisesRegex(ValueError, 'treino real'):
            build_packet(self.db)

    def test_packet_counts_sessions_and_training_days_separately(self):
        self.add_real_session()
        state = load_state(self.db)
        second = {**state['sessions'][0], 'id': 'session-2', 'routine': 'Segunda sessão'}
        execute_command(self.db, {'action': 'addSession', 'session': second})

        packet = build_packet(self.db)

        self.assertEqual(packet['week']['workouts'], 2)
        self.assertEqual(packet['week']['training_days'], 1)

    def test_rest_fallback_uses_only_a_unique_current_prescription(self):
        routines = [
            {'id': 'a', 'exercises': [{'exerciseId': 'press-a', 'name': 'Dumbbell Shoulder Press', 'restSeconds': 120}]},
            {'id': 'b', 'exercises': [{'exerciseId': 'row-b', 'name': 'Row - Plate-loaded', 'restSeconds': 180}]},
            {'id': 'c', 'exercises': [{'exerciseId': 'row-c', 'name': 'Row - Plate-loaded', 'restSeconds': 120}]},
        ]
        rests = current_rests(routines)
        with closing(connect(self.db)) as db:
            self.assertEqual(rest_for({'routineId': 'old', 'date': '2026-10-30'}, {'exerciseId': 'old-press', 'name': 'Shoulder Press - Dumbbell'}, rests, db), 120)
            self.assertIsNone(rest_for({'routineId': 'old', 'date': '2026-10-30'}, {'exerciseId': 'old-row', 'name': 'Row - Plate-loaded'}, rests, db))

    def test_archived_routine_rest_precedes_the_current_plan(self):
        self.add_real_session()
        with closing(connect(self.db)) as db, db:
            archive(db, 'routine_revision', 'routine-1', {
                'id': 'routine-1', 'name': 'Ficha anterior', 'exercises': [{
                    'exerciseId': 'curl', 'name': 'Preacher Curl', 'restSeconds': 150,
                }],
            })
        packet = build_packet(self.db)
        data = json.loads(packet['text'].split('\n\n', 1)[1])
        exercise = data['workouts'][0]['exercises'][0]
        self.assertEqual(exercise['rest_seconds'], 150)
        self.assertTrue(exercise['rest_completed'])
