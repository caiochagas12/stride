import { test } from 'node:test';
import assert from 'node:assert/strict';
import { ApiError, apiRequest } from '../src/lib/training/api';
import { queueWorkout, readPendingWorkouts, retryPendingWorkout, syncPendingWorkouts, saveTrainingCache, readTrainingCache } from '../src/lib/training/offline-workouts';
import type { PendingCommand } from '../src/lib/training/offline-workouts';

function storageFixture() {
  const values = new Map<string, string>();
  return { get length() { return values.size; }, key: (index: number) => [...values.keys()][index] ?? null,
    getItem: (key: string) => values.get(key) ?? null, setItem: (key: string, value: string) => { values.set(key, value); },
    removeItem: (key: string) => { values.delete(key); } };
}
function command(id = 'offline-one') {
  return { action: 'addSession' as const, session: { id, routine: 'A', routineId: 'r1', origin: 'real' as const,
    date: '2026-01-01', notes: '', exercises: [{ exerciseId: 'custom-curl', name: 'Curl', muscle: 'Biceps',
      load_convention: 'Por halter', sets: [{ load_kg: 6.5, reps: 10, rir: null }] }] } };
}
test('offline queue freezes payload and preserves separate pending workouts', () => {
  const storage = storageFixture(), original = command();
  queueWorkout(storage, original); queueWorkout(storage, { ...command('offline-two'), session: { ...command('offline-two').session, date: '2026-01-02' } });
  original.session.notes = 'changed after Send';
  assert.equal(readPendingWorkouts(storage)[0].command.session.notes, '');
  assert.throws(() => queueWorkout(storage, original), /different values/);
  assert.equal(readPendingWorkouts(storage).length, 2);
});
test('same routine and date cannot accumulate a second pending identity', () => {
  const storage = storageFixture(); queueWorkout(storage, command());
  assert.throws(() => queueWorkout(storage, command('another-id')), /already waiting to sync for this date/);
  assert.throws(() => queueWorkout(storage, { ...command('same-name'), session: { ...command('same-name').session, routineId: 'other-routine' } }), /already waiting to sync for this date/);
  assert.equal(readPendingWorkouts(storage).length, 1);
  queueWorkout(storage, command());
  assert.equal(readPendingWorkouts(storage).length, 1);
});
test('lost acknowledgement replays the same ID and values without a second server record', async () => {
  const storage = storageFixture(), saved = new Map<string, string>(); let calls = 0;
  queueWorkout(storage, command());
  async function server(input: PendingCommand) {
    calls++;
    const raw = JSON.stringify(input), previous = saved.get(input.session.id);
    if (previous) assert.equal(previous, raw); else saved.set(input.session.id, raw);
    if (calls === 1) throw new ApiError('Response lost', true);
    return { routines: [], sessions: [input.session] };
  }
  const applied: string[] = [];
  await syncPendingWorkouts(storage, server, (_, id) => applied.push(id), 1000);
  assert.equal(readPendingWorkouts(storage)[0].status, 'waiting');
  await syncPendingWorkouts(storage, server, (_, id) => applied.push(id), 5999);
  assert.equal(calls, 1);
  await syncPendingWorkouts(storage, server, (_, id) => applied.push(id), 6000);
  assert.equal(calls, 2); assert.equal(saved.size, 1);
  assert.deepEqual(applied, ['offline-one']); assert.equal(readPendingWorkouts(storage).length, 0);
});
test('HTTP validation needs attention instead of indefinite offline retries', async () => {
  const storage = storageFixture(); queueWorkout(storage, command()); let calls = 0;
  const reject = async () => { calls++; throw new ApiError('Duplicate date', false, 400); };
  await syncPendingWorkouts(storage, reject, () => assert.fail('Rejected workout acknowledged'), 1000);
  assert.equal(readPendingWorkouts(storage)[0].status, 'attention');
  await syncPendingWorkouts(storage, reject, () => {}, 1000000); assert.equal(calls, 1);
  retryPendingWorkout(storage, 'offline-one'); assert.equal(readPendingWorkouts(storage)[0].status, 'waiting');
});
test('storage exhaustion prevents claiming the workout was queued', () => {
  const storage = storageFixture(); storage.setItem = () => { throw Error('Quota exceeded'); };
  assert.throws(() => queueWorkout(storage, command()), /Quota/);
  assert.equal(readPendingWorkouts(storage).length, 0);
});
test('a malformed or mismatched acknowledgement never discards the pending workout', async () => {
  const storage = storageFixture(); queueWorkout(storage, command());
  let applied = false;
  await syncPendingWorkouts(storage, async () => ({ routines: [], sessions: [] }), () => { applied = true; }, 1000);
  assert.equal(applied, false);
  assert.equal(readPendingWorkouts(storage)[0].status, 'waiting');
  assert.match(readPendingWorkouts(storage)[0].error, /did not confirm/);
});
test('offline cache retains prescribed reference while pending workouts remain outside history', () => {
  const storage = storageFixture();
  const state = { routines: [{ id: 'r1', name: 'A', exercises: [{ exerciseId: 'custom-curl', name: 'Curl', muscle: 'Biceps', load_convention: 'Por halter',
    sets: 2, minReps: 8, maxReps: 12, restSeconds: 120, loadReference: { date: '2026-01-01', loads: [6.5, 7] } }] }], sessions: [], schedule: [{ day: 0, routine_id: 'r1' }] };
  saveTrainingCache(storage, state); queueWorkout(storage, command());
  const cached = readTrainingCache(storage);
  assert.equal(cached?.sessions.length, 0);
  assert.deepEqual(cached?.routines[0].exercises[0].loadReference, { date: '2026-01-01', loads: [6.5, 7] });
  assert.deepEqual(cached?.schedule, state.schedule);
});
test('network errors, unavailable token endpoint and validation errors are classified separately', async () => {
  const original = globalThis.fetch;
  try {
    globalThis.fetch = async () => new Response(JSON.stringify({ error: 'Unavailable' }), { status: 503 });
    await assert.rejects(apiRequest('/api/state', {}), e => e instanceof ApiError && e.retryable && e.status === 503);
    globalThis.fetch = async () => new Response(JSON.stringify({ error: 'Rejected' }), { status: 400 });
    await assert.rejects(apiRequest('/api/state', {}), e => e instanceof ApiError && !e.retryable && e.status === 400);
    globalThis.fetch = async () => { throw TypeError('Offline'); };
    await assert.rejects(apiRequest('/api/state', {}), e => e instanceof ApiError && e.retryable && e.status === undefined);
    globalThis.fetch = async () => new Response('{partial', { status: 200 });
    await assert.rejects(apiRequest('/api/state'), e => e instanceof ApiError && e.retryable && e.status === 200);
  } finally { globalThis.fetch = original; }
});
