import { test } from 'node:test';
import assert from 'node:assert/strict';
import { parseTrainingState } from '../src/lib/training/state-contract';
import { validateTraining } from '../src/lib/training/validation';
import { queueWorkout, readPendingWorkouts, syncPendingWorkouts } from '../src/lib/training/offline-workouts';
import type { PendingCommand } from '../src/lib/training/offline-workouts';

const session = { id: 'x'.repeat(120), routine: 'A', routineId: 'long-routine-'.repeat(10),
  date: '2026-10-01', origin: 'real' as const, notes: '', exercises: [{ exerciseId: 'opaque-legacy',
    name: 'Curl', muscle: 'Biceps', load_convention: 'Weight per dumbbell', sets: [{load_kg: 7, reps: 8, rir: null}]}] };

test('opaque imported identifiers and session IDs accepted by API remain editable', () => {
  assert.equal(validateTraining({action: 'updateSession', session}).id, session.id);
  assert.deepEqual(parseTrainingState({routines: [], sessions: [session]}).sessions, [session]);
  assert.throws(() => parseTrainingState({routines: [], sessions: [{...session, date: '2026-02-30'}]}));
});

test('invalid target RIR and rest are rejected without coercion', () => {
  const exercise = {exerciseId: 'opaque-legacy', name: 'Curl', load_convention: 'Weight per dumbbell', sets: 2, minReps: 8, maxReps: 12};
  for (const fields of [{targetRirMin: '1', targetRirMax: 2}, {targetRirMin: 3, targetRirMax: 1}, {restSeconds: '120'}, {restSeconds: 0}]) {
    assert.throws(() => validateTraining({action: 'addRoutine', routine: {name: 'A', exercises: [{...exercise, ...fields}]}}));
  }
});

test('malformed acknowledgement keeps the exact queued workout', async () => {
  const values = new Map<string,string>();
  const storage = {get length() {return values.size}, key(i:number) {return [...values.keys()][i] ?? null},
    getItem(k:string) {return values.get(k) ?? null}, setItem(k:string,v:string) {values.set(k,v)}, removeItem(k:string) {values.delete(k)}};
  const command: PendingCommand = {action: 'addSession', session};
  queueWorkout(storage, command);
  await syncPendingWorkouts(storage, async () => { throw Error('The HTTP response failed schema validation'); }, () => assert.fail('invalid response applied'), 1000);
  assert.deepEqual(readPendingWorkouts(storage)[0].command, command);
});
