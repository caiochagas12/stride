import type { Draft, DraftExercise, Session } from "./types";
import { cardioDraft } from "./recording";
import { describe } from "./selectors";

type DraftExerciseReplacement = Pick<DraftExercise, "exerciseId" | "name" | "muscle" | "load_convention" | "equipment" | "minReps" | "maxReps">;


export function sessionDraft(session: Session): Draft {
  return {
    isRoutine: false,
    id: session.id,
    routine: session.routine,
    date: session.date,
    routineId: session.routineId,
    notes: session.notes,
    ...(session.cardio?.length ? { cardio: cardioDraft(session.cardio) } : {}),
    exercises: session.exercises.map((exercise) => ({
      ...describe(exercise),
      sets: exercise.sets.map((set) => ({
        ...(set.set_type === undefined ? {} : { set_type: set.set_type }),
        load_kg: String(set.load_kg),
        reps: String(set.reps),
        rir: set.rir == null ? "" : String(set.rir),
      })),
    })),
  };
}


export function moveDraftExercise(draft: Draft, exerciseId: string, direction: -1 | 1): Draft {
  const from = draft.exercises.findIndex((exercise) => exercise.exerciseId === exerciseId);
  const to = from + direction;
  if (from < 0 || to < 0 || to >= draft.exercises.length) return draft;
  const exercises = [...draft.exercises];
  [exercises[from], exercises[to]] = [exercises[to], exercises[from]];
  return { ...draft, exercises };
}

export function replaceDraftExercise(draft: Draft, exerciseId: string, replacement: DraftExerciseReplacement): Draft {
  const current = draft.exercises.find(exercise => exercise.exerciseId === exerciseId);
  if (!current || draft.exercises.some(exercise => exercise.exerciseId === replacement.exerciseId && exercise.exerciseId !== exerciseId)) return draft;
  const sets = current.sets.map(() => ({ load_kg: "", reps: "", rir: "" }));
  const next: DraftExercise = {
    exerciseId: replacement.exerciseId,
    name: replacement.name,
    muscle: replacement.muscle,
    load_convention: replacement.load_convention,
    ...(replacement.equipment === undefined ? {} : { equipment: replacement.equipment }),
    ...(replacement.minReps === undefined ? {} : { minReps: replacement.minReps }),
    ...(replacement.maxReps === undefined ? {} : { maxReps: replacement.maxReps }),
    sets,
  };
  return { ...draft, restTimer: undefined, exercises: draft.exercises.map(exercise =>
    exercise.exerciseId === exerciseId ? next : exercise) };
}

export function ungroupExercise(draft: Draft, exerciseId: string): Draft {
  const group = draft.exercises.find(exercise => exercise.exerciseId === exerciseId)?.superset_group;
  if (!group) return draft;
  const remaining = draft.exercises.filter(exercise => exercise.superset_group === group && exercise.exerciseId !== exerciseId);
  return { ...draft, restTimer: undefined, exercises: draft.exercises.map(exercise => {
    if (exercise.exerciseId !== exerciseId && !(remaining.length < 2 && exercise.superset_group === group)) return exercise;
    const next = { ...exercise };
    delete next.superset_group;
    return next;
  }) };
}

export function combineExercises(draft: Draft, exerciseId: string, partnerId: string): Draft {
  if (exerciseId === partnerId || !draft.exercises.some(exercise => exercise.exerciseId === exerciseId)
      || !draft.exercises.some(exercise => exercise.exerciseId === partnerId)) return draft;
  const current = ungroupExercise(draft, exerciseId);
  const partner = current.exercises.find(exercise => exercise.exerciseId === partnerId);
  if (!partner) return draft;
  const groups = new Set(current.exercises.map(exercise => exercise.superset_group));
  let number = 1;
  while (groups.has(`s${number}`)) number++;
  const group = partner.superset_group ?? `s${number}`;
  return { ...current, restTimer: undefined, exercises: current.exercises.map(exercise =>
    exercise.exerciseId === exerciseId || exercise.exerciseId === partnerId ? { ...exercise, superset_group: group } : exercise) };
}
