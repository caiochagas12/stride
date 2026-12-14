import type { DraftExercise } from "./types";

export function currentPrescription(exercise: DraftExercise) {
  const approved = exercise.nextTargets?.length ? exercise.nextTargets : null;
  const reference = !approved ? exercise.loadReference : undefined;
  const loads = approved ? approved.map(target => target.load_kg) : reference?.loads ?? [];
  const targets = loads.length ? [`${Math.max(...loads)} kg`] : [];
  const reps = exercise.minReps !== undefined && exercise.maxReps !== undefined
    ? `${exercise.minReps}–${exercise.maxReps} reps` : null;
  const rir = exercise.targetRirMin !== undefined
    ? `RIR ${exercise.targetRirMin}${exercise.targetRirMax !== undefined && exercise.targetRirMax !== exercise.targetRirMin ? `–${exercise.targetRirMax}` : ""}` : null;
  const rest = exercise.restSeconds !== undefined
    ? `Rest ${exercise.restSeconds % 60 === 0 ? `${exercise.restSeconds / 60} min` : `${exercise.restSeconds} s`}` : null;
  return { targets, reps, rir, rest, referenceDate: reference?.date ?? null };
}
