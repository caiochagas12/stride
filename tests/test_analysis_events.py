import asyncio
import json
import unittest
from contextlib import closing
from datetime import datetime, timezone, timedelta
from urllib.error import URLError

import test_tracker
from fitness_agent.analysis import list_analyses, process_next, retry_analysis
from fitness_agent.analysis_events import event_batch, record_event, stream_events
from fitness_agent.storage import connect
from fitness_agent.tracker_storage import initialize_tracker, load_state


class TestAnalysisEvents(unittest.TestCase):
    setUp = test_tracker.TestTracker.setUp
    save = test_tracker.TestTracker.save

    def stages(self):
        return [e['stage'] for e in list_analyses(self.db)[0]['events']]

    def test_active_analysis_survives_more_than_twenty_newer_results(self):
        for index in range(22):
            item = test_tracker.session()
            item.update(id=f'queue-{index}', date=f'2026-10-{index + 1:02d}')
            self.save(item)
        with closing(connect(self.db)) as db, db:
            db.execute("UPDATE workout_analyses SET status='completed' WHERE id>1")
            db.execute("UPDATE workout_analyses SET status='running' WHERE id=1")
        results = list_analyses(self.db)
        self.assertEqual(len(results), 21)
        self.assertTrue(any(item['id'] == 1 and item['status'] == 'running' for item in results))

    def test_transient_retry_same_job_durable_sanitized_and_idempotent(self):
        self.save()
        before = load_state(self.db)
        now = datetime(2026, 10, 25, tzinfo=timezone.utc)
        def outage(*args):
            raise URLError('SECRET prompt transport detail')
        process_next(self.db, backend=outage, now=now)
        failed = list_analyses(self.db)[0]
        self.assertEqual(self.stages(), ['queued', 'running', 'selection_requested', 'retry_scheduled'])
        self.assertNotIn('SECRET', json.dumps(failed['events']))
        cursor = failed['events'][-1]['id']
        self.assertFalse(process_next(self.db, backend=outage, now=now + timedelta(seconds=59)))
        process_next(self.db, backend=lambda *args: {'content': '{"suggestion_id":"maintain"}'},
                     now=now + timedelta(seconds=60))
        self.assertEqual(len(list_analyses(self.db)), 1)
        self.assertEqual(list_analyses(self.db)[0]['id'], failed['id'])
        self.assertEqual(self.stages()[-1], 'completed')
        _, reset, replay = event_batch(self.db, cursor)
        self.assertFalse(reset)
        self.assertTrue(all(e['id'] > cursor for e in replay))
        self.save()
        self.assertEqual(load_state(self.db), before)
        self.assertEqual(len(list_analyses(self.db)), 1)

    def test_invalid_selection_correction_and_no_unverified_completion(self):
        self.save()
        answers = iter([{'content': '{"suggestion_id":"invented"}'}, {'content': '{"suggestion_id":"maintain"}'}])
        process_next(self.db, backend=lambda *args: next(answers), reviewer=lambda *args: {'content': '{}'})
        self.assertIn('selection_rejected', self.stages())
        self.assertEqual(self.stages().count('review_rejected'), 2)
        self.assertNotIn('review_verified', self.stages())
        self.assertEqual(self.stages()[-1], 'needs_attention')
        job = list_analyses(self.db)[0]
        retry_analysis(self.db, job['id'])
        self.assertEqual(self.stages()[-1], 'queued')
        self.assertIn('needs_attention', self.stages())

    def test_additive_migration_preserves_existing_workout_and_analysis(self):
        self.save()
        state = load_state(self.db)
        with closing(connect(self.db)) as db, db:
            db.execute('DROP TABLE analysis_events')
        initialize_tracker(self.db)
        self.assertEqual(load_state(self.db), state)
        self.assertEqual(list_analyses(self.db)[0]['events'], [])

    def test_cursor_resync_batch_limit_and_superseded_suppression(self):
        self.save()
        job = list_analyses(self.db)[0]['id']
        for _ in range(110):
            record_event(self.db, job, 'running')
        cursor, reset, batch = event_batch(self.db, 0)
        self.assertFalse(reset)
        self.assertEqual(len(batch), 100)
        self.assertEqual(cursor, batch[-1]['id'])
        self.assertTrue(event_batch(self.db, 10**12)[1])
        with closing(connect(self.db)) as db, db:
            db.execute('DELETE FROM analysis_events WHERE id<50')
        self.assertTrue(event_batch(self.db, 1)[1])
        with closing(connect(self.db)) as db, db:
            db.execute("UPDATE workout_analyses SET status='superseded'")
        record_event(self.db, job, 'completed')
        self.assertEqual(event_batch(self.db, 49)[2], [])

    def test_sse_replay_heartbeat_and_disconnect_without_hanging(self):
        self.save()
        class Request:
            disconnected = False
            async def is_disconnected(self):
                return self.disconnected
        request = Request()
        async def drive():
            stream = stream_events(self.db, request, 0, interval=0, heartbeat=0)
            self.assertEqual(await anext(stream), 'retry: 2000\n\n')
            event = await anext(stream)
            self.assertIn('event: analysis', event)
            self.assertIn('"stage": "queued"', event)
            self.assertEqual(await anext(stream), ': heartbeat\n\n')
            request.disconnected = True
            with self.assertRaises(StopAsyncIteration):
                await anext(stream)
            await stream.aclose()
        asyncio.run(asyncio.wait_for(drive(), timeout=2))

    def test_http_sse_headers_replay_cursor_precedence_and_invalid_bounds(self):
        from unittest.mock import patch
        from test_fastapi import TestFastAPI
        client = TestFastAPI.client(self)
        seen = []
        async def finite_stream(db_path, request, cursor):
            seen.append(cursor)
            yield 'id: 8\nevent: analysis\ndata: {}\n\n'
        with patch('fitness_agent.analysis_events.stream_events', finite_stream):
            response = client.get('/api/analyses/events?cursor=2', headers={'Last-Event-ID': '7'})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers['content-type'].startswith('text/event-stream'))
        self.assertEqual(response.headers['x-accel-buffering'], 'no')
        self.assertEqual(response.headers['cache-control'], 'no-store')
        self.assertEqual(seen, [7])
        for suffix, headers in (('?cursor=-1', {}), ('?cursor=' + '9' * 30, {}),
                                 ('', {'Last-Event-ID': 'bad'}), ('', {'Last-Event-ID': '9' * 30})):
            self.assertEqual(client.get('/api/analyses/events' + suffix, headers=headers).status_code, 400)
