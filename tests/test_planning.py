import copy
import json
import unittest
from unittest.mock import patch
from contextlib import closing
import test_tracker
from fitness_agent.analysis import process_next
from fitness_agent.planning import list_proposals, decide
from fitness_agent.profile import save_profile
from fitness_agent.storage import connect
from fitness_agent.tracker_storage import execute_command, load_state


class TestPlanning(unittest.TestCase):
    setUp = test_tracker.TestTracker.setUp

    def fixture(self, rir=1, name='Preacher Curl', profile=None):
        save_profile(self.db, profile or {'goal': 'Objetivo de teste'}, confirmed=True)
        routine = {'id': 'r1', 'name': 'Ficha de teste', 'exercises': [{
            'exerciseId': 'custom-test', 'name': name, 'muscle': 'Biceps', 'load_convention': 'Por halter',
            'sets': 2, 'minReps': 8, 'maxReps': 12, 'targetRirMin': 1, 'targetRirMax': 2, 'restSeconds': 120}]}
        execute_command(self.db, {'action': 'addRoutine', 'routine': routine})
        item = test_tracker.session()
        item['exercises'][0].update(name=name, muscle='Biceps')
        for s in item['exercises'][0]['sets']: s['rir'] = rir
        execute_command(self.db, {'action': 'addSession', 'session': item})
        return routine, item

    def process(self):
        def backend(messages, tools, model):
            options = json.loads(messages[-1]['content'])['options']
            key = next((k for k in options if k.startswith('change_')), 'maintain')
            return {'content': json.dumps({'suggestion_id': key})}
        while process_next(self.db, backend): pass
        return list_proposals(self.db)

    def test_approve_is_explicit_idempotent_and_only_changes_future_plan(self):
        routine, item = self.fixture()
        before = load_state(self.db)
        proposal = self.process()[0]
        self.assertEqual(load_state(self.db), before)
        self.assertIn('progression2002', proposal['payload']['reference_library']['references'])
        self.assertEqual(proposal['payload']['after']['nextTargets'][0]['reps'], 11)
        decide(self.db, proposal['id'], 'approve')
        decide(self.db, proposal['id'], 'approve')
        after = load_state(self.db)
        self.assertEqual(after['sessions'], before['sessions'])
        self.assertIn('nextTargets', after['routines'][0]['exercises'][0])
        self.assertEqual(list_proposals(self.db)[0]['status'], 'approved')
        decide(self.db, proposal['id'], 'undo')
        self.assertEqual(load_state(self.db), before)
        self.assertEqual(list_proposals(self.db)[0]['status'], 'reverted')
        with closing(connect(self.db)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM tracker_archive WHERE kind='routine_revision'").fetchone()[0], 2)

    def test_reject_preserves_plan_and_is_idempotent(self):
        self.fixture(); before = load_state(self.db)
        proposal = self.process()[0]
        decide(self.db, proposal['id'], 'reject'); decide(self.db, proposal['id'], 'reject')
        self.assertEqual(load_state(self.db), before)
        with self.assertRaises(ValueError): decide(self.db, proposal['id'], 'approve')

    def test_manual_edit_or_profile_update_blocks_stale_approval(self):
        routine, _ = self.fixture(); proposal = self.process()[0]
        routine['exercises'][0]['restSeconds'] = 150
        execute_command(self.db, {'action': 'updateRoutine', 'routine': routine})
        decide(self.db, proposal['id'], 'approve')
        self.assertEqual(list_proposals(self.db)[0]['status'], 'stale')
        self.assertEqual(load_state(self.db)['routines'][0]['exercises'][0]['restSeconds'], 150)

    def test_profile_update_blocks_approval(self):
        self.fixture(); proposal = self.process()[0]
        save_profile(self.db, {'goal': 'Novo objetivo'}, confirmed=True)
        decide(self.db, proposal['id'], 'approve')
        self.assertEqual(list_proposals(self.db)[0]['status'], 'stale')

    def test_session_edit_invalidates_pending_proposal(self):
        _, item = self.fixture(); self.process()
        item['exercises'][0]['sets'][0]['reps'] = 9
        execute_command(self.db, {'action': 'updateSession', 'session': item})
        self.assertEqual(list_proposals(self.db)[0]['status'], 'stale')

    def test_unknown_rir_does_not_create_progression_proposal(self):
        self.fixture(rir=None)
        self.assertEqual(self.process(), [])

    def test_substitution_requires_exclusion_and_explicitly_accepted_alternative(self):
        self.fixture(name='Overhead triceps extension', profile={'goal': 'Teste',
            'excluded_exercises': ['Overhead triceps extension'], 'accepted_exercises': ['Triceps pushdown']})
        proposal = self.process()[0]
        self.assertEqual(proposal['payload']['after']['name'], 'Triceps pushdown')
        self.assertNotIn('nextTargets', proposal['payload']['after'])
        decide(self.db, proposal['id'], 'approve')
        self.assertEqual(load_state(self.db)['routines'][0]['exercises'][0]['name'], 'Triceps pushdown')
        self.assertEqual(load_state(self.db)['sessions'][0]['exercises'][0]['name'], 'Overhead triceps extension')

    def test_rest_requires_two_comparable_exposures(self):
        _, item = self.fixture(rir=0)
        self.assertEqual(self.process(), [])
        later = copy.deepcopy(item); later.update(id='later', date='2026-10-02')
        execute_command(self.db, {'action': 'addSession', 'session': later})
        proposal = self.process()[0]
        self.assertEqual(proposal['payload']['after']['restSeconds'], 150)
        self.assertIn('desconhecidos', proposal['payload']['reason'])

    def test_deleted_routine_and_invalid_decision_do_not_write(self):
        self.fixture(); proposal = self.process()[0]
        with self.assertRaises(ValueError): decide(self.db, proposal['id'], 'delete')
        execute_command(self.db, {'action': 'deleteRoutine', 'id': 'r1'})
        decide(self.db, proposal['id'], 'approve')
        self.assertEqual(load_state(self.db)['routines'], [])
        self.assertEqual(list_proposals(self.db)[0]['status'], 'stale')

    def test_load_progression_needs_confirmed_increment_and_two_exposures(self):
        routine, item = self.fixture()
        routine['exercises'][0]['loadStepKg'] = 0.5
        execute_command(self.db, {'action': 'updateRoutine', 'routine': routine})
        for s in item['exercises'][0]['sets']: s['reps'] = 12
        execute_command(self.db, {'action': 'updateSession', 'session': item})
        self.assertEqual(self.process(), [])
        later = copy.deepcopy(item); later.update(id='later', date='2026-10-02')
        execute_command(self.db, {'action': 'addSession', 'session': later})
        proposal = self.process()[0]
        self.assertEqual(proposal['payload']['after']['nextTargets'], [{'load_kg': 7, 'reps': 8}] * 2)

    def test_rejected_identical_change_is_not_repeated(self):
        _, item = self.fixture(); proposal = self.process()[0]
        decide(self.db, proposal['id'], 'reject')
        later = copy.deepcopy(item); later.update(id='later', date='2026-10-02')
        execute_command(self.db, {'action': 'addSession', 'session': later})
        self.process()
        self.assertEqual(len(list_proposals(self.db)), 1)

    def test_followup_checks_approved_targets_and_preserves_actual_sets(self):
        _, item = self.fixture(); proposal = self.process()[0]
        with patch('fitness_agent.tracker_storage.now', return_value='2026-10-01T18:00:00+00:00'):
            decide(self.db, proposal['id'], 'approve')
        later = copy.deepcopy(item); later.update(id='later', date='2026-10-02')
        later['exercises'][0]['sets'][0]['reps'] = 11
        execute_command(self.db, {'action': 'addSession', 'session': later})
        from fitness_agent.analysis import list_analyses
        evidence = list_analyses(self.db)[0]['evidence']
        self.assertEqual(evidence['followups'][0]['targets_met_by_set'], [True, True])
        from fitness_agent.coach_review import context
        from fitness_agent.review_presentation import recorded_facts
        self.assertEqual(context(evidence)['facts']['history.followups'][0]['status'], 'achieved')
        self.assertTrue(any(item['id'] == 'history.followups' for item in recorded_facts(evidence, ['history.followups'])))
        self.assertEqual(load_state(self.db)['sessions'][0]['exercises'][0]['sets'][0]['reps'], 11)

    def test_followup_approval_is_not_hidden_by_recent_rejections(self):
        _, item = self.fixture(); proposal = self.process()[0]
        with patch('fitness_agent.tracker_storage.now', return_value='2026-10-01T18:00:00+00:00'):
            decide(self.db, proposal['id'], 'approve')
        with closing(connect(self.db)) as db, db:
            for index in range(31):
                db.execute("INSERT INTO training_proposals(analysis_id,option_key,status,payload,decided_at) VALUES (?,?,'rejected',?,?)",
                           (proposal['analysis_id'], f'rejected-{index}', json.dumps(proposal['payload']), '2026-10-01T19:00:00+00:00'))
        later = copy.deepcopy(item); later.update(id='later', date='2026-10-02')
        execute_command(self.db, {'action': 'addSession', 'session': later})
        from fitness_agent.analysis import list_analyses
        evidence = list_analyses(self.db)[0]['evidence']
        self.assertTrue(all(row['status'] == 'rejected' for row in evidence['previous_decisions']))
        self.assertEqual(evidence['followups'][0]['proposal_id'], proposal['id'])

    def test_no_substitution_without_explicit_permission(self):
        self.fixture(name='Overhead triceps extension', profile={'goal': 'Teste',
            'excluded_exercises': ['Overhead triceps extension']})
        self.assertEqual(self.process(), [])

    def test_http_decision_requires_token_and_uses_stored_proposal(self):
        import threading
        from urllib.request import Request, urlopen
        from urllib.error import HTTPError
        from fitness_agent.logging_ui import LogServer
        self.fixture(); proposal = self.process()[0]
        server = LogServer(('127.0.0.1', 0), self.db)
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        base = f'http://127.0.0.1:{server.server_port}'
        def request(token):
            return Request(base + '/api/proposals/decision', data=json.dumps({
                'id': proposal['id'], 'decision': 'approve', 'after': {'sets': 999}}).encode(),
                headers={'Content-Type': 'application/json', 'X-Log-Token': token})
        try:
            with self.assertRaises(HTTPError) as error: urlopen(request('wrong'), timeout=5)
            self.assertEqual(error.exception.code, 403); error.exception.close()
            self.assertNotIn('nextTargets', load_state(self.db)['routines'][0]['exercises'][0])
            with urlopen(request(server.token), timeout=5) as response:
                self.assertEqual(json.load(response)['proposals'][0]['status'], 'approved')
            self.assertEqual(load_state(self.db)['routines'][0]['exercises'][0]['sets'], 2)
            self.assertEqual(load_state(self.db)['sessions'][0]['exercises'][0]['sets'][0]['reps'], 10)
        finally:
            server.shutdown(); server.server_close(); thread.join()
