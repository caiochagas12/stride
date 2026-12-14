import { isEquipment } from "./equipment";
import { TRACKER_LIMITS as LIMITS } from '../../generated/tracker-contract';
import { isSetType, validateCardio, validateSupersetGroups } from "./recording";
import { exerciseById } from "../chest";
import type {
  LoggedSet,
  LoggedExercise,
  PlannedExercise,
  Routine,
  Session,
} from "./types";
type RoutinePayload = Omit<Routine, "id"> & { id?: string };
type SessionPayload = Omit<Session, "id"> & { id?: string };
const fail = (message: string): never => {
  throw Error(message);
};
const object = (value: unknown): Record<string, unknown> =>
  value !== null && typeof value === "object"
    ? (value as Record<string, unknown>)
    : {};
const title = (value: unknown): value is string =>
  typeof value === "string" && value.trim().length > 0 && value.length <= LIMITS.text;
const integer = (value: unknown, min: number, max: number): value is number =>
  typeof value === "number" &&
  Number.isInteger(value) &&
  value >= min &&
  value <= max;
export function validateTraining(value: {
  action: "addRoutine" | "updateRoutine";
  routine: unknown;
}): RoutinePayload;
export function validateTraining(value: {
  action: "addSession" | "updateSession";
  session: unknown;
}): SessionPayload;
export function validateTraining(
  value: unknown,
): RoutinePayload | SessionPayload;
export function validateTraining(
  value: unknown,
): RoutinePayload | SessionPayload {
  const input = object(value);
  const routine =
    input.action === "addRoutine" || input.action === "updateRoutine";
  const item = object(routine ? input.routine : input.session);
  if (
    (input.action === "updateRoutine" || input.action === "updateSession") &&
    (typeof item.id !== "string" || !item.id.trim() || (input.action === "updateSession" && item.id.length > LIMITS.sessionId))
  )
    fail("Invalid workout ID.");
  if (
    !title(routine ? item.name : item.routine) ||
    !Array.isArray(item.exercises) ||
    !item.exercises.length ||
    item.exercises.length > LIMITS.exercises
  )
    return fail("Name your workout and add 1–30 exercises.");
  const seen = new Set<string>();
  function metadata(value: unknown) {
    const e = object(value);
    if (typeof e.exerciseId !== "string")
      return fail("Give each exercise a name and include it only once.");
    const known = exerciseById(e.exerciseId);
    if (!e.exerciseId.trim() || (!known && !title(e.name)) || seen.has(e.exerciseId))
      return fail("Give each exercise a name and include it only once.");
    seen.add(e.exerciseId);
    if (e.superset_group !== undefined && (typeof e.superset_group !== "string" || !e.superset_group.trim() || e.superset_group.length > 12))
      return fail("Use a superset group name of 1–12 characters.");
    if (e.equipment !== undefined && !isEquipment(e.equipment)) return fail("Choose a valid equipment type.");
    return {
      ...(isEquipment(e.equipment) ? { equipment: e.equipment } : {}),
      exerciseId: e.exerciseId,
      ...(typeof e.superset_group === "string" ? {superset_group: e.superset_group} : {}),
      name: title(e.name) ? e.name.trim() : known!.name,
      muscle:
        typeof e.muscle === "string" && e.muscle.length <= LIMITS.muscle
          ? e.muscle
          : "Other",
      load_convention:
        typeof e.load_convention === "string" && e.load_convention.length <= LIMITS.text
          ? e.load_convention
          : known?.load_convention || "Total weight",
    };
  }
  if (routine) {
    const exercises: PlannedExercise[] = item.exercises.map((value) => {
      const e = object(value),
        meta = metadata(value);
      if (
        !integer(e.sets, 1, LIMITS.sets) ||
        !integer(e.minReps, 1, LIMITS.plannedReps) ||
        !integer(e.maxReps, e.minReps, LIMITS.plannedReps)
      )
        return fail("Use 1–20 sets and a valid target rep range.");
      if ((e.targetRirMin !== undefined || e.targetRirMax !== undefined)
          && (typeof e.targetRirMin !== 'number' || !Number.isFinite(e.targetRirMin)
            || typeof e.targetRirMax !== 'number' || !Number.isFinite(e.targetRirMax)
            || e.targetRirMin < 0 || e.targetRirMax > LIMITS.rir || e.targetRirMin > e.targetRirMax))
        return fail('Invalid target RIR range.');
      if (e.restSeconds !== undefined && !integer(e.restSeconds, 1, Number.MAX_SAFE_INTEGER))
        return fail('Enter a positive rest duration.');
      let nextTargets: PlannedExercise['nextTargets'];
      if (e.loadStepKg !== undefined && (typeof e.loadStepKg !== 'number' || !Number.isFinite(e.loadStepKg) || e.loadStepKg <= 0 || e.loadStepKg > LIMITS.loadStep))
        return fail('Enter a valid available load increment.');
      if (e.nextTargets !== undefined) {
        if (!Array.isArray(e.nextTargets) || e.nextTargets.length !== e.sets) return fail('Targets must match the planned sets.');
        nextTargets = e.nextTargets.map(value => {
          const target = object(value);
          if (typeof target.load_kg !== 'number' || !Number.isFinite(target.load_kg)
              || target.load_kg < 0 || target.load_kg > LIMITS.plannedLoad || !integer(target.reps, e.minReps as number, e.maxReps as number))
            return fail('Invalid planned target.');
          return { load_kg: target.load_kg, reps: target.reps };
        });
      }
      return { ...meta, sets: e.sets, minReps: e.minReps, maxReps: e.maxReps,
        ...(nextTargets ? { nextTargets } : {}),
        ...(e.loadStepKg === undefined ? {} : { loadStepKg: e.loadStepKg as number }),
        ...(e.targetRirMin === undefined ? {} : {targetRirMin: Number(e.targetRirMin)}),
        ...(e.targetRirMax === undefined ? {} : {targetRirMax: Number(e.targetRirMax)}),
        ...(e.restSeconds === undefined ? {} : {restSeconds: Number(e.restSeconds)}),
      };
    });
    validateSupersetGroups(exercises);
    return {
      ...(input.action === "updateRoutine" ? { id: item.id as string } : {}),
      name: (item.name as string).trim(),
      ...(typeof item.notes === "string" ? {notes: item.notes} : {}),
      ...(typeof item.source === "string" ? {source: item.source} : {}),
      exercises,
    };
  }
  if (item.origin !== "real") fail("Only real completed workouts are accepted.");
  const exercises: LoggedExercise[] = item.exercises.map((value) => {
    const e = object(value),
      meta = metadata(value);
    if (!Array.isArray(e.sets) || !e.sets.length || e.sets.length > LIMITS.sets)
      return fail("Log at least one set per included exercise.");
    const sets: LoggedSet[] = e.sets.map((value) => {
      const s = object(value);
      if (
        typeof s.load_kg !== "number" ||
        !Number.isFinite(s.load_kg) ||
        s.load_kg < 0 ||
        s.load_kg >= LIMITS.loadExclusive ||
        !integer(s.reps, 1, Number.MAX_SAFE_INTEGER) ||
        (s.rir !== null && (typeof s.rir !== "number" || !Number.isFinite(s.rir) || s.rir < 0 || s.rir > LIMITS.rir))
      )
        return fail(
          "Each set needs 0 to less than 10,000 kg, positive reps, and optional RIR from 0–15.",
        );
      if (s.set_type !== undefined && !isSetType(s.set_type)) return fail("Choose a valid set type.");
      return { load_kg: s.load_kg, reps: s.reps, rir: s.rir, ...(isSetType(s.set_type) ? {set_type: s.set_type} : {}) };
    });
    const preparation: { warmup_done?: boolean; preparation_done?: boolean } = {};
    for (const field of ['warmup_done', 'preparation_done'] as const) {
      if (e[field] !== undefined) {
        if (typeof e[field] !== 'boolean') return fail('Choose Done, Not done or Not recorded for preparation.');
        preparation[field] = e[field];
      }
    }
    return { ...meta, ...preparation, sets };
  });
  validateSupersetGroups(exercises);
  const cardio = item.cardio === undefined ? undefined : validateCardio(item.cardio);
  if (
    typeof item.date !== "string" ||
    !/^\d{4}-\d{2}-\d{2}$/.test(item.date) ||
    Number.isNaN(Date.parse(item.date)) ||
    new Date(item.date).toISOString().slice(0, 10) !== item.date ||
    item.date > new Date(Date.now() + 14 * 3600000).toISOString().slice(0, 10)
  )
    return fail("Choose a valid session date, not in the future.");
  if (
    typeof item.routineId !== "string" ||

    typeof item.notes !== "string" ||
    item.notes.length > LIMITS.notes
  )
    return fail("Invalid session details.");
  return {
    ...(input.action === "updateSession" ? { id: item.id as string } : {}),
    routine: (item.routine as string).trim(),
    origin: "real",
    routineId: item.routineId,
    date: item.date,
    notes: item.notes,
    ...(cardio === undefined ? {} : {cardio}),
    exercises,
  };
}
