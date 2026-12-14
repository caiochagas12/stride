import type { Draft, Routine } from "./types";
import { cardioPayload } from "./recording";
import { validateTraining } from "./validation";


export function workoutCommand(draft: Draft, routines: readonly Routine[]) {
  const session = {
    ...draft,
    origin: "real" as const,
    ...(!draft.isRoutine && draft.cardio?.length ? { cardio: cardioPayload(draft.cardio) } : {}),
    exercises: draft.exercises.map((e) => {
      if (draft.isRoutine)
        return {
          ...e,
          sets: e.sets.length,
          minReps: Number(e.minReps ?? 8),
          maxReps: Number(e.maxReps ?? 12),
        };
      if (!e.sets.length)
        throw Error("Every exercise needs at least one set.");
      return {
        ...e,
        sets: e.sets.map((s) => {
          if (s.load_kg === "" || s.reps === "")
            throw Error(
              "Enter weight and reps for every set. Use 0 kg for bodyweight, or remove an unused set.",
            );
          return {
            load_kg: Number(s.load_kg),
            reps: Number(s.reps),
            rir: s.rir === "" ? null : Number(s.rir),
            ...(s.set_type ? { set_type: s.set_type } : {}),
          };
        }),
      };
    }),
  };
  const command = draft.isRoutine
    ? {
        action: draft.id
          ? ("updateRoutine" as const)
          : ("addRoutine" as const),
        routine: validateTraining({
          action: draft.id ? "updateRoutine" : "addRoutine",
          routine: { ...routines.find(r => r.id === draft.id), ...session, name: draft.routine, notes: routines.find(r => r.id === draft.id)?.notes ?? session.notes },
        }),
      }
    : {
        action: draft.id ? ("updateSession" as const) : ("addSession" as const),
        session: validateTraining({ action: draft.id ? "updateSession" : "addSession", session }),
      };
  return command;
}
