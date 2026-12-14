import type { CardioDraft, Session, LoggedSet } from './types';

export const isSetType = (value: unknown): value is NonNullable<LoggedSet['set_type']> =>
  value === 'working' || value === 'warmup' || value === 'drop';
export function setTypeLabel(value: NonNullable<LoggedSet['set_type']> = 'working'): string {
  return { working: 'Working set', warmup: 'Warm-up', drop: 'Drop set' }[value];
}
export function workingSets<T extends { set_type?: string }>(sets: readonly T[]): T[] {
  return sets.filter(set => set.set_type !== 'warmup');
}
export function techniqueContext(exercise: { sets: readonly Pick<LoggedSet, 'set_type'>[]; superset_group?: string }): string {
  const kinds = workingSets(exercise.sets).map(set => set.set_type ?? 'working');
  return exercise.superset_group || kinds.includes('drop')
    ? JSON.stringify([exercise.superset_group ?? '', kinds]) : '';
}
export function validateSupersetGroups(exercises: readonly { superset_group?: string }[]): void {
  const groups = new Map<string, number>();
  for (const exercise of exercises) {
    const group = exercise.superset_group;
    if (group === undefined) continue;
    if (typeof group !== 'string' || !group.trim() || group.length > 12)
      throw Error('Use a superset group name of 1–12 characters.');
    groups.set(group, (groups.get(group) ?? 0) + 1);
  }
  if ([...groups.values()].some(count => count < 2)) throw Error('Each superset group needs at least two exercises.');
}
function numeric(value: string): number {
  if (!value.trim()) throw Error('Enter the cardio duration.');
  return Number(value.trim().replace(',', '.'));
}
export function isCardioDraft(value: unknown): value is CardioDraft {
  if (!value || typeof value !== 'object') return false;
  return ['modality', 'duration_minutes', 'distance_km', 'speed_kmh', 'incline_percent']
    .every(key => key in value && typeof Reflect.get(value, key) === 'string');
}
export function validateCardio(value: unknown): NonNullable<Session['cardio']> {
  if (!Array.isArray(value) || value.length > 20) throw Error('Log up to 20 cardio entries.');
  return value.map((entry: unknown) => {
    if (!entry || typeof entry !== 'object' || !('modality' in entry)
      || typeof entry.modality !== 'string' || !entry.modality.trim() || entry.modality.length > 80
      || !('duration_seconds' in entry) || typeof entry.duration_seconds !== 'number'
      || !Number.isInteger(entry.duration_seconds) || entry.duration_seconds < 1 || entry.duration_seconds > 86400)
      throw Error('Cardio needs a modality and duration from 1 second to 24 hours.');
    const result: NonNullable<Session['cardio']>[number] = { modality: entry.modality.trim(), duration_seconds: entry.duration_seconds };
    for (const [key, maximum] of [['distance_km', 1000], ['speed_kmh', 200], ['incline_percent', 100]] as const) {
      if (!(key in entry)) continue;
      const field = Reflect.get(entry, key);
      if (typeof field !== 'number' || !Number.isFinite(field) || field < 0 || field > maximum)
        throw Error(`Enter a valid cardio ${key.replaceAll('_', ' ')}.`);
      result[key] = field;
    }
    return result;
  });
}
export function cardioPayload(entries: readonly CardioDraft[]): NonNullable<Session['cardio']> {
  return validateCardio(entries.map(entry => {
    const seconds = numeric(entry.duration_minutes) * 60;
    const result: Record<string, unknown> = { modality: entry.modality, duration_seconds: Math.round(seconds) };
    if (!Number.isFinite(seconds) || Math.abs(seconds - Math.round(seconds)) > 1e-8)
      throw Error('Cardio duration must resolve to whole seconds.');
    for (const key of ['distance_km', 'speed_kmh', 'incline_percent'] as const) {
      if (entry[key].trim()) result[key] = numeric(entry[key]);
    }
    return result;
  }));
}
export function cardioDraft(entries: NonNullable<Session['cardio']>): CardioDraft[] {
  return entries.map(entry => ({ modality: entry.modality, duration_minutes: String(entry.duration_seconds / 60),
    distance_km: entry.distance_km === undefined ? '' : String(entry.distance_km),
    speed_kmh: entry.speed_kmh === undefined ? '' : String(entry.speed_kmh),
    incline_percent: entry.incline_percent === undefined ? '' : String(entry.incline_percent) }));
}
