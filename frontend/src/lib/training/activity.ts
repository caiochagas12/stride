import type { Session } from "./types";
import { workingSets } from "./recording";
import { weekActivity } from "./dashboard";

type ActivitySession = Omit<Session, "origin"> & { origin: string };

export function trainingHeatmap(sessions: readonly { date: string; origin: string }[], today: string) {
  const start = shiftDay(weekActivity([], today).start, -19 * 7);
  const counts = new Map<string, number>();
  for (const session of sessions) {
    if (session.origin !== "real" || session.date < start || session.date > today) continue;
    counts.set(session.date, (counts.get(session.date) ?? 0) + 1);
  }
  const days = Array.from({ length: 140 }, (_, index) => {
    const date = shiftDay(start, index);
    return { date, count: counts.get(date) ?? 0, future: date > today };
  });
  return { days, activeDays: counts.size, workouts: [...counts.values()].reduce((sum, count) => sum + count, 0) };
}

export function shiftDay(day: string, count: number): string {
  const date = new Date(`${day}T12:00:00Z`);
  date.setUTCDate(date.getUTCDate() + count);
  return date.toISOString().slice(0, 10);
}
export function weeklyVolume(sessions: readonly ActivitySession[], weekDay: string, today: string) {
  const { start, end } = weekActivity(sessions, weekDay);
  const groups = new Map<string, number>();
  let workouts = 0;
  for (const session of sessions) {
    if (session.origin !== "real" || session.date < start || session.date > end || session.date > today) continue;
    workouts++;
    for (const exercise of session.exercises) {
      const count = workingSets(exercise.sets).length;
      if (!count) continue;
      const muscle = exercise.muscle?.trim() || "Other";
      groups.set(muscle, (groups.get(muscle) ?? 0) + count);
    }
  }
  const muscles = Array.from(groups, ([muscle, sets]) => ({ muscle, sets }))
    .sort((a, b) => b.sets - a.sets || a.muscle.localeCompare(b.muscle));
  return { start, end, workouts, muscles, totalSets: muscles.reduce((sum, row) => sum + row.sets, 0) };
}
export function shiftMonth(month: string, count: number): string {
  const date = new Date(`${month}-01T12:00:00Z`);
  date.setUTCMonth(date.getUTCMonth() + count);
  return date.toISOString().slice(0, 7);
}
export function activityCalendar(sessions: readonly ActivitySession[], month: string, today: string) {
  const days = new Map<string, ActivitySession[]>();
  for (const session of sessions) {
    if (session.origin !== "real" || session.date > today) continue;
    const entries = days.get(session.date) ?? [];
    entries.push(session);
    days.set(session.date, entries);
  }
  const first = `${month}-01`, next = `${shiftMonth(month, 1)}-01`;
  const weekday = (new Date(`${first}T12:00:00Z`).getUTCDay() + 6) % 7;
  const cells: Array<{ date: string; sessions: ActivitySession[]; inMonth: boolean }> = [];
  let date = shiftDay(first, -weekday);
  while (date < next || cells.length % 7 !== 0) {
    cells.push({ date, sessions: days.get(date) ?? [], inMonth: date >= first && date < next });
    date = shiftDay(date, 1);
  }
  const monthDays = cells.filter(cell => cell.inMonth && cell.sessions.length);
  return { cells, activeDays: monthDays.length, workouts: monthDays.reduce((sum, cell) => sum + cell.sessions.length, 0) };
}
