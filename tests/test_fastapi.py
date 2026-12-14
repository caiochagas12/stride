import copy
import json
import os
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
import test_tracker
import test_planning
from test_logging_ui import NOTE
from fitness_agent.api import MAX_BODY, create_app
from fitness_agent.api_service import ApiService
from fitness_agent.analysis import list_analyses, process_next
from fitness_agent.planning import list_proposals
from fitness_agent.storage import connect
from fitness_agent.tracker_storage import load_state


class TestFastAPI(unittest.TestCase):
    setUp = test_tracker.TestTracker.setUp
    fixture = test_planning.TestPlanning.fixture

    def client(self, **kwargs):
        app = create_app(self.db, start_worker=False, port=8767, **kwargs)
        client = TestClient(app, base_url='http://127.0.0.1:8767', raise_server_exceptions=False)
        self.addCleanup(client.__exit__, None, None, None)
        client.__enter__()
        return client

    def post(self, client, path, data):
        token = client.get('/api/token').json()['token']
        return client.post(path, json=data, headers={'X-Log-Token': token})

    def test_factory_does_not_open_or_create_database_before_lifespan(self):
        target = self.root / 'factory.sqlite'
        create_app(target, start_worker=False)
        self.assertFalse(target.exists())

    def test_text_limits_reject_before_writing_state(self):
        routine, session = self.fixture()
        client = self.client()
        before = client.get('/api/state').json()
        for kind, field in [('routine', 'name'), ('routine_exercise', 'name'),
                            ('routine_exercise', 'load_convention'), ('routine_exercise', 'muscle'),
                            ('session', 'routine'), ('session_exercise', 'name'),
                            ('session_exercise', 'load_convention'), ('session_exercise', 'muscle')]:
            with self.subTest(kind=kind, field=field):
                is_routine = kind.startswith('routine')
                value = copy.deepcopy(routine if is_routine else session)
                value['id'] = 'invalid-long-text'
                target = value['exercises'][0] if kind.endswith('_exercise') else value
                target[field] = 'A' * (41 if field == 'muscle' else 81)
                command = {'action': 'addRoutine' if is_routine else 'addSession',
                           'routine' if is_routine else 'session': value}
                self.assertEqual(self.post(client, '/api/state', command).status_code, 400)
                self.assertEqual(client.get('/api/state').json(), before)
        routine.update(id='name-boundary', name='A' * 80)
        self.assertEqual(self.post(client, '/api/state', {'action': 'addRoutine', 'routine': routine}).status_code, 200)
        routine.update(id='emoji-boundary', name='🙂' * 41)
        self.assertEqual(self.post(client, '/api/state', {'action': 'addRoutine', 'routine': routine}).status_code, 400)
        routine['name'] = '🙂' * 40
        self.assertEqual(self.post(client, '/api/state', {'action': 'addRoutine', 'routine': routine}).status_code, 200)

    def test_approved_target_followup_is_exposed_without_changing_plan(self):
        from fitness_agent.planning import decide
        _, original = self.fixture()
        process_next(self.db, backend=lambda *args: {'content': '{"suggestion_id":"maintain"}'})
        proposal = next(item for item in list_proposals(self.db) if item['status'] == 'pending')
        with patch('fitness_agent.tracker_storage.now', return_value='2026-10-01T18:00:00+00:00'):
            decide(self.db, proposal['id'], 'approve')
        before = load_state(self.db)['routines']
        later = copy.deepcopy(original)
        later.update(id='followup-api', date='2026-10-02')
        later['exercises'][0]['sets'][0].update(reps=11, rir=0)
        later['exercises'][0]['sets'][1]['rir'] = None
        client = self.client()
        self.assertEqual(self.post(client, '/api/state', {'action': 'addSession', 'session': later}).status_code, 200)
        observed = client.get('/api/analyses').json()['analyses'][0]['evidence']['followups'][0]
        self.assertEqual((observed['scope'], observed['status']), ('load_and_reps', 'achieved'))
        self.assertEqual(observed['actual_rir'], [0, None])
        self.assertEqual([item['effort_status'] for item in observed['sets']], ['not_met', 'unknown'])
        self.assertEqual(client.get('/api/state').json()['routines'], before)

    def test_reads_health_state_history_profile_and_documented_routes(self):
        client = self.client()
        self.assertEqual(client.get('/api/health').json()['api'], 'fastapi')
        self.assertEqual(client.get('/api/state').json(), load_state(self.db))
        self.assertEqual(client.get('/api/history').json(), {'sessions': []})
        self.assertIsNone(client.get('/api/profile').json()['version'])
        self.assertEqual(client.get('/api/analyses').json(), {'analyses': []})
        self.assertEqual(client.get('/api/proposals').json(), {'proposals': []})
        schema = client.get('/openapi.json').json()
        self.assertIn('/api/state', schema['paths'])
        self.assertEqual(schema['paths']['/api/state']['post']['security'], [{'LocalSessionToken': []}])
        self.assertNotIn('422', schema['paths']['/api/state']['post']['responses'])
        self.assertIn('SwaggerUIBundle', client.get('/docs').text)
        self.assertIn('Salvar treino real', client.get('/').text)

    def test_jhony_review_packet_uses_calculated_facts_without_writing_data(self):
        self.fixture()
        client = self.client()
        before_state = load_state(self.db)
        before_analyses = len(list_analyses(self.db))
        response = client.get('/api/jhony-review')
        self.assertEqual(response.status_code, 200)
        packet = response.json()
        self.assertEqual(packet['week']['start'], '2026-09-28')
        self.assertEqual(packet['week']['end'], '2026-10-04')
        self.assertEqual(packet['week']['training_days'], 1)
        self.assertIn('JHONY WEEKLY REVIEW DATA v1', packet['text'])
        data = json.loads(packet['text'].split('\n\n', 1)[1])
        self.assertEqual(data['workouts'][0]['workout'], 'Ficha de teste')
        self.assertEqual(data['workouts'][0]['exercises'][0]['exercise'], 'Preacher Curl')
        sets = data['workouts'][0]['exercises'][0]['sets']
        self.assertEqual(sets[0]['rir'], 1)
        self.assertEqual(sets[1]['rir'], 1)
        self.assertNotIn('review_protocol', packet['text'])
        self.assertEqual(load_state(self.db), before_state)
        self.assertEqual(len(list_analyses(self.db)), before_analyses)

    def test_jhony_review_packet_requires_a_real_session(self):
        response = self.client().get('/api/jhony-review')
        self.assertEqual(response.status_code, 400)
        self.assertIn('treino real', response.json()['error'])

    def test_unknown_routes_and_methods_keep_error_contract(self):
        client = self.client()
        self.assertEqual(client.get('/api/missing').status_code, 404)
        self.assertIn('error', client.get('/api/missing').json())
        self.assertEqual(client.put('/api/state', json={}).status_code, 405)

    def test_token_host_and_types_block_mutation_and_keep_state(self):
        client = self.client(); before = load_state(self.db)
        command = {'action': 'addSession', 'session': test_tracker.session()}
        for headers in ({}, {'X-Log-Token': 'invalid'}, {'Host': 'evil.example', 'X-Log-Token': client.app.state.service.token}):
            with self.subTest(headers=list(headers)):
                response = client.post('/api/state', json=command, headers=headers)
                self.assertEqual(response.status_code, 403)
                self.assertEqual(response.headers['cache-control'], 'no-store')
        self.assertEqual(client.get('/api/state', headers={'Host': 'localhost:8767'}).status_code, 403)
        self.assertEqual(self.post(client, '/api/proposals/decision', {'id': '1', 'decision': 'approve'}).status_code, 400)
        self.assertEqual(load_state(self.db), before)

    def test_malformed_json_body_limits_and_invalid_shape_return_400(self):
        client = self.client()
        headers = {'X-Log-Token': client.app.state.service.token, 'Content-Type': 'application/json'}
        for body in (b'{', b'', b'[]', b'null', b'{}', b'x' * (MAX_BODY + 1)):
            with self.subTest(size=len(body)):
                response = client.post('/api/state', content=body, headers=headers)
                self.assertEqual(response.status_code, 400)
                self.assertIn('error', response.json())

    def test_chunked_body_without_content_length_cannot_bypass_limit(self):
        client = self.client()
        headers = {'X-Log-Token': client.app.state.service.token, 'Content-Type': 'application/json'}
        chunks = (chunk for chunk in (b'x' * 100001, b'x' * 100001))
        self.assertEqual(client.post('/api/state', content=chunks, headers=headers).status_code, 400)

    def test_save_reload_repeated_request_and_null_rir_are_preserved(self):
        client = self.client(); item = test_tracker.session()
        command = {'action': 'addSession', 'session': item}
        self.assertEqual(self.post(client, '/api/state', command).status_code, 200)
        self.assertEqual(self.post(client, '/api/state', command).status_code, 200)
        saved = client.get('/api/state').json()['sessions']
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0]['exercises'][0]['sets'], item['exercises'][0]['sets'])
        self.assertEqual(len(list_analyses(self.db)), 1)
        self.assertEqual(len(client.get('/api/history').json()['sessions']), 1)

    def test_saved_workout_creates_an_independent_automatic_backup(self):
        backup = self.root / 'automatic-backup'
        with patch.dict(os.environ, {'FITNESS_BACKUP_DIR': str(backup)}):
            service = ApiService(self.db)
            service.initialize()
            service.command({'action': 'addSession', 'session': test_tracker.session()})
        copied = backup / 'fitness-latest.db'
        self.assertTrue(copied.exists())
        self.assertEqual(len([path for path in backup.glob('fitness-*.db') if path.name != 'fitness-latest.db']), 1)
        self.assertEqual(load_state(copied)['sessions'][0]['id'], 'test-request')

    def test_simulated_input_is_rejected_without_partial_save(self):
        client = self.client(); before = load_state(self.db)
        item = test_tracker.session(); item['origin'] = 'simulated'
        self.assertEqual(self.post(client, '/api/state', {'action': 'addSession', 'session': item}).status_code, 400)
        self.assertEqual(self.post(client, '/api/preview', {'text': NOTE + '\nDADOS SIMULADOS'}).status_code, 400)
        self.assertEqual(load_state(self.db), before)

    def test_profile_requires_confirmation_and_roundtrips(self):
        client = self.client()
        data = {'profile': {'goal': 'Objetivo fictício', 'available_days': 4}}
        self.assertEqual(self.post(client, '/api/profile', data).status_code, 400)
        data['confirmed'] = 'true'
        self.assertEqual(self.post(client, '/api/profile', data).status_code, 400)
        data['confirmed'] = True
        self.assertEqual(self.post(client, '/api/profile', data).status_code, 200)
        self.assertEqual(client.get('/api/profile').json()['profile']['goal'], 'Objetivo fictício')

    def test_preview_and_confirmed_save_use_only_server_draft(self):
        client = self.client()
        draft = self.post(client, '/api/preview', {'text': NOTE}).json()
        self.assertEqual(load_state(self.db)['sessions'], [])
        data = {'draft_id': draft['draft_id'], 'confirmed': False}
        self.assertEqual(self.post(client, '/api/save', data).status_code, 400)
        data.update(confirmed=True, session={'origin': 'simulated'})
        self.assertEqual(self.post(client, '/api/save', data).status_code, 200)
        self.assertEqual(self.post(client, '/api/save', data).status_code, 400)
        self.assertEqual(len(client.get('/api/history').json()['sessions']), 1)

    def test_ollama_failure_does_not_remove_saved_session(self):
        client = self.client()
        self.post(client, '/api/state', {'action': 'addSession', 'session': test_tracker.session()})
        before = load_state(self.db)
        with patch('fitness_agent.agent.run_agent', side_effect=RuntimeError('Ollama indisponível.')):
            response = self.post(client, '/api/ask', {'question': 'Como foi o treino?'})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(load_state(self.db), before)
        self.assertEqual(self.post(client, '/api/ask', {'question': '   '}).status_code, 400)

    def test_ask_passes_same_database_and_real_origin(self):
        client = self.client()
        with patch('fitness_agent.agent.run_agent', return_value={'answer': 'Teste', 'tool_calls': []}) as run:
            self.assertEqual(self.post(client, '/api/ask', {'question': 'Consulta de teste'}).json()['answer'], 'Teste')
        self.assertEqual(run.call_args.kwargs['origin'], 'real')
        self.assertEqual(Path(run.call_args.args[1]), self.db)

    def test_unexpected_error_is_json_and_does_not_expose_internal_exception(self):
        client = self.client()
        with patch.object(client.app.state.service, 'state', side_effect=OSError('detalhe interno')):
            with self.assertLogs('fitness_agent.api', level='ERROR'):
                response = client.get('/api/state')
        self.assertEqual(response.status_code, 500)
        self.assertNotIn('detalhe interno', response.json()['error'])
        self.assertEqual(response.headers['cache-control'], 'no-store')

    def test_approval_rejection_and_undo_use_existing_transactions(self):
        self.fixture(); before = load_state(self.db)
        process_next(self.db, backend=lambda *args: {'content': '{"suggestion_id":"maintain"}'})
        proposal = list_proposals(self.db)[0]
        client = self.client()
        for decision in ('approve', 'approve', 'undo'):
            self.assertEqual(self.post(client, '/api/proposals/decision', {'id': proposal['id'], 'decision': decision}).status_code, 200)
            self.assertEqual(load_state(self.db)['sessions'], before['sessions'])
        self.assertEqual(load_state(self.db), before)

    def test_failed_analysis_retry_is_queued_and_completed_analysis_cannot_retry(self):
        client = self.client()
        self.post(client, '/api/state', {'action': 'addSession', 'session': test_tracker.session()})
        analysis_id = list_analyses(self.db)[0]['id']
        self.assertEqual(self.post(client, '/api/analyses/retry', {'id': analysis_id}).status_code, 400)
        with closing(connect(self.db)) as db, db:
            db.execute("UPDATE workout_analyses SET status='failed' WHERE id=?", (analysis_id,))
        self.assertEqual(self.post(client, '/api/analyses/retry', {'id': analysis_id}).status_code, 200)
        self.assertEqual(list_analyses(self.db)[0]['status'], 'queued')

    def test_static_frontend_cannot_read_outside_root(self):
        frontend = self.root / 'frontend'; frontend.mkdir()
        (frontend / 'index.html').write_text('<main>Stride de teste</main>', encoding='utf8')
        (self.root / 'secret.txt').write_text('nao expor', encoding='utf8')
        client = self.client(frontend_dir=frontend)
        self.assertIn('Stride de teste', client.get('/').text)
        for path in ('/%2e%2e/secret.txt', '/%2e%2e%2fsecret.txt', '/missing.js'):
            with self.subTest(path=path):
                self.assertEqual(client.get(path).status_code, 404)

    def test_static_frontend_serves_app_entry(self):
        frontend = self.root / 'frontend'; frontend.mkdir()
        (frontend / 'index.html').write_text('<main>Stride de teste</main>', encoding='utf8')
        client = self.client(frontend_dir=frontend)
        for path in ('/app', '/app/'):
            with self.subTest(path=path):
                self.assertIn('Stride de teste', client.get(path).text)

    def test_worker_lifecycle_and_cli_explicit_database(self):
        app = create_app(self.db, port=8767)
        with patch('fitness_agent.api.AnalysisWorker') as worker:
            with TestClient(app, base_url='http://127.0.0.1:8767'):
                worker.return_value.start.assert_called_once()
            worker.return_value.stop.set.assert_called_once()
            worker.return_value.thread.join.assert_called_once()
        from fitness_agent.__main__ import main
        with patch('fitness_agent.api.serve') as serve:
            self.assertEqual(main(['--db', str(self.db), 'serve', '--port', '8767', '--no-browser']), 0)
            self.assertEqual(serve.call_args.kwargs['db_path'], str(self.db))
