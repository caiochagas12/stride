"""Unificação do tracker: persistência e migração somente em bancos temporários."""
import copy
import json
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from urllib.request import Request, urlopen
from unittest.mock import patch

from fitness_agent.storage import connect
from fitness_agent.tracker_storage import initialize_tracker, execute_command, load_state
from fitness_agent.tracker_migration import migrate
from fitness_agent.logging_ui import LogServer
from fitness_agent.tools import weekly_summary


def session():
    return {'id': 'test-request', 'routineId': 'r1', 'date': '2026-10-01',
            'routine': 'Ficha de teste', 'origin': 'real', 'notes': 'Sem dados pessoais.',
            'exercises': [{'exerciseId': 'custom-test', 'name': 'Exercício de teste',
                           'muscle': 'Other', 'load_convention': 'Por halter',
                           'sets': [{'load_kg': 6.5, 'reps': 10, 'rir': 0},
                                    {'load_kg': 6.5, 'reps': 8, 'rir': None}]}]}


class TestTracker(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.db = self.root / 'test.sqlite'
        initialize_tracker(self.db)

    def save(self, value=None):
        return execute_command(self.db, {'action': 'addSession', 'session': value or session()})

    def test_save_reload_and_agent_tools_share_sqlite(self):
        self.save()
        result = load_state(self.db)['sessions'][0]
        for key, value in session().items():
            self.assertEqual(result[key], value)
        self.assertEqual(weekly_summary(self.db, '2026-09-28')['working_sets'], 2)
        self.assertEqual(weekly_summary(self.db, '2026-09-28', 'simulated')['working_sets'], 0)

    def test_english_names_preserve_original_history_and_values(self):
        item = session()
        item['exercises'][0]['name'] = 'Extensão de punho com halter'
        self.save(item)
        result = load_state(self.db)['sessions'][0]
        self.assertEqual(result['exercises'][0]['name'], 'Reverse Wrist Curl')
        self.assertEqual(result['exercises'][0]['sets'], item['exercises'][0]['sets'])
        self.assertEqual(result['exercises'][0]['exerciseId'], 'custom-test')
        with closing(connect(self.db)) as db:
            self.assertEqual(db.execute('SELECT name FROM exercises').fetchone()[0], 'Extensão de punho com halter')

    def test_double_click_and_changed_request_do_not_duplicate(self):
        self.save()
        self.assertEqual(len(self.save()['sessions']), 1)
        changed = session()
        changed['exercises'][0]['sets'][0]['reps'] = 9
        with self.assertRaises(ValueError):
            self.save(changed)
        changed['id'] = 'different-id'
        with self.assertRaises(ValueError):
            self.save(changed)
        self.assertEqual(len(load_state(self.db)['sessions']), 1)

    def test_edit_archives_previous_facts(self):
        self.save()
        edited = session()
        edited['exercises'][0]['sets'][0]['reps'] = 11
        execute_command(self.db, {'action': 'updateSession', 'session': edited})
        self.assertEqual(load_state(self.db)['sessions'][0]['exercises'][0]['sets'][0]['reps'], 11)
        with closing(connect(self.db)) as db:
            before = json.loads(db.execute("SELECT payload FROM tracker_archive WHERE kind='session_revision'").fetchone()[0])
            self.assertEqual(before['exercises'][0]['sets'][0]['reps'], 10)

    def add_named_routine(self, identity, name):
        routine = {'id': identity, 'name': name, 'exercises': [
            {**session()['exercises'][0], 'sets': 2, 'minReps': 8, 'maxReps': 12}]}
        execute_command(self.db, {'action': 'addRoutine', 'routine': routine})

    def test_unlinked_session_matches_unique_routine_without_rewriting_history(self):
        item = session()
        item.update(routineId='', routine='  A — SUPERIORES  ')
        self.save(item)
        self.add_named_routine('current-a', 'A — Superiores')
        for _ in range(2):
            saved = load_state(self.db)['sessions'][0]
            self.assertEqual(saved['routineId'], 'current-a')
            self.assertEqual(saved['exercises'][0]['sets'], item['exercises'][0]['sets'])
            self.assertEqual(saved['date'], item['date'])
            self.assertEqual(saved['routine'], item['routine'])
        with closing(connect(self.db)) as db:
            self.assertEqual(db.execute('SELECT routine_id FROM session_details').fetchone()[0], '')
            self.assertEqual(db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0], 1)

    def test_unlinked_session_does_not_choose_ambiguous_routine(self):
        item = session()
        item['routineId'] = ''
        self.save(item)
        self.add_named_routine('r1', 'Ficha de teste')
        self.add_named_routine('r2', ' FICHA  DE TESTE ')
        self.assertEqual(load_state(self.db)['sessions'][0]['routineId'], '')

    def test_unlinked_session_does_not_match_only_workout_letter(self):
        item = session()
        item.update(routineId='', routine='A — Costas')
        self.save(item)
        self.add_named_routine('current-a', 'A — Superiores')
        self.assertEqual(load_state(self.db)['sessions'][0]['routineId'], '')

    def test_existing_deleted_routine_link_is_not_reassigned_by_name(self):
        self.save()
        self.add_named_routine('replacement', 'Ficha de teste')
        self.assertEqual(load_state(self.db)['sessions'][0]['routineId'], 'r1')

    def test_remove_routine_preserves_completed_session(self):
        self.save()
        routine = {'id': 'r1', 'name': 'Ficha de teste', 'exercises': [
            {**session()['exercises'][0], 'sets': 2, 'minReps': 8, 'maxReps': 12}]}
        execute_command(self.db, {'action': 'addRoutine', 'routine': routine})
        result = execute_command(self.db, {'action': 'deleteRoutine', 'id': 'r1'})
        self.assertEqual(result['routines'], [])
        self.assertEqual(len(result['sessions']), 1)
        self.assertEqual(weekly_summary(self.db, '2026-09-28')['working_sets'], 2)

    def test_invalid_or_simulated_session_leaves_no_partial_rows(self):
        values = []
        for field, value in [('origin','simulated'),('date','2026-02-30'),('date','2999-01-01')]:
            item = session()
            item[field] = value
            values.append(item)
        for field, value in [('rir', True),('rir', float('nan')),('load_kg',float('inf')),('reps',0)]:
            item = session()
            item['exercises'][0]['sets'][0][field] = value
            values.append(item)
        for item in values:
            with self.assertRaises(ValueError):
                self.save(item)
        self.assertEqual(load_state(self.db)['sessions'], [])
        with closing(connect(self.db)) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM work_sets').fetchone()[0], 0)

    def test_routine_rejects_load_increment_above_five_kg(self):
        routine = {'id': 'r1', 'name': 'Ficha de teste', 'exercises': [
            {**session()['exercises'][0], 'sets': 2, 'minReps': 8, 'maxReps': 12,
             'loadStepKg': 5.01}]}
        with self.assertRaisesRegex(ValueError, 'Incremento de carga inválido'):
            execute_command(self.db, {'action': 'addRoutine', 'routine': routine})

    def test_legacy_migration_preserves_history_and_archives_four_routines(self):
        self.save()
        old_session = session()
        old_session.update(id='legacy-id', name='Ficha antiga', date='2026-09-30')
        old_session.pop('routine')
        old_session.pop('origin')
        for exercise in old_session['exercises']:
            exercise['load'] = exercise.pop('load_convention')
            for work_set in exercise['sets']:
                work_set['weight'] = work_set.pop('load_kg')
        source = self.root / 'legacy.json'
        legacy = {'routines': [{'id':str(i),'name':f'Antiga {i}'} for i in range(4)],
                  'sessions': [old_session], 'goals': [{'id':'keep-me'}]}
        source.write_text(json.dumps(legacy), encoding='utf8')
        program = self.root / 'synthetic-program.json'
        program.write_text(json.dumps({'routines': [
            {'id': f'synthetic-{letter}', 'name': f'Synthetic routine {letter.upper()}',
             'notes': 'Fictitious migration fixture, not a training recommendation.',
             'exercises': [
                 {'exerciseId': f'custom-synthetic-{letter}-{index}',
                  'name': f'Synthetic movement {letter.upper()}{index}',
                  'muscle': 'Other', 'load_convention': 'Total weight',
                  'sets': count, 'minReps': 8, 'maxReps': 12}
                 for index, count in enumerate(counts, 1)]}
            for letter, counts in zip('abcd', ((7, 7, 7), (7, 7), (8, 8, 7), (7, 7)))
        ]}), encoding='utf8')
        result = migrate(source, program, self.db, self.root/'backup1')
        self.assertEqual(result['total_sessions'], 2)
        self.assertEqual(result['active_routines'], 4)
        state = load_state(self.db)
        self.assertEqual([sum(e['sets'] for e in r['exercises']) for r in state['routines']], [21,14,23,14])
        self.assertEqual(source.read_text(), json.dumps(legacy))
        with closing(connect(self.db)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM tracker_archive WHERE kind='legacy_routine'").fetchone()[0], 4)
            archived = json.loads(db.execute("SELECT payload FROM tracker_archive WHERE kind='legacy_state'").fetchone()[0])
            self.assertEqual(archived['goals'], legacy['goals'])
        again = migrate(source, program, self.db, self.root/'backup2')
        self.assertTrue(again['already_applied'])
        self.assertEqual(again['total_sessions'], 2)

    def test_http_saved_session_visible_after_reload_and_ollama_failure(self):
        server = LogServer(('127.0.0.1',0), self.db)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            base = f'http://127.0.0.1:{server.server_port}'
            with urlopen(base+'/api/token') as response:
                token = json.load(response)['token']
            request = Request(base+'/api/state', data=json.dumps({'action':'addSession','session':session()}).encode(),
                              headers={'Content-Type':'application/json','X-Log-Token':token})
            with urlopen(request) as response:
                self.assertEqual(len(json.load(response)['sessions']), 1)
            with urlopen(base+'/api/state') as response:
                self.assertEqual(json.load(response)['sessions'][0]['exercises'], session()['exercises'])
            with patch('fitness_agent.agent.run_agent', side_effect=RuntimeError('Ollama indisponível')):
                request = Request(base+'/api/ask', data=json.dumps({'question':'Analise meus treinos'}).encode(),
                                  headers={'Content-Type':'application/json','X-Log-Token':token})
                from urllib.error import HTTPError
                with self.assertRaises(HTTPError) as error:
                    urlopen(request)
                self.assertEqual(error.exception.code, 503)
                error.exception.close()
            self.assertEqual(len(load_state(self.db)['sessions']), 1)
        finally:
            server.shutdown()
            server.server_close()
            worker.join()

    def test_http_save_survives_server_restart_without_duplicate(self):
        """O navegador pode reenviar após perder a resposta ou reiniciar a API."""
        for attempt in range(2):
            server = LogServer(('127.0.0.1', 0), self.db)
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                base = f'http://127.0.0.1:{server.server_port}'
                with urlopen(base + '/api/token', timeout=5) as response:
                    token = json.load(response)['token']
                with urlopen(base + '/api/state', timeout=5) as response:
                    self.assertEqual(len(json.load(response)['sessions']), attempt)
                request = Request(base + '/api/state',
                                  data=json.dumps({'action': 'addSession', 'session': session()}).encode(),
                                  headers={'Content-Type': 'application/json', 'X-Log-Token': token})
                with urlopen(request, timeout=5) as response:
                    saved = json.load(response)['sessions']
                self.assertEqual(len(saved), 1)
                self.assertEqual(saved[0]['exercises'], session()['exercises'])
            finally:
                server.shutdown()
                server.server_close()
                worker.join()
        self.assertEqual(weekly_summary(self.db, '2026-09-28')['working_sets'], 2)
