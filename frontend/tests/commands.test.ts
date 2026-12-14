import { test } from 'node:test';
import assert from 'node:assert/strict';
import { workoutCommand } from '../src/lib/training/commands';
import type { Draft, Routine } from '../src/lib/training/types';

function draft(): Draft {
  return { isRoutine: false, routine: 'Fixture', routineId: 'r', date: '2026-10-01', notes: '',
    exercises: [{ exerciseId: 'custom-curl', name: 'Curl', muscle: 'Biceps', load_convention: 'Per dumbbell',
      warmup_done: false, preparation_done: true,
      sets: [{ load_kg: '0', reps: '10', rir: '' }, { load_kg: '12.5', reps: '8', rir: '0' }] }] };
}

test('workout command preserves unknown RIR, zero, preparation and cardio without mutating the draft', () => {
  const input = draft();
  input.cardio = [{ modality: 'Walking', duration_minutes: '13', distance_km: '', speed_kmh: '4,5', incline_percent: '13' }];
  const before = structuredClone(input);
  const command = workoutCommand(input, []);
  assert.equal(command.action, 'addSession');
  if (!('session' in command)) throw Error('Expected session command');
  assert.deepEqual(command.session.exercises[0].sets, [{load_kg: 0, reps: 10, rir: null}, {load_kg: 12.5, reps: 8, rir: 0}]);
  assert.equal(command.session.exercises[0].warmup_done, false);
  assert.equal(command.session.exercises[0].preparation_done, true);
  assert.deepEqual(command.session.cardio, [{modality: 'Walking', duration_seconds: 780, speed_kmh: 4.5, incline_percent: 13}]);
  assert.deepEqual(input, before);
  assert.equal(workoutCommand({...input, id: 'existing-session'}, []).action, 'updateSession');
});

test('routine commands preserve approved targets and existing notes without copying completed sets', () => {
  const input = draft(); input.isRoutine = true;
  const exercise = input.exercises[0];
  exercise.nextTargets = [{load_kg: 15, reps: 8}, {load_kg: 15, reps: 8}];
  exercise.minReps = '8'; exercise.maxReps = '12'; exercise.restSeconds = 90;
  const existing: Routine = {id: 'r', name: 'Old name', notes: 'Keep this note', exercises: []};
  for (const id of [undefined, 'r']) {
    const command = workoutCommand({...input, id}, [existing]);
    if (!('routine' in command)) throw Error('Expected routine command');
    assert.equal(command.action, id ? 'updateRoutine' : 'addRoutine');
    assert.equal(command.routine.notes, id ? 'Keep this note' : '');
    assert.deepEqual(command.routine.exercises[0].nextTargets, exercise.nextTargets);
    assert.equal(command.routine.exercises[0].sets, 2);
  }
});

test('an incomplete session fails before any command can be sent', () => {
  const input = draft(); input.exercises[0].sets[0].reps = '';
  assert.throws(() => workoutCommand(input, []), /Enter weight and reps/);
  input.exercises[0].sets = [];
  assert.throws(() => workoutCommand(input, []), /at least one set/);
});
