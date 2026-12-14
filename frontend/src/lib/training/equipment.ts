import type { PlannedExercise } from "../../generated/tracker-contract";
import type { DraftExercise } from "./types";
import { exerciseLabel } from "./exercise-label";
import { createClientId } from "./client-id";

export type Equipment = NonNullable<PlannedExercise["equipment"]>;
export const equipmentLabels: Record<Equipment, string> = {
  cable: "Cable", dumbbell: "Dumbbell", machine: "Machine", barbell: "Barbell", bodyweight: "Bodyweight", unknown: "Not specified",
};
export function isEquipment(value: unknown): value is Equipment {
  return typeof value === "string" && Object.hasOwn(equipmentLabels, value);
}
export function equipmentOf(exercise: { name?: string; equipment?: string; load_convention?: string }): Equipment {
  if (isEquipment(exercise.equipment)) return exercise.equipment;
  const name = (exercise.name ?? "").toLowerCase(), convention = (exercise.load_convention ?? "").toLowerCase();
  if (name.includes("cable") || convention.includes("cabo") || name.includes("rope pushdown")) return "cable";
  if (name.includes("dumbbell") || convention.includes("halter") || convention.includes("dumbbell")) return "dumbbell";
  if (name.includes("barbell")) return "barbell";
  if (["machine", "plate-loaded", "smith", "pec deck"].some(word => name.includes(word))
    || (convention.includes("loaded plates") && !convention.includes("excluding bar"))) return "machine";
  return "unknown";
}
export function changeEquipment(exercise: DraftExercise, equipment: Equipment): DraftExercise {
  if (equipment === equipmentOf(exercise)) return exercise;
  const updated = { ...exercise, name: exerciseLabel(exercise.name), equipment,
    exerciseId: `custom-${createClientId()}`,
    load_convention: equipment === "dumbbell" ? "Weight per dumbbell" : equipment === "cable" ? "Displayed cable stack load"
      : equipment === "barbell" ? "Total loaded plates (both sides, excluding bar)" : "Not specified",
  };
  delete updated.nextTargets;
  delete updated.loadReference;
  delete updated.loadStepKg;
  return updated;
}
