import type { Routine } from './types';
export interface FullPlan {
  routines: Routine[];
  schedule: Array<{ day: number; routine_id: string }>;
}
const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
export function planDifferences(before: FullPlan, after: FullPlan): string[] {
  const changes: string[] = [];
  for (const routine of before.routines) {
    const next = after.routines.find(r => r.id === routine.id);
    if (!next) { changes.push(`Remove routine ${routine.name}.`); continue; }
    if (routine.name !== next.name) changes.push(`Routine: ${routine.name} → ${next.name}.`);
    for (const e of routine.exercises) {
      const n = next.exercises.find(x => x.exerciseId === e.exerciseId);
      if (!n) { changes.push(`${routine.name}: remove ${e.name || e.exerciseId}.`); continue; }
      const details: string[] = [];
      if (e.sets !== n.sets) details.push(`sets ${e.sets} → ${n.sets}`);
      if (e.minReps !== n.minReps || e.maxReps !== n.maxReps) details.push(`reps ${e.minReps}–${e.maxReps} → ${n.minReps}–${n.maxReps}`);
      if (e.targetRirMin !== n.targetRirMin || e.targetRirMax !== n.targetRirMax) details.push(`RIR ${e.targetRirMin ?? '?'}–${e.targetRirMax ?? '?'} → ${n.targetRirMin ?? '?'}–${n.targetRirMax ?? '?'}`);
      if (e.restSeconds !== n.restSeconds) details.push(`rest ${e.restSeconds ?? '?'} s → ${n.restSeconds ?? '?'} s`);
      if (details.length) changes.push(`${next.name} · ${n.name || n.exerciseId}: ${details.join('; ')}.`);
    }
    for (const e of next.exercises) if (!routine.exercises.some(x => x.exerciseId === e.exerciseId))
      changes.push(`${next.name}: add ${e.name || e.exerciseId}, ${e.sets} × ${e.minReps}–${e.maxReps}, RIR ${e.targetRirMin ?? '?'}–${e.targetRirMax ?? '?'}, rest ${e.restSeconds ?? '?'} s. Load calibration required.`);
  }
  for (const routine of after.routines) if (!before.routines.some(r => r.id === routine.id)) {
    changes.push(`New routine ${routine.name}: ${routine.exercises.map(e => `${e.name || e.exerciseId} (${e.sets} × ${e.minReps}–${e.maxReps}, RIR ${e.targetRirMin ?? '?'}–${e.targetRirMax ?? '?'}, ${e.restSeconds ?? '?'} s)`).join('; ')}.`);
  }
  if (JSON.stringify(before.schedule) !== JSON.stringify(after.schedule)) {
    for (let day = 0; day < 7; day++) {
      const old = before.schedule.find(e => e.day === day), next = after.schedule.find(e => e.day === day);
      if (old?.routine_id !== next?.routine_id) {
        const a = old ? before.routines.find(r => r.id === old.routine_id)?.name : (before.schedule.length ? 'Rest' : 'Not recorded');
        const b = next ? after.routines.find(r => r.id === next.routine_id)?.name : 'Rest';
        changes.push(`${days[day]}: ${a} → ${b}.`);
      }
    }
  }
  return changes;
}
