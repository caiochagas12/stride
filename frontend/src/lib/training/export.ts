import { equipmentLabels, equipmentOf } from "./equipment";
import type { Routine, Session } from "./types";
import { setTypeLabel } from "./recording";
import { exerciseById } from "../chest";

function formatRest(seconds: number): string {
  return seconds % 60 === 0 ? `${seconds / 60} min` : `${seconds} s`;
}


export function formatSession(session: Session, routine?: Routine): string {
  const lines = ["WORKOUT SESSION", `Workout: ${session.routine}`, `Date: ${session.date}`, ""];
  session.exercises.forEach((exercise, index) => {
    const known = exerciseById(exercise.exerciseId);
    const planned = routine?.id === session.routineId
      ? routine.exercises.find(candidate => candidate.exerciseId === exercise.exerciseId)
      : undefined;
    const equipment = equipmentOf({ ...planned, ...exercise });
    lines.push(`${index + 1}. ${exercise.name || known?.name || exercise.exerciseId}`,
      `Muscle: ${exercise.muscle || known?.muscle || "Not recorded"}`,
      `Equipment: ${equipment === "unknown" ? "Not recorded" : equipmentLabels[equipment]}`,
      `Load convention: ${exercise.load_convention || known?.load_convention || "Not recorded"}`,
      `Completed sets: ${exercise.sets.length}`);
    if (planned?.restSeconds !== undefined) lines.push(`REST: ${formatRest(planned.restSeconds)}`);
    if (exercise.superset_group) lines.push(`Superset: ${exercise.superset_group}`);
    for (const [field, label] of [['warmup_done', 'Warm-up'], ['preparation_done', 'Preparation sets']] as const) {
      if (exercise[field] !== undefined) lines.push(`${label}: ${exercise[field] ? 'Done' : 'Not done'}`);
    }
    exercise.sets.forEach((set, i) => {
      lines.push(`  Set ${i + 1}: ${set.load_kg} kg | ${set.reps} reps | RIR: ${set.rir ?? "Not recorded"}${set.set_type && set.set_type !== "working" ? ` | ${setTypeLabel(set.set_type)}` : ""}`);
    });
    lines.push("");
  });
  if (session.cardio?.length) {
    lines.push('CARDIO');
    for (const entry of session.cardio) {
      lines.push(`${entry.modality}: ${entry.duration_seconds} s${entry.distance_km === undefined ? '' : ` | ${entry.distance_km} km`}${entry.speed_kmh === undefined ? '' : ` | ${entry.speed_kmh} km/h`}${entry.incline_percent === undefined ? '' : ` | ${entry.incline_percent}% incline`}`);
    }
  }
  return lines.join("\n").trimEnd();
}
