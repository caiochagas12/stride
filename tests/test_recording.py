"""Recording extensions preserve legacy rows and round-trip only explicit facts."""
import copy
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from pydantic import TypeAdapter

from fitness_agent.storage import SCHEMA, connect, import_payload, initialize
from fitness_agent.tracker_contract import CommandInput
from fitness_agent.tracker_storage import execute_command, initialize_tracker, load_state


def session():
    return {'id': 'recording-fixture', 'routineId': '', 'routine': 'Recording fixture',
            'date': '2026-10-01', 'origin': 'real', 'notes': '', 'exercises': [
                {'exerciseId': 'curl', 'name': 'Preacher Curl', 'muscle': 'Biceps',
                 'load_convention': 'Weight per dumbbell', 'superset_group': 'A',
                 'sets': [{'load_kg': 3, 'reps': 10, 'rir': None, 'set_type': 'warmup'},
                          {'load_kg': 6, 'reps': 8, 'rir': 0},
                          {'load_kg': 4, 'reps': 6, 'rir': 0, 'set_type': 'drop'}]},
                {'exerciseId': 'pushdown', 'name': 'Rope Pushdown', 'muscle': 'Triceps',
                 'load_convention': 'Displayed machine load', 'superset_group': 'A',
                 'sets': [{'load_kg': 20, 'reps': 10, 'rir': 1}]}],
            'cardio': [{'modality': 'Walking', 'duration_seconds': 780,
                        'speed_kmh': 4.5, 'incline_percent': 13},
                       {'modality': 'Cycling', 'duration_seconds': 60, 'distance_km': 0}]}


class RecordingStorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / 'recording.sqlite'
        initialize_tracker(self.db)

    def save(self, item=None, action='addSession'):
        return execute_command(self.db, {'action': action, 'session': item or session()})

    def test_legacy_schema_migration_is_repeatable_and_preserves_existing_values(self):
        legacy = Path(self.temp.name) / 'legacy.sqlite'
        with closing(sqlite3.connect(legacy)) as db, db:
            db.executescript(SCHEMA)
            db.execute("INSERT INTO sessions VALUES (1,'legacy','2026-10-01','Legacy','real','original')")
            db.execute("INSERT INTO exercises VALUES (1,1,1,'Preacher Curl','Por halter')")
            db.execute('INSERT INTO work_sets VALUES (1,1,1,6.5,10,NULL)')
        initialize_tracker(legacy)
        initialize_tracker(legacy)
        with closing(connect(legacy)) as db:
            row = db.execute('SELECT * FROM work_sets').fetchone()
            self.assertEqual(tuple(row), (1, 1, 1, 6.5, 10, None, 'working'))
            self.assertIsNone(db.execute('SELECT superset_group FROM exercises').fetchone()[0])
            self.assertEqual(db.execute('SELECT COUNT(*) FROM session_cardio').fetchone()[0], 0)
        saved = load_state(legacy)['sessions'][0]
        self.assertNotIn('cardio', saved)
        self.assertNotIn('superset_group', saved['exercises'][0])
        self.assertEqual(saved['exercises'][0]['sets'], [{'load_kg': 6.5, 'reps': 10, 'rir': None}])

    def test_new_transport_and_sqlite_roundtrip_exact_recording_metadata(self):
        value = session()
        command = {'action': 'addSession', 'session': value}
        parsed = TypeAdapter(CommandInput).validate_python(command).model_dump(exclude_unset=True)
        self.assertEqual(parsed, command)
        result = self.save(parsed['session'])['sessions'][0]
        for field in ('cardio', 'exercises', 'date', 'routine', 'notes'):
            self.assertEqual(result[field], value[field])
        with closing(connect(self.db)) as db:
            self.assertEqual([row[0] for row in db.execute('SELECT set_type FROM work_sets ORDER BY id')],
                             ['warmup', 'working', 'drop', 'working'])
            self.assertEqual([row[0] for row in db.execute('SELECT superset_group FROM exercises')], ['A', 'A'])
            self.assertIsNone(db.execute('SELECT distance_km FROM session_cardio WHERE position=0').fetchone()[0])
            self.assertEqual(db.execute('SELECT distance_km FROM session_cardio WHERE position=1').fetchone()[0], 0)

    def test_update_replaces_extensions_and_archives_original(self):
        self.save()
        updated = session()
        updated.pop('cardio')
        for exercise in updated['exercises']:
            exercise.pop('superset_group')
            for item in exercise['sets']:
                item.pop('set_type', None)
        saved = self.save(updated, 'updateSession')['sessions'][0]
        self.assertNotIn('cardio', saved)
        self.assertNotIn('superset_group', saved['exercises'][0])
        with closing(connect(self.db)) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM session_cardio').fetchone()[0], 0)
            previous = json.loads(db.execute("SELECT payload FROM tracker_archive WHERE kind='session_revision'").fetchone()[0])
            self.assertEqual(previous['cardio'], session()['cardio'])
            self.assertEqual(previous['exercises'][0]['sets'][0]['set_type'], 'warmup')

    def test_invalid_recording_fields_do_not_partially_write(self):
        mutations = [
            lambda s: s['exercises'][0]['sets'][0].update(set_type='unknown'),
            lambda s: s['exercises'][0].update(superset_group='B'),
            lambda s: s['exercises'][0].update(superset_group='A' * 13),
            lambda s: s['cardio'][0].update(duration_seconds=True),
            lambda s: s['cardio'][0].update(duration_seconds=0),
            lambda s: s['cardio'][0].update(modality=''),
            lambda s: s['cardio'][0].update(speed_kmh=float('nan')),
            lambda s: s['cardio'][0].update(distance_km=-1),
            lambda s: s['cardio'][0].update(incline_percent=101),
            lambda s: s.update(cardio=session()['cardio'] * 11),
            lambda s: s.update(origin='simulated'),
        ]
        for mutate in mutations:
            with self.subTest(mutation=mutate):
                value = session()
                mutate(value)
                with self.assertRaises(ValueError):
                    self.save(value)
                self.assertEqual(load_state(self.db)['sessions'], [])
                with closing(connect(self.db)) as db:
                    self.assertEqual(db.execute('SELECT COUNT(*) FROM session_cardio').fetchone()[0], 0)

    def test_metadata_changes_are_part_of_request_identity(self):
        self.save()
        self.save()
        self.assertEqual(len(load_state(self.db)['sessions']), 1)
        altered = session()
        altered['cardio'][0]['duration_seconds'] += 1
        with self.assertRaisesRegex(ValueError, 'outro conteúdo'):
            self.save(altered)
        altered = session()
        altered['exercises'][0]['sets'][0]['set_type'] = 'working'
        with self.assertRaisesRegex(ValueError, 'outro conteúdo'):
            self.save(altered)

    def test_explicit_normal_type_is_equivalent_to_legacy_default(self):
        value = session()
        for exercise in value['exercises']:
            for entry in exercise['sets']:
                entry.pop('set_type', None)
        self.save(value)
        for exercise in value['exercises']:
            for entry in exercise['sets']:
                entry['set_type'] = 'working'
        self.save(value)
        self.assertEqual(len(load_state(self.db)['sessions']), 1)

    def test_cli_import_preserves_new_fields_and_origin_isolation(self):
        value = session()
        value['origin'] = 'simulated'
        self.assertEqual(import_payload(self.db, {'sessions': [value]})['imported_sessions'], 1)
        self.assertEqual(import_payload(self.db, {'sessions': [value]})['duplicates_skipped'], 1)
        self.assertEqual(load_state(self.db)['sessions'], [])
        with closing(connect(self.db)) as db:
            self.assertEqual(db.execute('SELECT set_type FROM work_sets ORDER BY id LIMIT 1').fetchone()[0], 'warmup')
            self.assertEqual(db.execute('SELECT COUNT(*) FROM session_cardio').fetchone()[0], 2)
            self.assertEqual(db.execute('SELECT origin FROM sessions').fetchone()[0], 'simulated')

    def test_routine_superset_group_roundtrip_and_single_member_rejected(self):
        exercises = [{key: value for key, value in exercise.items() if key != 'sets'} |
                     {'sets': 3, 'minReps': 8, 'maxReps': 12} for exercise in session()['exercises']]
        routine = {'id': 'superset-routine', 'name': 'Superset fixture', 'exercises': exercises}
        result = execute_command(self.db, {'action': 'addRoutine', 'routine': routine})
        self.assertTrue(all(exercise['superset_group'] == 'A' for exercise in result['routines'][0]['exercises']))
        broken = copy.deepcopy(routine)
        broken['exercises'][1].pop('superset_group')
        with self.assertRaisesRegex(ValueError, 'dois exercícios'):
            execute_command(self.db, {'action': 'updateRoutine', 'routine': broken})
        self.assertEqual(load_state(self.db)['routines'], result['routines'])
