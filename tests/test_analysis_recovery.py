import copy
import json
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from unittest.mock import patch

import test_tracker
from fitness_agent.analysis import (list_analyses, process_next, retry_analysis,
                                    recover_interrupted, transient_ollama_error)
from fitness_agent.storage import connect
from fitness_agent.tracker_storage import load_state


class TestAnalysisRecovery(unittest.TestCase):
    setUp = test_tracker.TestTracker.setUp
    save = test_tracker.TestTracker.save
    clock = datetime(2026, 10, 25, 12, tzinfo=timezone.utc)

    def unavailable(self, *args):
        raise URLError(ConnectionRefusedError('Ollama offline'))

    def valid(self, *args):
        return {'content': '{"suggestion_id":"maintain"}'}

    def test_backoff_is_persistent_bounded_and_never_runs_early(self):
        self.save()
        before = load_state(self.db)
        reference = self.clock
        job_id = list_analyses(self.db)[0]['id']
        for attempt, delay in enumerate((60, 300, 900), 1):
            self.assertTrue(process_next(self.db, self.unavailable, now=reference))
            job = list_analyses(self.db)[0]
            self.assertEqual(job['id'], job_id)
            self.assertEqual(job['status'], 'queued')
            self.assertEqual(job['recovery']['attempts'], attempt)
            deadline = reference + timedelta(seconds=delay)
            self.assertEqual(job['recovery']['next_attempt_at'], deadline.isoformat())
            recover_interrupted(self.db)
            self.assertFalse(process_next(self.db, self.unavailable, now=deadline - timedelta(seconds=1)))
            reference = deadline
        process_next(self.db, self.unavailable, now=reference)
        job = list_analyses(self.db)[0]
        self.assertEqual(job['status'], 'failed')
        self.assertEqual(job['recovery']['state'], 'needs_attention')
        self.assertEqual(job['recovery']['attempts'], 4)
        self.assertIsNone(job['recovery']['next_attempt_at'])
        self.assertEqual(load_state(self.db), before)

    def test_success_after_outage_keeps_id_and_clears_recovery(self):
        self.save()
        process_next(self.db, self.unavailable, now=self.clock)
        job_id = list_analyses(self.db)[0]['id']
        process_next(self.db, self.valid, now=self.clock + timedelta(minutes=1))
        job = list_analyses(self.db)[0]
        self.assertEqual((job['id'], job['status'], job['recovery']), (job_id, 'completed', None))
        self.assertFalse(process_next(self.db, self.valid, now=self.clock + timedelta(minutes=2)))
        with closing(connect(self.db)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM workout_analyses').fetchone()[0], 1)

    def test_delayed_job_does_not_block_another_ready_job(self):
        self.save()
        process_next(self.db, self.unavailable, now=self.clock)
        another = copy.deepcopy(test_tracker.session())
        another.update(id='another', date='2026-10-02')
        self.save(another)
        self.assertTrue(process_next(self.db, self.valid, now=self.clock))
        self.assertEqual([job['status'] for job in list_analyses(self.db)], ['completed', 'queued'])

    def test_interrupted_running_returns_to_queue_without_duplicate(self):
        self.save()
        with closing(connect(self.db)) as db, db:
            db.execute("UPDATE workout_analyses SET status='running'")
        recover_interrupted(self.db)
        recover_interrupted(self.db)
        self.assertEqual(len(list_analyses(self.db)), 1)
        self.assertEqual(list_analyses(self.db)[0]['status'], 'queued')
        process_next(self.db, self.valid, now=self.clock)
        self.assertEqual(list_analyses(self.db)[0]['status'], 'completed')

    def test_invalid_response_gets_one_feedback_attempt_then_attention(self):
        self.save()
        calls = []
        def invalid(messages, *args):
            calls.append(copy.deepcopy(messages))
            return {'content': '{"suggestion_id":"invented"}'}
        process_next(self.db, invalid, now=self.clock)
        self.assertEqual(len(calls), 2)
        self.assertIn('bloqueada pelo validador', calls[1][-1]['content'])
        job = list_analyses(self.db)[0]
        self.assertEqual(job['recovery']['error_kind'], 'invalid_response')
        self.assertEqual(job['recovery']['state'], 'needs_attention')
        self.assertFalse(process_next(self.db, invalid, now=self.clock + timedelta(days=1)))
        retry_analysis(self.db, job['id'])
        self.assertIsNone(list_analyses(self.db)[0]['recovery'])
        process_next(self.db, self.valid, now=self.clock)
        self.assertEqual(list_analyses(self.db)[0]['status'], 'completed')

    def test_feedback_can_correct_selection_without_applying_changes(self):
        self.save()
        before = load_state(self.db)
        responses = iter([{'content': 'bad JSON'}, self.valid()])
        process_next(self.db, lambda *args: next(responses), now=self.clock)
        self.assertEqual(list_analyses(self.db)[0]['status'], 'completed')
        self.assertEqual(load_state(self.db), before)

    def test_reviewer_outage_is_not_swallowed_or_published(self):
        self.save()
        with patch('fitness_agent.coach_review.review_plan', side_effect=URLError('offline')):
            process_next(self.db, self.valid, reviewer=self.unavailable, now=self.clock)
        job = list_analyses(self.db)[0]
        self.assertEqual(job['status'], 'queued')
        self.assertEqual(job['recovery']['state'], 'waiting_ollama')
        self.assertIsNone(job['answer'])
        with closing(connect(self.db)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM training_proposals').fetchone()[0], 0)

    def test_transport_classification_uses_cause_and_http_status(self):
        for code, expected in ((503, True), (429, True), (404, False), (400, False)):
            self.assertEqual(transient_ollama_error(HTTPError('local', code, 'error', {}, None)), expected)
        try:
            try:
                raise TimeoutError('timeout')
            except TimeoutError as exc:
                raise RuntimeError('wrapper') from exc
        except RuntimeError as exc:
            self.assertTrue(transient_ollama_error(exc))
        self.assertFalse(transient_ollama_error(RuntimeError('generic legacy error')))

    def test_unknown_legacy_failure_does_not_automatically_retry(self):
        self.save()
        with closing(connect(self.db)) as db, db:
            db.execute("UPDATE workout_analyses SET status='failed',error='generic legacy error'")
        recover_interrupted(self.db)
        self.assertFalse(process_next(self.db, self.valid, now=self.clock))
        self.assertEqual(list_analyses(self.db)[0]['status'], 'failed')

    def test_repeated_shutdowns_stop_after_bounded_resumptions(self):
        self.save()
        for attempt in range(1, 5):
            with closing(connect(self.db)) as db, db:
                db.execute("UPDATE workout_analyses SET status='running'")
            recover_interrupted(self.db)
            job = list_analyses(self.db)[0]
            self.assertEqual(job['recovery']['attempts'], attempt)
            self.assertEqual(job['status'], 'failed' if attempt == 4 else 'queued')
        self.assertEqual(job['recovery']['error_kind'], 'interrupted')
        self.assertEqual(job['recovery']['state'], 'needs_attention')
        self.assertFalse(process_next(self.db, self.valid, now=self.clock))

    def test_reviewer_validation_failure_is_attention_after_its_correction_limit(self):
        self.save()
        before = load_state(self.db)
        with patch('fitness_agent.coach_review.review_plan', side_effect=ValueError('invalid evidence')):
            process_next(self.db, self.valid, reviewer=self.valid, now=self.clock)
        job = list_analyses(self.db)[0]
        self.assertEqual(job['review']['status'], 'failed')
        self.assertEqual(job['recovery']['state'], 'needs_attention')
        self.assertEqual(job['recovery']['error_kind'], 'invalid_response')
        self.assertFalse(process_next(self.db, self.valid, now=self.clock))
        self.assertEqual(load_state(self.db), before)
        retry_analysis(self.db, job['id'])
        self.assertIsNone(list_analyses(self.db)[0]['recovery'])

    def test_weekly_read_exposes_linked_analysis_recovery(self):
        from fitness_agent.weekly import schedule_weekly, list_weekly
        from fitness_agent.profile import save_profile
        save_profile(self.db, {'goal': 'Hypertrophy'}, confirmed=True)
        workout = test_tracker.session()
        workout['date'] = '2026-10-19'
        self.save(workout)
        schedule_weekly(self.db, self.clock)
        report = list_weekly(self.db)[0]
        self.assertEqual(len(report['analyses']), 1)
        job_id = report['analyses'][0]['id']
        with closing(connect(self.db)) as db, db:
            db.execute("UPDATE workout_analyses SET status='failed' WHERE id=?", (job_id,))
        job = list_weekly(self.db)[0]['analyses'][0]
        self.assertEqual(job['id'], job_id)
        self.assertEqual(job['recovery']['state'], 'needs_attention')
        self.assertEqual(job['recovery']['error_kind'], 'unknown')

    def test_manual_retry_after_review_failure_does_not_duplicate_proposal(self):
        import test_planning
        from fitness_agent.planning import list_proposals
        test_planning.TestPlanning.fixture(self)
        before = load_state(self.db)
        def choose(messages, *args):
            options = json.loads(messages[1]['content'])['options']
            key = next(key for key in options if key.startswith('change_'))
            return {'content': json.dumps({'suggestion_id': key})}
        with patch('fitness_agent.coach_review.review_plan', side_effect=ValueError('invalid evidence')):
            process_next(self.db, choose, reviewer=self.valid, now=self.clock)
        self.assertEqual(len(list_proposals(self.db)), 1)
        job_id = list_analyses(self.db)[0]['id']
        retry_analysis(self.db, job_id)
        process_next(self.db, choose, now=self.clock)
        self.assertEqual(len(list_proposals(self.db)), 1)
        self.assertEqual(len(list_analyses(self.db)), 1)
        self.assertIsNone(list_analyses(self.db)[0]['recovery'])
        self.assertEqual(load_state(self.db), before)

    def test_retry_clears_old_failed_review_and_weekly_becomes_pending(self):
        from fitness_agent.profile import save_profile
        from fitness_agent.weekly import schedule_weekly, list_weekly
        save_profile(self.db, {'goal': 'Hypertrophy'}, confirmed=True)
        workout = test_tracker.session()
        workout['date'] = '2026-10-19'
        self.save(workout)
        schedule_weekly(self.db, self.clock)
        job_id = list_weekly(self.db)[0]['summary']['analysis_ids'][0]
        with closing(connect(self.db)) as db, db:
            row = db.execute('SELECT payload FROM workout_analyses WHERE id=?', (job_id,)).fetchone()
            payload = json.loads(row['payload'])
            payload['coach_review'] = {'status': 'failed', 'validation_error': 'invalid evidence'}
            db.execute("UPDATE workout_analyses SET status='completed',payload=? WHERE id=?",
                       (json.dumps(payload), job_id))
        self.assertEqual(list_weekly(self.db)[0]['status'], 'failed')
        retry_analysis(self.db, job_id)
        weekly = list_weekly(self.db)[0]
        self.assertEqual(weekly['status'], 'pending')
        self.assertIsNone(weekly['analyses'][0]['review'])
        self.assertIsNone(weekly['analyses'][0]['recovery'])
