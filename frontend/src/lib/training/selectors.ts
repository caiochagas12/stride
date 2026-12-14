import { equipmentOf } from "./equipment";
import type { Session, Routine, ExerciseMetadata } from "./types";
import { workingSets } from "./recording";
import { exerciseById } from "../chest";
export const chronological = (a: Session, b: Session) =>
  a.date.localeCompare(b.date) ||
  (a.createdAt || "").localeCompare(b.createdAt || "");
export function describe<T extends ExerciseMetadata>(e: T) {
  const definition = exerciseById(e.exerciseId);
  return {
    ...definition,
    ...e,
    equipment: equipmentOf({ ...definition, ...e }),
    name: e.name || definition?.name || e.exerciseId,
    muscle: e.muscle || definition?.muscle || "Chest",
    load_convention: e.load_convention || definition?.load_convention || "Total weight",
  };
}

export function indexSessions(sessions: Session[]) {
  const sorted = [...sessions].sort((a, b) => chronological(b, a));
  const byRoutine = new Map<string, Session[]>();
  const byExercise = new Map<string, Session[]>();
  let totalSets = 0;
  for (const session of sorted) {
    const routine = byRoutine.get(session.routineId) || [];
    routine.push(session);
    byRoutine.set(session.routineId, routine);
    for (const exercise of session.exercises) {
      totalSets += workingSets(exercise.sets).length;
      const entries = byExercise.get(exercise.exerciseId) || [];
      entries.push(session);
      byExercise.set(exercise.exerciseId, entries);
    }
  }
  return { sorted, byRoutine, byExercise, totalSets };
}
const collator = new Intl.Collator("en", {
  numeric: true,
  sensitivity: "base",
});
export const sortRoutines = (routines: Routine[]) =>
  [...routines].sort((a, b) => collator.compare(a.name, b.name));
