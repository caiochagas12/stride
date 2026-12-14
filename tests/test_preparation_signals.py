"""Preparation signals are explicit facts, never inferred from missing answers."""
import copy
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

import test_tracker
from fitness_agent.analysis import list_analyses
from fitness_agent.coach_review import context
from fitness_agent.recording_analysis import recording_context
from fitness_agent.storage import SCHEMA, connect, import_payload, initialize
from fitness_agent.tools import list_sessions, period_summary
from fitness_agent.tracker_contract import CommandInput, PlannedExercise
from fitness_agent.tracker_storage import canonical, execute_command, initialize_tracker, load_state


class TestPreparationSignals(unittest.TestCase):
    setUp = test_tracker.TestTracker.setUp

    def test_true_false_and_unknown_roundtrip_and_edit_without_affecting_work(self):
        item = test_tracker.session()
        item['exercises'][0].update(warmup_done=True, preparation_done=False)
        execute_command(self.db, {'action': 'addSession', 'session': item})
        execute_command(self.db, {'action': 'addSession', 'session': item})
        saved = load_state(self.db)['sessions'][0]
        self.assertIs(saved['exercises'][0]['warmup_done'], True)
        self.assertIs(saved['exercises'][0]['preparation_done'], False)
        self.assertEqual(saved['exercises'][0]['sets'], item['exercises'][0]['sets'])
        self.assertEqual(len(load_state(self.db)['sessions']), 1)
        summary = period_summary(self.db, item['date'], item['date'])
        self.assertEqual(summary['working_sets'], 2)
        self.assertEqual(sum(s['reps'] for s in saved['exercises'][0]['sets']), 18)
        queried = list_sessions(self.db, item['date'], item['date'])['sessions'][0]['exercises'][0]
        self.assertIs(queried['warmup_done'], True)
        self.assertIs(queried['preparation_done'], False)
        changed = copy.deepcopy(item)
        del changed['exercises'][0]['warmup_done']
        changed['exercises'][0]['preparation_done'] = True
        execute_command(self.db, {'action': 'updateSession', 'session': changed})
        updated = load_state(self.db)['sessions'][0]['exercises'][0]
        self.assertNotIn('warmup_done', updated)
        self.assertIs(updated['preparation_done'], True)
        self.assertNotEqual(canonical(item), canonical(changed))
        omitted = copy.deepcopy(changed)
        del omitted['exercises'][0]['preparation_done']
        negative = copy.deepcopy(omitted)
        negative['exercises'][0]['preparation_done'] = False
        self.assertNotEqual(canonical(omitted), canonical(negative))

    def test_cli_import_preserves_false_and_origin_isolation(self):
        item = test_tracker.session()
        item['origin'] = 'simulated'
        item['exercises'][0].update(warmup_done=False, preparation_done=True)
        import_payload(self.db, {'sessions': [item]})
        self.assertEqual(list_sessions(self.db, item['date'], item['date'], 'real')['sessions'], [])
        saved = list_sessions(self.db, item['date'], item['date'], 'simulated')['sessions'][0]['exercises'][0]
        self.assertIs(saved['warmup_done'], False)
        self.assertIs(saved['preparation_done'], True)

    def test_legacy_migration_does_not_invent_answers(self):
        legacy = self.root / 'legacy-preparation.sqlite'
        with closing(sqlite3.connect(legacy)) as db, db:
            db.executescript(SCHEMA)
            db.execute("INSERT INTO sessions VALUES (1,'legacy','2026-10-01','Legacy','real','original')")
            db.execute("INSERT INTO exercises VALUES (1,1,1,'Preacher Curl','Por halter')")
            db.execute('INSERT INTO work_sets VALUES (1,1,1,6.5,10,NULL)')
        initialize_tracker(legacy)
        initialize_tracker(legacy)
        exercise = load_state(legacy)['sessions'][0]['exercises'][0]
        self.assertNotIn('warmup_done', exercise)
        self.assertNotIn('preparation_done', exercise)
        with closing(connect(legacy)) as db:
            row = db.execute('SELECT warmup_done,preparation_done FROM exercises').fetchone()
            self.assertEqual(tuple(row), (None, None))
            self.assertEqual(tuple(db.execute('SELECT load_kg,reps,rir FROM work_sets').fetchone()), (6.5,10,None))

    def test_strict_booleans_rejected_before_any_write(self):
        for field in ('warmup_done', 'preparation_done'):
            for value in (0, 1, 'yes', 'false', None, [], {}):
                with self.subTest(field=field, value=value):
                    item = test_tracker.session()
                    item['exercises'][0][field] = value
                    with self.assertRaises(ValueError):
                        execute_command(self.db, {'action': 'addSession', 'session': item})
                    with self.assertRaises(ValueError):
                        import_payload(self.db, {'sessions': [item]})
                    with self.assertRaises(ValidationError):
                        TypeAdapter(CommandInput).validate_python({'action':'addSession','session':item})
                    self.assertEqual(load_state(self.db)['sessions'], [])

    def test_transport_preserves_false_omits_unknown_and_does_not_define_planned_answers(self):
        item = test_tracker.session()
        item['exercises'][0]['warmup_done'] = False
        result = TypeAdapter(CommandInput).validate_python({'action':'addSession','session':item}).model_dump(exclude_unset=True)
        self.assertIs(result['session']['exercises'][0]['warmup_done'], False)
        self.assertNotIn('preparation_done', result['session']['exercises'][0])
        self.assertNotIn('warmup_done', PlannedExercise.model_fields)
        self.assertNotIn('preparation_done', PlannedExercise.model_fields)

    def test_agent_context_includes_explicit_negative_without_claiming_readiness(self):
        item = test_tracker.session()
        self.assertIsNone(recording_context(item))
        item['exercises'][0].update(warmup_done=False, preparation_done=False)
        execute_command(self.db, {'action':'addSession','session':item})
        payload = list_analyses(self.db)[0]['evidence']
        signals = payload['recording_context']['exercise_preparation'][0]
        self.assertIs(signals['warmup_done'], False)
        self.assertIs(signals['preparation_done'], False)
        self.assertIn('não comprovam prontidão', payload['recording_context']['limitation'])
        facts = context(payload)['facts']['session.recording_context']
        self.assertEqual(facts['exercise_preparation'], [signals])
        self.assertEqual((payload['working_sets'], payload['total_reps']), (2,18))
