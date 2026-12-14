"""Durable public lifecycle events, independent from model prompts and responses."""
import asyncio
import json
from contextlib import closing
from datetime import datetime, timezone

from .storage import connect

SCHEMA = '''CREATE TABLE IF NOT EXISTS analysis_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    analysis_id INTEGER NOT NULL REFERENCES workout_analyses(id),
    stage TEXT NOT NULL,
    created_at TEXT NOT NULL,
    details TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS analysis_events_job ON analysis_events(analysis_id,id);'''

STAGES = frozenset(('queued', 'running', 'selection_requested', 'selection_validating',
    'selection_rejected', 'selection_verified', 'review_requested', 'review_validating',
    'review_rejected', 'review_verified', 'retry_scheduled', 'needs_attention',
    'completed', 'interrupted', 'superseded'))


def append_event(db, analysis_id, stage, *, attempt=None, next_attempt_at=None):
    if stage not in STAGES:
        raise ValueError('Unknown analysis stage.')
    row = db.execute('SELECT status FROM workout_analyses WHERE id=?', (analysis_id,)).fetchone()
    if not row or (row['status'] == 'superseded' and stage != 'superseded'):
        return
    details = {}
    if attempt is not None:
        details['attempt'] = attempt
    if next_attempt_at is not None:
        details['next_attempt_at'] = next_attempt_at
    db.execute('INSERT INTO analysis_events(analysis_id,stage,created_at,details) VALUES (?,?,?,?)',
               (analysis_id, stage, datetime.now(timezone.utc).isoformat(), json.dumps(details)))

    db.execute('DELETE FROM analysis_events WHERE id IN (SELECT id FROM analysis_events ORDER BY id DESC LIMIT -1 OFFSET 5000)')


def record_event(db_path, analysis_id, stage, **details):
    with closing(connect(db_path)) as db, db:
        append_event(db, analysis_id, stage, **details)


def decode(row):
    return {**{key: row[key] for key in ('id', 'analysis_id', 'stage', 'created_at')},
            **json.loads(row['details'])}


def timeline(db, analysis_id):
    rows = db.execute('SELECT * FROM analysis_events WHERE analysis_id=? ORDER BY id DESC LIMIT 60',
                      (analysis_id,)).fetchall()
    return [decode(row) for row in reversed(rows)]


def event_batch(db_path, cursor):
    with closing(connect(db_path)) as db:
        bounds = db.execute('SELECT MIN(id),MAX(id) FROM analysis_events').fetchone()
        low, high = bounds[0] or 0, bounds[1] or 0
        reset = cursor > high or (low > 0 and cursor < low - 1)
        if reset:
            return high, True, []
        rows = db.execute('SELECT e.* FROM analysis_events e JOIN workout_analyses a ON a.id=e.analysis_id '
                          "WHERE e.id>? AND a.status!='superseded' ORDER BY e.id LIMIT 100", (cursor,)).fetchall()
        return (rows[-1]['id'] if rows else high), False, [decode(row) for row in rows]


async def stream_events(db_path, request, cursor, *, interval=1, heartbeat=15):
    elapsed = 0
    yield 'retry: 2000\n\n'
    while not await request.is_disconnected():
        cursor, reset, events = await asyncio.to_thread(event_batch, db_path, cursor)
        if reset:
            yield f'id: {cursor}\nevent: resync\ndata: {{}}\n\n'
        for event in events:
            yield f"id: {event['id']}\nevent: analysis\ndata: {json.dumps(event)}\n\n"
        if elapsed >= heartbeat:
            yield ': heartbeat\n\n'
            elapsed = 0
        await asyncio.sleep(interval)
        elapsed += interval
