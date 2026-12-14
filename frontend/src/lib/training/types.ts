import type { WorkSet, DraftWorkSet } from "../../types/workout";

export interface Exercise {
  id: string;
  name: string;
  muscle?: string;
  load_convention: string;
  equipment?: string;
}
export interface ExerciseMetadata {
  equipment?: import("./equipment").Equipment;
  exerciseId: string;
  name?: string;
  muscle?: string;
  load_convention?: string;
  superset_group?: string;
}
export type LoggedSet = WorkSet;
export type { LoadReference, PlannedExercise, LoggedExercise, Routine, Session, TrainingState } from "../../generated/tracker-contract";
import type { LoadReference } from "../../generated/tracker-contract";
export type View = "Home" | "My workouts" | "Workout log" | "Progress";
export type Metric = "load_kg" | "reps" | "volume";
export type Theme = "dark" | "light";
export type Modal = "exercise" | "exerciseActions" | "detail" | "discard" | "deleteRoutine" | null;
export type DraftSet = DraftWorkSet;
export interface DraftExercise extends ExerciseMetadata {
  warmup_done?: boolean;
  preparation_done?: boolean;
  loadStepKg?: number;
  nextTargets?: Array<{ load_kg: number; reps: number }>;
  loadReference?: LoadReference;
  name: string;
  muscle: string;
  load_convention: string;
  sets: DraftSet[];
  minReps?: number | string;
  maxReps?: number | string;
  targetRirMin?: number;
  targetRirMax?: number;
  restSeconds?: number;
}
export interface CardioDraft {
  modality: string;
  duration_minutes: string;
  distance_km: string;
  speed_kmh: string;
  incline_percent: string;
}
export interface Draft {
  cardio?: CardioDraft[];
  restTimer?: RestTimerState;
  isRoutine: boolean;
  id?: string;
  routine: string;
  date: string;
  routineId: string;
  notes: string;
  exercises: DraftExercise[];
}
export interface RestTimerState {
  exerciseName: string;
  durationSeconds: number;
  endsAt: number;
}
export type { TrainingCommand } from "../../generated/tracker-contract";
