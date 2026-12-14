import json
import unittest

from fitness_agent.analysis import list_analyses
from fitness_agent.jhony_import import FORMAT, import_response, latest_import
from fitness_agent.jhony_review import build_packet
from fitness_agent.planning import list_proposals
from fitness_agent.profile import save_profile
from test_jhony_review import TestJhonyReview


class TestJhonyImport(TestJhonyReview):
    def response(self, *, week=None):
        packet_week = week or build_packet(self.db)['week']
        facts = {'start': packet_week['start'], 'end': packet_week['end'],
                 'sessions': packet_week['workouts'], 'training_days': packet_week['training_days'],
                 'working_sets': 2}
        return 'A carga fica igual nesta semana.\n\n```json\n' + json.dumps({
            'format': FORMAT,
            'week': facts,
            'review': {
                'decision': 'maintain',
                'assessment': {
                    'split': 'maintain', 'weekly_rest': 'maintain', 'set_rest': 'maintain',
                    'volume': 'maintain', 'load_reps': 'maintain', 'rir': 'insufficient_data',
                    'exercise_selection': 'maintain', 'body_goal': 'insufficient_data',
                },
                'hypothesis': 'Os registros atuais não sustentam uma mudança de ficha.',
                'uncertainties': ['Uma série está sem RIR informado.'],
                'evidence_ids': [], 'reference_ids': [], 'changes': [], 'schedule': None,
            },
        }, ensure_ascii=False) + '\n```'

    def test_import_verifies_matching_week_without_changes(self):
        self.add_real_session()
        before = len(list_analyses(self.db))

        result = import_response(self.db, self.response())

        self.assertEqual(result['status'], 'verified_no_changes')
        self.assertEqual(result['message'], 'Conferido, sem mudanças.')
        self.assertEqual(len(list_analyses(self.db)), before + 1)
        self.assertEqual(list_proposals(self.db), [])
        self.assertEqual(latest_import(self.db)['status'], 'verified_no_changes')

    def test_import_rejects_week_that_disagrees_with_sqlite(self):
        self.add_real_session()
        before = list_analyses(self.db)
        response = self.response().replace('"working_sets": 2', '"working_sets": 3')

        with self.assertRaisesRegex(ValueError, 'não bate com o histórico'):
            import_response(self.db, response)

        self.assertEqual(list_analyses(self.db), before)

    def test_repeated_identical_import_does_not_duplicate_analysis(self):
        self.add_real_session()
        before = len(list_analyses(self.db))
        first = import_response(self.db, self.response())
        second = import_response(self.db, self.response())

        self.assertEqual(first['analysis_id'], second['analysis_id'])
        self.assertEqual(len(list_analyses(self.db)), before + 1)

    def test_import_accepts_json_fence_without_language_label(self):
        self.add_real_session()

        result = import_response(self.db, self.response().replace('```json', '```'))

        self.assertEqual(result['status'], 'verified_no_changes')

    def test_import_accepts_embedded_json_without_a_code_fence(self):
        self.add_real_session()
        response = self.response().replace('```json\n', '').replace('\n```', '')

        result = import_response(self.db, response)

        self.assertEqual(result['status'], 'verified_no_changes')

    def test_import_stages_a_valid_change_for_approval(self):
        self.add_real_session()
        save_profile(self.db, {
            'goal': 'Objetivo de teste', 'excluded_exercises': ['Preacher Curl'],
            'accepted_exercises': ['Triceps pushdown'],
        }, confirmed=True)
        text = self.response()
        envelope = json.loads(text.split('```json\n', 1)[1].rsplit('\n```', 1)[0])
        envelope['review'].update({
            'decision': 'propose',
            'assessment': {
                'split': 'maintain', 'weekly_rest': 'maintain', 'set_rest': 'maintain',
                'volume': 'maintain', 'load_reps': 'maintain', 'rir': 'insufficient_data',
                'exercise_selection': 'propose', 'body_goal': 'insufficient_data',
            },
            'evidence_ids': ['profile.exclusions', 'profile.goal'],
            'changes': [{'action': 'edit_exercise', 'routine_id': 'routine-1', 'exercise_id': 'curl',
                         'values': {'name': 'Triceps pushdown', 'muscle': 'Triceps',
                                    'load_convention': 'Displayed machine load'}}],
        })
        envelope['review']['changes'][0]['action'] = 'replace_exercise'
        text = 'Proponho ajustar o RIR.\n```json\n' + json.dumps(envelope, ensure_ascii=False) + '\n```'

        result = import_response(self.db, text)

        self.assertEqual(result['status'], 'proposal_pending')
        self.assertEqual(len(list_proposals(self.db)), 1)
        self.assertEqual(list_proposals(self.db)[0]['status'], 'pending')
