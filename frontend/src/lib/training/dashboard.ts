import type { ProgressPoint } from './progress';

export type CardioRange = 'week' | 'month' | 'year';

const CARDIO_RANGE_DAYS: Record<CardioRange, number> = {
  week: 7,
  month: 30,
  year: 365,
};

type CardioSession = {
  date: string;
  origin: string;
  cardio?: readonly { duration_seconds: number }[];
};

const utcDay = (date: string) => new Date(`${date}T12:00:00Z`);

const shiftUtcDay = (date: Date, days: number) => {
  const shifted = new Date(date);
  shifted.setUTCDate(shifted.getUTCDate() + days);
  return shifted;
};

export function cardioSummary(sessions: readonly CardioSession[], referenceDay: string, range: CardioRange) {
  const days = CARDIO_RANGE_DAYS[range];
  const end = utcDay(referenceDay);
  const start = shiftUtcDay(end, 1 - days);
  const previousEnd = shiftUtcDay(start, -1);
  const previousStart = shiftUtcDay(previousEnd, 1 - days);
  const points = Array.from({ length: 12 }, () => 0);
  let currentSeconds = 0;
  let previousSeconds = 0;

  for (const session of sessions) {
    if (session.origin !== 'real' || !session.cardio?.length) continue;
    const sessionDay = utcDay(session.date);
    const seconds = session.cardio.reduce((total, entry) => total + entry.duration_seconds, 0);
    if (sessionDay >= start && sessionDay <= end) {
      currentSeconds += seconds;
      const elapsedDays = Math.floor((sessionDay.getTime() - start.getTime()) / 86_400_000);
      const bucket = Math.min(11, Math.floor(elapsedDays * 12 / days));
      points[bucket] += seconds / 60;
    } else if (sessionDay >= previousStart && sessionDay <= previousEnd) {
      previousSeconds += seconds;
    }
  }

  return {
    totalMinutes: Math.round(currentSeconds / 60),
    previousMinutes: Math.round(previousSeconds / 60),
    deltaPercent: previousSeconds > 0
      ? Number((((currentSeconds - previousSeconds) / previousSeconds) * 100).toFixed(1))
      : null,
    points,
  };
}

export function weekActivity(sessions: readonly { date: string; origin: string }[], referenceDay: string) {
  const anchor = new Date(`${referenceDay}T12:00:00Z`);
  const monday = new Date(anchor);
  monday.setUTCDate(anchor.getUTCDate() - (anchor.getUTCDay() + 6) % 7);
  const sunday = new Date(monday);
  sunday.setUTCDate(monday.getUTCDate() + 6);
  const start = monday.toISOString().slice(0, 10);
  const end = sunday.toISOString().slice(0, 10);
  const workouts = sessions.filter(session => session.origin === 'real'
    && session.date >= start && session.date <= end && session.date <= referenceDay);
  const countsByDate = new Map<string, number>();
  for (const session of workouts) countsByDate.set(session.date, (countsByDate.get(session.date) ?? 0) + 1);
  const days = Array.from({ length: 7 }, (_, index) => {
    const date = new Date(monday);
    date.setUTCDate(monday.getUTCDate() + index);
    const key = date.toISOString().slice(0, 10);
    return { date: key, workouts: countsByDate.get(key) ?? 0 };
  });
  return { start, end, workouts: workouts.length, days };
}

export function measurementSummary(points: readonly ProgressPoint[], referenceDay: string) {
  const recorded = points.filter(point => point.date <= referenceDay)
    .sort((a, b) => a.date.localeCompare(b.date));
  const latest = recorded.at(-1);
  if (!latest) return null;
  const previous = recorded.at(-2);
  return {
    date: latest.date,
    value: latest.value,
    change: previous ? { value: Number((latest.value - previous.value).toFixed(2)), since: previous.date } : null,
  };
}
