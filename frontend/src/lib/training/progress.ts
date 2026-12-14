import { exerciseLabel } from "./exercise-label";
import { equipmentOf, type Equipment } from "./equipment";
import { techniqueContext, workingSets } from "./recording";
import type { Session, Metric, LoggedSet } from "./types";

export interface ProgressPoint { id: string; date: string; value: number; detail?: string }
export interface LoadSeries { key: string; name: string; convention: string; equipment: Equipment; points: ProgressPoint[] }
const normalize = (value: string) => value.trim().replace(/\s+/g, " ").toLocaleLowerCase();
const conventionAliases: Record<string, string> = {
  "não informada": "Not specified",
  "não informado": "Not specified",
  "por halter": "Weight per dumbbell",
  "weight per dumbbell": "Weight per dumbbell",
  "anilhas por lado": "Plates per side",
  "plates per side": "Plates per side",
  "por lado": "Plates per side",
  "weight per side": "Plates per side",
  "indicada na máquina": "Displayed machine load",
  "displayed machine load": "Displayed machine load",
  "carga indicada na torre do cabo": "Displayed cable stack load",
  "total de anilhas dos dois lados": "Total loaded plates (both sides)",
  "total loaded plates (both sides)": "Total loaded plates (both sides)",
  "total dos dois lados": "Total weight (both sides)",
  "por halter; por braço, sem valores d/e separados": "Weight per dumbbell",
  "weight per dumbbell; per arm, sides not recorded separately": "Weight per dumbbell",
};
export function englishConvention(value: string): string {
  return conventionAliases[normalize(value)] ?? value.trim();
}
export function hasKnownConvention(value: string): boolean {
  return !["", "não informada", "não informado", "unknown", "not specified", "not informed"].includes(normalize(value));
}
export function loadSeries(sessions: Session[], metric: Metric = "load_kg"): LoadSeries[] {
  const groups = new Map<string, { name: string; convention: string; equipment: Equipment; sessions: Map<string, { date: string; sets: LoggedSet[] }> }>();
  for (const session of sessions) {
    if (session.origin !== "real") continue;
    for (const exercise of session.exercises) {
      if (!hasKnownConvention(exercise.load_convention)) continue;
      const sets = workingSets(exercise.sets);
      if (!sets.length) continue;
      const context = techniqueContext(exercise);
      const baseConvention = englishConvention(exercise.load_convention);
      const techniqueLabels = [exercise.superset_group ? `Superset ${exercise.superset_group}` : "", sets.some(set => set.set_type === "drop") ? "Drop sets" : ""].filter(Boolean);
      const convention = baseConvention + (techniqueLabels.length ? `, ${techniqueLabels.join(", ")}` : "");
      const key = JSON.stringify([normalize(exerciseLabel(exercise.name)), normalize(baseConvention), equipmentOf(exercise), ...(context ? [context] : [])]);
      let group = groups.get(key);
      if (!group) { group = { name: exercise.name, convention, equipment: equipmentOf(exercise), sessions: new Map() }; groups.set(key, group); }
      const existing = group.sessions.get(session.id);
      if (existing) existing.sets.push(...sets);
      else group.sessions.set(session.id, { date: session.date, sets: [...sets] });
    }
  }
  return Array.from(groups, ([key, group]) => ({ key, name: group.name, convention: group.convention, equipment: group.equipment,
    points: Array.from(group.sessions, ([id, entry]) => ({ id, date: entry.date,
      value: metric === "load_kg" ? Math.max(...entry.sets.map(s => s.load_kg)) : entry.sets.reduce((sum, s) => sum + (metric === "reps" ? s.reps : s.load_kg * s.reps), 0),
      detail: entry.sets.map(s => `${s.load_kg} kg × ${s.reps}${s.rir === null ? ", RIR not recorded" : `, RIR ${s.rir}`}`).join(" / "),
    })).filter(point => Number.isFinite(point.value)).sort((a, b) => a.date.localeCompare(b.date) || a.id.localeCompare(b.id)),
  })).sort((a, b) => a.name.localeCompare(b.name));
}
export interface Measurements { weight: ProgressPoint[]; waist: ProgressPoint[] }
export function parseMeasurements(value: unknown): Measurements {
  if (!value || typeof value !== "object" || !("weight" in value) || !("waist" in value)) throw Error("Invalid measurement response.");
  const parse = (rows: unknown): ProgressPoint[] => {
    if (!Array.isArray(rows)) throw Error("Invalid measurement response.");
    return rows.map((row: unknown, index) => {
      if (!row || typeof row !== "object" || !("date" in row) || !("value" in row) || typeof row.date !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(row.date) || !Number.isFinite(Date.parse(row.date)) || typeof row.value !== "number" || !Number.isFinite(row.value) || row.value <= 0) throw Error("Invalid measurement received.");
      return { id: `${row.date}-${index}`, date: row.date, value: row.value };
    }).sort((a, b) => a.date.localeCompare(b.date));
  };
  return { weight: parse(value.weight), waist: parse(value.waist) };
}
