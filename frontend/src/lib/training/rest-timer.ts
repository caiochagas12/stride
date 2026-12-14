import type { Draft, DraftSet, RestTimerState } from './types';
import { previousSetDefaults, setDefaultsFromPrevious, toggleSetComplete } from './live-workout';

export const REST_DURATION_OPTIONS = [5, 10, 15, 20, 25, 30, 60, 90, 120, 150, 180, 210, 240, 270, 300] as const;

export function isRestTimer(value: unknown): value is RestTimerState {
  if (typeof value !== 'object' || value === null) return false;
  return 'exerciseName' in value && typeof value.exerciseName === 'string' && value.exerciseName.trim() !== ''
    && 'durationSeconds' in value && typeof value.durationSeconds === 'number'
    && Number.isFinite(value.durationSeconds) && value.durationSeconds > 0
    && 'endsAt' in value && typeof value.endsAt === 'number'
    && Number.isSafeInteger(value.endsAt) && value.endsAt > 0;
}

function roundAt(sets: readonly DraftSet[], index: number): number | null {
  let round = -1;
  for (let i = 0; i <= index; i++) {
    const set = sets[i];
    if (!set) return null;
    if (set.set_type !== 'warmup' && (set.set_type !== 'drop' || round < 0)) round++;
  }
  return sets[index]?.set_type === 'warmup' ? null : round;
}

export function completeLiveSet(draft: Draft, exerciseIndex: number, setIndex: number, now: number): Draft {
  if (draft.isRoutine || draft.id) return draft;
  const exercise = draft.exercises[exerciseIndex];
  const previous = exercise?.sets[setIndex];
  if (!previous) return draft;
  const prepared = setDefaultsFromPrevious(previous, previousSetDefaults(exercise.sets, setIndex));
  const next = toggleSetComplete(prepared);
  if (next === previous) return draft;
  const exercises = draft.exercises.map((entry, index) => index === exerciseIndex
    ? { ...entry, sets: entry.sets.map((set, index) => index === setIndex ? next : set) } : entry);
  let restTimer = draft.restTimer;
  if (!previous.completed && next.completed) {
    const group = exercise.superset_group;
    const groupExercises = group ? exercises.filter(entry => entry.superset_group === group) : [];
    const round = roundAt(exercise.sets, setIndex);
    const chainComplete = exercises[exerciseIndex].sets.every((set, index) =>
      roundAt(exercise.sets, index) !== round || set.completed === true);
    const groupComplete = !group || (groupExercises.length >= 2 && groupExercises.every(entry =>
      entry.sets.every((set, index) => roundAt(entry.sets, index) !== round || set.completed === true)));
    if (next.set_type !== 'warmup' && chainComplete && groupComplete) {
      const duration = exercise.restSeconds;
      const candidate = { exerciseName: group ? 'Superset' : exercise.name,
        durationSeconds: duration, endsAt: now + (duration ?? 0) * 1000 };
      restTimer = isRestTimer(candidate) ? candidate : undefined;
    } else {
      restTimer = undefined;
    }
  }
  return { ...draft, restTimer, exercises };
}

export function startManualRest(draft: Draft, durationSeconds: number, now: number, exerciseName = 'Manual rest'): Draft {
  if (draft.isRoutine || draft.id || !REST_DURATION_OPTIONS.some(option => option === durationSeconds)) return draft;
  return { ...draft, restTimer: {
    exerciseName,
    durationSeconds,
    endsAt: now + durationSeconds * 1000,
  } };
}

export function remainingRestSeconds(timer: RestTimerState, now: number): number {
  return Math.max(0, Math.ceil((timer.endsAt - now) / 1000));
}

export function formatRestTime(seconds: number): string {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
}
