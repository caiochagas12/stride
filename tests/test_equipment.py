import copy
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from fitness_agent.equipment import equipment_of, same_variant, equipment_facts, EQUIPMENT_GUIDE
from fitness_agent.storage import connect, initialize
from fitness_agent.tracker_storage import initialize_tracker, execute_command, load_state
from fitness_agent.load_reference import load_reference
from fitness_agent.progression import progress_from_sessions, compare, exposure
from fitness_agent.tools import list_sessions
from fitness_agent.tracker_contract import LoggedExercise
from pydantic import ValidationError


def exercise(equipment):
    return {'exerciseId': equipment, 'name': 'Row', 'muscle': 'Back',
            'equipment': equipment, 'load_convention': 'Weight per side',
            'sets': [{'load_kg': 30, 'reps': 10, 'rir': 0}]}

def session(equipment, day='2026-10-01'):
    return {'id': equipment, 'routineId': 'r1', 'date': day, 'routine': 'Synthetic',
            'origin': 'real', 'notes': '', 'exercises': [exercise(equipment)]}

class TestEquipment(unittest.TestCase):
    def test_variants_do_not_share_reference_or_progress_even_with_same_name_and_load(self):
        history = [session(e, f'2026-10-0{i}') for i, e in enumerate(['cable','dumbbell','machine'], 1)]
        for kind in ['cable','dumbbell','machine']:
            planned = {**exercise(kind), 'sets': 1}
            result = load_reference({'exercises': [planned]}, planned, list(reversed(history)))
            self.assertEqual(result['date'], next(s['date'] for s in history if s['exercises'][0]['equipment'] == kind))
            self.assertIsNone(load_reference({'exercises': [planned]}, planned, [s for s in history if s['exercises'][0]['equipment'] != kind]))
        groups = progress_from_sessions(history, 'Row')['groups']
        self.assertEqual({g['equipment'] for g in groups}, {'cable','dumbbell','machine'})
        self.assertTrue(all(len(g['exposures']) == 1 and not g['comparisons'] for g in groups))
        first, second = history[:2]
        result = compare(exposure(first, first['exercises'][0], 1), exposure(second, second['exercises'][0], 1))
        self.assertIn('different_equipment', result['limitations'])
        self.assertIsNone(result['reps_delta_at_same_recorded_work'])

    def test_inference_is_conservative_and_explicit_unknown_is_respected(self):
        self.assertEqual(equipment_of({'name':'Shoulder Press - Dumbbell'}), 'dumbbell')
        self.assertEqual(equipment_of({'name':'Row - Plate-loaded'}), 'machine')
        self.assertEqual(equipment_of({'name':'Seated Cable Row'}), 'cable')
        self.assertEqual(equipment_of({'name':'Row','load_convention':'Total weight'}), 'unknown')
        self.assertEqual(equipment_of({'name':'Machine Row','equipment':'unknown'}), 'unknown')
        self.assertFalse(same_variant({'name':'Row','equipment':'machine'}, {'name':'Row'}))
        unknown = exercise('unknown')
        self.assertFalse(same_variant(unknown, unknown))
        self.assertIsNone(load_reference({'exercises':[unknown]}, unknown, [session('unknown')]))

    def test_migration_preserves_old_records_and_repeats_without_changes(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / 'legacy.sqlite'
            with closing(sqlite3.connect(path)) as db, db:
                db.executescript("CREATE TABLE exercises(id INTEGER PRIMARY KEY, session_id INTEGER, position INTEGER, name TEXT, load_convention TEXT); INSERT INTO exercises VALUES(1,1,1,'Row','Total weight');")
            initialize(path)
            initialize(path)
            with closing(connect(path)) as db:
                row = dict(db.execute('SELECT * FROM exercises').fetchone())
                self.assertEqual((row['name'], row['load_convention'], row['equipment']), ('Row','Total weight',None))

    def test_save_reload_tools_and_idempotency_preserve_equipment(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / 'test.sqlite'
            initialize_tracker(path)
            for kind in ['cable','dumbbell','machine']:
                value = session(kind)
                value['routine'] += kind
                execute_command(path, {'action':'addSession','session':value})
                execute_command(path, {'action':'addSession','session':value})
            actual = load_state(path)['sessions']
            self.assertEqual(len(actual), 3)
            self.assertEqual({s['exercises'][0]['equipment'] for s in actual}, {'cable','dumbbell','machine'})
            tools = list_sessions(path, '2026-10-01','2026-10-01')['sessions']
            self.assertEqual({s['exercises'][0]['equipment'] for s in tools}, {'cable','dumbbell','machine'})
            with closing(connect(path)) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM exercises').fetchone()[0], 3)
            with self.assertRaises(ValueError):
                execute_command(path, {'action':'addSession', 'session':session('invalid')})
            with self.assertRaises(ValidationError):
                LoggedExercise.model_validate(exercise('invalid'))

    def test_model_context_has_facts_without_rewriting_snapshot(self):
        original = {'exercises':[{'name':'Machine Row','load_convention':'Plates per side'}]}
        before = copy.deepcopy(original)
        result = equipment_facts(original)
        self.assertEqual(original, before)
        self.assertEqual(result[0]['equipment'], 'machine')
        self.assertIn('Não transfira carga', EQUIPMENT_GUIDE)
