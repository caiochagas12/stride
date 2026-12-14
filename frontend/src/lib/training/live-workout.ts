import type { DraftSet } from "./types";

export function canCompleteSet(set: DraftSet): boolean {
  const load = Number(set.load_kg), reps = Number(set.reps), rir = Number(set.rir);
  return set.load_kg.trim() !== "" && Number.isFinite(load) && load >= 0 && load < 10000
    && set.reps.trim() !== "" && Number.isSafeInteger(reps) && reps > 0
    && (set.rir.trim() === "" || (Number.isFinite(rir) && rir >= 0 && rir <= 15));
}

export function setDefaultsFromPrevious(set: DraftSet, previous?: DraftSet): DraftSet {
  if (!previous) return set;
  const load = set.load_kg.trim() === "" ? previous.load_kg : set.load_kg;
  const reps = set.reps.trim() === "" ? previous.reps : set.reps;
  if (load === set.load_kg && reps === set.reps) return set;
  return { ...set, load_kg: load, reps };
}

export function previousSetDefaults(sets: readonly DraftSet[], index: number): DraftSet | undefined {
  for (let position = index - 1; position >= 0; position--) {
    const candidate = sets[position];
    if (candidate && canCompleteSet({ ...candidate, rir: "" })) return candidate;
  }
  return undefined;
}

export function toggleSetComplete(set: DraftSet): DraftSet {
  return set.completed ? { ...set, completed: false }
    : canCompleteSet(set) ? { ...set, completed: true } : set;
}

export function editLiveSet(set: DraftSet, key: "load_kg" | "reps" | "rir", value: string): DraftSet {
  return set[key] === value ? set : { ...set, [key]: value, completed: false };
}

export function canAdvanceExercise(sets: readonly DraftSet[]): boolean {
  return sets.length > 0 && sets.every(set => set.completed === true && canCompleteSet(set));
}

export function removeDraftSet(sets: readonly DraftSet[], index: number): DraftSet[] {
  if (sets.length <= 1 || index < 0 || index >= sets.length) return [...sets];
  return sets.filter((_, position) => position !== index);
}

export function restoreDraftSet(sets: readonly DraftSet[], index: number, removed: DraftSet): DraftSet[] {
  const restored = [...sets];
  restored.splice(Math.min(Math.max(index, 0), sets.length), 0, removed);
  return restored;
}
