import type { Exercise } from "./training/types";
export { validateTraining } from "./training/validation";

export const exercises: Exercise[] = [
  {
    id: "plate-loaded-bench",
    name: "Plate-Loaded Bench Press",
    equipment: "Plate-loaded machine",
    muscle: "Chest",
    load_convention: "Total loaded plates (both sides)",
  },
  {
    id: "curl",
    name: "Barbell curl",
    equipment: "Barbell",
    muscle: "Biceps",
    load_convention: "Total loaded plates (both sides, excluding bar)",
  },
  {
    id: "hammer",
    name: "Hammer curl",
    equipment: "Dumbbells",
    muscle: "Biceps",
    load_convention: "Weight per dumbbell",
  },
  {
    id: "pushdown",
    name: "Triceps pushdown",
    equipment: "Cable",
    muscle: "Triceps",
    load_convention: "Displayed machine load",
  },
  {
    id: "extension",
    name: "Overhead triceps extension",
    equipment: "Dumbbell",
    muscle: "Triceps",
    load_convention: "Total dumbbell weight",
  },
  {
    id: "pulldown",
    name: "Lat pulldown",
    equipment: "Machine",
    muscle: "Back",
    load_convention: "Displayed machine load",
  },
  {
    id: "row",
    name: "Barbell row",
    equipment: "Barbell",
    muscle: "Back",
    load_convention: "Total loaded plates (both sides, excluding bar)",
  },
  {
    id: "cable-row",
    name: "Seated cable row",
    equipment: "Cable",
    muscle: "Back",
    load_convention: "Displayed machine load",
  },
  {
    id: "reverse-fly",
    name: "Reverse Fly",
    equipment: "Machine",
    muscle: "Shoulders",
    load_convention: "Displayed machine load",
  },
  {
    id: "squat",
    name: "Barbell squat",
    equipment: "Barbell",
    muscle: "Quads",
    load_convention: "Total loaded plates (both sides, excluding bar)",
  },
  {
    id: "leg-press",
    name: "Leg press",
    equipment: "Machine",
    muscle: "Quads",
    load_convention: "Total loaded plates",
  },
  {
    id: "shoulder-press",
    name: "Dumbbell shoulder press",
    equipment: "Dumbbells",
    muscle: "Shoulders",
    load_convention: "Weight per dumbbell",
  },
  {
    id: "bench",
    name: "Barbell bench press",
    equipment: "Barbell",
    muscle: "Chest",
    load_convention: "Total loaded plates (both sides, excluding bar)",
  },
  {
    id: "incline",
    name: "Incline dumbbell press",
    equipment: "Dumbbells",
    muscle: "Chest",
    load_convention: "Weight per dumbbell",
  },
  {
    id: "dumbbell",
    name: "Flat dumbbell press",
    equipment: "Dumbbells",
    muscle: "Chest",
    load_convention: "Weight per dumbbell",
  },
  {
    id: "machine",
    name: "Machine chest press",
    equipment: "Machine",
    muscle: "Chest",
    load_convention: "Displayed machine load",
  },
  {
    id: "fly",
    name: "Pec Deck",
    equipment: "Machine",
    muscle: "Chest",
    load_convention: "Displayed machine load",
  },
  {
    id: "cable",
    name: "Cable chest fly",
    equipment: "Cable",
    muscle: "Chest",
    load_convention: "Weight per side",
  },
];
const exerciseIndex = new Map(exercises.map((e) => [e.id, e]));
export const exerciseById = (id: string) => exerciseIndex.get(id);
export const starter = {
  id: "starter-chest",
  name: "Workout A: Chest",
  exercises: [
    { exerciseId: "bench", sets: 3, minReps: 8, maxReps: 12 },
    { exerciseId: "incline", sets: 3, minReps: 8, maxReps: 12 },
    { exerciseId: "fly", sets: 3, minReps: 12, maxReps: 15 },
  ],
};
