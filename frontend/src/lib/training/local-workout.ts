import type { Draft, DraftExercise, DraftSet } from "./types";
import { isSetType, isCardioDraft } from "./recording";
import { isRestTimer } from "./rest-timer";

export const LOCAL_WORKOUT_KEY = "stride-workout-in-progress-v1";
export interface LocalWorkout {
  version: 1;
  draft: Draft;
  requestId: string;
}
export type LocalWorkoutState =
  | { kind: "empty" }
  | { kind: "saved"; value: LocalWorkout }
  | { kind: "invalid"; message: string }
  | { kind: "unavailable"; message: string };
export type WorkoutStorage = Pick<Storage, "getItem" | "setItem" | "removeItem">;

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
function workSet(value: unknown): value is DraftSet {
  return record(value) && typeof value.load_kg === "string" && typeof value.reps === "string" && typeof value.rir === "string"
    && (value.set_type === undefined || isSetType(value.set_type))
    && (value.completed === undefined || typeof value.completed === "boolean");
}
function finite(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}
function exercise(value: unknown): value is DraftExercise {
  if (!record(value) || typeof value.exerciseId !== "string" || typeof value.name !== "string"
    || typeof value.muscle !== "string" || typeof value.load_convention !== "string"
    || !Array.isArray(value.sets) || !value.sets.every(workSet)) return false;
  if (value.superset_group !== undefined && (typeof value.superset_group !== "string" || !value.superset_group.trim() || value.superset_group.length > 12)) return false;
  for (const field of ["warmup_done", "preparation_done"]) {
    if (value[field] !== undefined && typeof value[field] !== "boolean") return false;
  }
  for (const key of ["minReps", "maxReps"]) {
    if (value[key] !== undefined && typeof value[key] !== "string" && !finite(value[key])) return false;
  }
  for (const key of ["loadStepKg", "targetRirMin", "targetRirMax", "restSeconds"]) {
    if (value[key] !== undefined && !finite(value[key])) return false;
  }
  if (value.loadReference !== undefined) {
    const reference = value.loadReference;
    if (!record(reference) || typeof reference.date !== "string"
      || !/^\d{4}-\d{2}-\d{2}$/.test(reference.date) || (!Number.isFinite(Date.parse(reference.date)) || new Date(reference.date).toISOString().slice(0, 10) !== reference.date)
      || !Array.isArray(reference.loads) || !reference.loads.length
      || !reference.loads.every(load => finite(load) && load >= 0 && load < 10000)) return false;
  }
  return value.nextTargets === undefined || (Array.isArray(value.nextTargets)
    && value.nextTargets.every(target => record(target) && finite(target.load_kg) && finite(target.reps)));
}
function localWorkout(value: unknown): value is LocalWorkout {
  if (!record(value) || value.version !== 1 || typeof value.requestId !== "string" || !value.requestId.trim()) return false;
  const draft = value.draft;
  return record(draft) && draft.isRoutine === false && draft.id === undefined
    && (draft.cardio === undefined || (Array.isArray(draft.cardio) && draft.cardio.length <= 20 && draft.cardio.every(isCardioDraft)))
    && (draft.restTimer === undefined || isRestTimer(draft.restTimer))
    && typeof draft.routine === "string" && typeof draft.date === "string"
    && typeof draft.routineId === "string" && typeof draft.notes === "string"
    && Array.isArray(draft.exercises) && draft.exercises.every(exercise);
}

export function readLocalWorkout(storage: WorkoutStorage): LocalWorkoutState {
  let raw: string | null;
  try { raw = storage.getItem(LOCAL_WORKOUT_KEY); }
  catch { return { kind: "unavailable", message: "Local storage unavailable. New changes may not be recoverable." }; }
  if (raw === null) return { kind: "empty" };
  try {
    const value: unknown = JSON.parse(raw);
    if (record(value) && record(value.draft) && value.draft.restTimer !== undefined && !isRestTimer(value.draft.restTimer)) {
      delete value.draft.restTimer;
    }
    if (localWorkout(value)) return { kind: "saved", value };
  } catch {                                                             }
  return { kind: "invalid", message: "An incompatible draft is saved on this device. Discard it before starting another workout." };
}

export function saveLocalWorkout(storage: WorkoutStorage, value: LocalWorkout): void {
  if (!localWorkout(value)) throw Error("Somente treinos novos podem ser guardados como rascunho local.");
  const previous = readLocalWorkout(storage);
  if (previous.kind === "invalid" || previous.kind === "unavailable") throw Error(previous.message);
  if (previous.kind === "saved" && previous.value.requestId !== value.requestId) {
    throw Error("Another workout is saved on this device. It has not been overwritten.");
  }
  storage.setItem(LOCAL_WORKOUT_KEY, JSON.stringify(value));
}

export function clearLocalWorkout(storage: WorkoutStorage, requestId?: string | null): void {
  if (requestId) {
    const previous = readLocalWorkout(storage);
    if (previous.kind === "invalid" || previous.kind === "unavailable") throw Error(previous.message);
    if (previous.kind === "saved" && previous.value.requestId !== requestId) {
      throw Error("Another workout is saved on this device. It has not been removed.");
    }
  }
  storage.removeItem(LOCAL_WORKOUT_KEY);
}
