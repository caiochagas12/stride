"""Carga de referência não reescreve histórico nem inventa prescrição."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from fitness_agent.load_reference import load_reference
from fitness_agent.tracker_storage import initialize_tracker, execute_command, load_state
from fitness_agent.storage import connect


def planned():
    return {'exerciseId': 'hammer', 'name': 'Hammer curl', 'muscle': 'Biceps',
            'load_convention': 'Por halter', 'sets': 2, 'minReps': 8, 'maxReps': 12}


def session(day='2026-10-19', loads=(30, 35)):
    return {'id': day, 'routineId': 'a', 'routine': 'A', 'date': day, 'origin': 'real', 'notes': '',
            'exercises': [{**planned(), 'sets': [{'load_kg': load, 'reps': 6, 'rir': None} for load in loads]}]}


class TestLoadReference(unittest.TestCase):
    def test_machine_load_recovers_history_when_equipment_field_is_unknown(self):
        exercise = {**planned(), 'name': 'Leg Curl', 'equipment': 'unknown',
                    'load_convention': 'Displayed machine load'}
        latest = session(loads=(20, 20, 20))
        latest['exercises'][0].update(name='Leg Curl', equipment='unknown',
                                      load_convention='Indicada na máquina')
        cable = session('2026-10-20', loads=(99,))
        cable['exercises'][0].update(latest['exercises'][0], equipment='cable',
                                     sets=[{'load_kg': 99, 'reps': 10}])
        self.assertEqual(load_reference({'exercises': [exercise]}, exercise, [cable, latest]),
                         {'date': '2026-10-19', 'loads': [20, 20, 20]})

    def test_state_orders_history_once_and_preserves_creation_and_id_ties(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'fixture.sqlite'
            initialize_tracker(path)
            for rid in ('one', 'two'):
                execute_command(path, {'action': 'addRoutine', 'routine':
                    {'id': rid, 'name': rid, 'exercises': [planned()]}})
            for sid, created, load in [('z', '2026-10-19T12:00:00Z', 35),
                                       ('a', '2026-10-19T12:00:00Z', 20),
                                       ('latest-insert', '2026-10-19T11:00:00Z', 10)]:
                item = {**session(loads=(load,)), 'id': sid, 'routine': sid, 'createdAt': created}
                execute_command(path, {'action': 'addSession', 'session': item})
            with patch('fitness_agent.tracker_storage.sorted', wraps=sorted, create=True) as ordering:
                state = load_state(path)
            self.assertEqual(ordering.call_count, 1)
            for routine in state['routines']:
                self.assertEqual(routine['exercises'][0]['loadReference'],
                                 {'date': '2026-10-19', 'loads': [35]})

    def test_confirmed_crunch_alias_uses_history_without_combining_sets(self):
        exercise = {**planned(), 'name': 'Machine Crunch', 'load_convention': 'Displayed machine load'}
        item = session(loads=(25, 30))
        item['exercises'][0].update(name='Weighted Crunch', load_convention='Indicada na máquina')
        routine = {'id': 'new', 'exercises': [exercise]}
        self.assertEqual(load_reference(routine, exercise, [item]),
                         {'date': '2026-10-19', 'loads': [25, 30]})
        from fitness_agent.exercise_names import english_exercise_name
        self.assertEqual(english_exercise_name('Weighted Crunch'), 'Machine Crunch')

    def test_latest_comparable_real_loads_not_performed_reps(self):
        exercise = planned()
        routine = {'id': 'a', 'exercises': [exercise]}
        older = session('2026-10-18')
        newer = session(loads=(0, 40, 50))
        simulated = {**session('2026-10-20'), 'origin': 'simulated'}
        before = copy.deepcopy([routine, older, newer])
        self.assertEqual(load_reference(routine, exercise, [simulated, newer, older]),
                         {'date': '2026-10-19', 'loads': [0, 40, 50]})
        self.assertEqual([routine, older, newer], before)
        exercise['nextTargets'] = [{'load_kg': 45, 'reps': 8}] * 2
        self.assertIsNone(load_reference(routine, exercise, [newer]))

    def test_unknown_convention_simulated_or_ambiguous_exercise_is_not_used(self):
        exercise = planned()
        routine = {'id': 'a', 'exercises': [exercise]}
        for change in ({'origin': 'simulated'},):
            self.assertIsNone(load_reference(routine, exercise, [{**session(), **change}]))
        for convention in ('Não informada', 'Anilhas por lado'):
            item = session()
            item['exercises'][0]['load_convention'] = convention
            self.assertIsNone(load_reference(routine, exercise, [item]))
        item = session()
        item['exercises'].append(copy.deepcopy(item['exercises'][0]))
        self.assertIsNone(load_reference(routine, exercise, [item]))
        self.assertIsNone(load_reference(routine, exercise, [session(loads=())]))

    def test_latest_compatible_exercise_from_any_routine_with_any_set_count(self):
        exercise = {**planned(), 'sets': 4}
        routine = {'id': 'new-routine', 'exercises': [exercise]}
        old = {**session('2026-10-18', (20, 25)), 'routineId': 'new-routine'}
        latest = {**session('2026-10-20', (40,)), 'routineId': 'another-routine'}
        incompatible = session('2026-10-21', (99,))
        incompatible['exercises'][0]['load_convention'] = 'Anilhas por lado'
        self.assertEqual(load_reference(routine, exercise, [incompatible, latest, old]),
                         {'date': '2026-10-20', 'loads': [40]})

    def test_new_routine_state_uses_history_without_writing_a_target(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'test.sqlite'
            initialize_tracker(path)
            execute_command(path, {'action': 'addSession', 'session': session()})
            exercise = {**planned(), 'sets': 4}
            routine = {'id': 'new-routine', 'name': 'New routine', 'exercises': [exercise]}
            execute_command(path, {'action': 'addRoutine', 'routine': routine})
            before = load_state(path)['sessions']
            read = load_state(path)['routines'][0]['exercises'][0]
            self.assertEqual(read['loadReference'], {'date': '2026-10-19', 'loads': [30, 35]})
            self.assertNotIn('nextTargets', read)
            with closing(connect(path)) as db:
                self.assertEqual(json.loads(db.execute('SELECT payload FROM routines').fetchone()[0]), routine)
            self.assertEqual(load_state(path)['sessions'], before)

    def test_state_updates_reference_without_persisting_derived_metadata_or_changing_history(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'test.sqlite'
            initialize_tracker(path)
            routine = {'id': 'a', 'name': 'A', 'exercises': [planned()]}
            execute_command(path, {'action': 'addRoutine', 'routine': routine})
            execute_command(path, {'action': 'addSession', 'session': session()})
            state = load_state(path)
            self.assertEqual(state['routines'][0]['exercises'][0]['loadReference']['loads'], [30, 35])
            execute_command(path, {'action': 'updateRoutine', 'routine': state['routines'][0]})
            with closing(connect(path)) as db:
                stored = json.loads(db.execute('SELECT payload FROM routines').fetchone()[0])
                self.assertNotIn('loadReference', stored['exercises'][0])
                self.assertEqual([r[0] for r in db.execute('SELECT reps FROM work_sets')], [6, 6])
            execute_command(path, {'action': 'addSession', 'session': session('2026-10-20', (32, 36))})
            self.assertEqual(load_state(path)['routines'][0]['exercises'][0]['loadReference'],
                             {'date': '2026-10-20', 'loads': [32, 36]})
            routine['exercises'][0]['nextTargets'] = [{'load_kg': 40, 'reps': 8}] * 2
            execute_command(path, {'action': 'updateRoutine', 'routine': routine})
            self.assertNotIn('loadReference', load_state(path)['routines'][0]['exercises'][0])
            self.assertEqual(load_state(path)['routines'][0]['exercises'][0]['nextTargets'], routine['exercises'][0]['nextTargets'])

    def test_derived_reference_is_excluded_from_proposal_plan_identity(self):
        from fitness_agent.planning import presented
        before = planned()
        derived = {**before, 'loadReference': {'date': '2026-10-19', 'loads': [30, 35]}}
        self.assertEqual(presented(derived), presented(before))
        self.assertIn('loadReference', derived)

    def test_dumbbell_side_qualifier_preserves_weight_reference_without_equating_side_results(self):
        exercise = planned()
        routine = {'id': 'a', 'exercises': [exercise]}
        item = session()
        item['exercises'][0]['load_convention'] = 'Por halter; por braço, sem valores D/E separados'
        self.assertEqual(load_reference(routine, exercise, [item]), {'date': '2026-10-19', 'loads': [30, 35]})
        from fitness_agent.progression import convention_key
        self.assertNotEqual(convention_key(item['exercises'][0]['load_convention']), convention_key(exercise['load_convention']))
        item['exercises'][0]['load_convention'] = 'Anilhas por lado'
        self.assertIsNone(load_reference(routine, exercise, [item]))
