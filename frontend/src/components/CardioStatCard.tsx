import { motion, useSpring } from 'framer-motion';
import { useEffect, useId, useState } from 'react';
import type { Session } from '../lib/training/types';
import { cardioSummary, type CardioRange } from '../lib/training/dashboard';

const RANGES: Array<{ id: CardioRange; label: string }> = [
  { id: 'week', label: 'Week' },
  { id: 'month', label: 'Month' },
  { id: 'year', label: 'Year' },
];

const chartPath = (points: readonly number[], width: number, height: number) => {
  const maximum = Math.max(1, ...points);
  const xy = points.map((point, index) => [
    4 + index / (points.length - 1) * (width - 8),
    8 + (1 - point / maximum) * (height - 16),
  ]);
  let path = `M${xy[0][0]} ${xy[0][1]}`;
  for (let index = 0; index < xy.length - 1; index += 1) {
    const previous = xy[index - 1] ?? xy[index];
    const current = xy[index];
    const next = xy[index + 1];
    const following = xy[index + 2] ?? next;
    path += ` C${current[0] + (next[0] - previous[0]) / 6} ${current[1] + (next[1] - previous[1]) / 6}`;
    path += ` ${next[0] - (following[0] - current[0]) / 6} ${next[1] - (following[1] - current[1]) / 6}`;
    path += ` ${next[0]} ${next[1]}`;
  }
  return { line: path, area: `${path} L${xy.at(-1)![0]} ${height} L${xy[0][0]} ${height} Z`, last: xy.at(-1)! };
};

export function CardioStatCard({ sessions, referenceDay }: { sessions: Session[]; referenceDay: string }) {
  const [range, setRange] = useState<CardioRange>('week');
  const summary = cardioSummary(sessions, referenceDay, range);
  const animatedMinutes = useSpring(0, { stiffness: 160, damping: 22 });
  const [displayMinutes, setDisplayMinutes] = useState(0);
  const gradientId = `cardio-area-${useId().replaceAll(':', '')}`;
  const chart = chartPath(summary.points, 304, 96);

  useEffect(() => {
    const unsubscribe = animatedMinutes.on('change', value => setDisplayMinutes(Math.max(0, Math.round(value))));
    animatedMinutes.set(summary.totalMinutes);
    return unsubscribe;
  }, [animatedMinutes, summary.totalMinutes]);

  const change = summary.deltaPercent;
  const changeLabel = change === null ? 'No prior cardio' : `${change > 0 ? '+' : ''}${change}%`;

  return <section className="cardio-stat-card" aria-labelledby="cardio-stat-title">
    <header className="cardio-stat-heading">
      <div>
        <h2 id="cardio-stat-title">Cardio</h2>
        <p><strong>{displayMinutes}</strong> min</p>
      </div>
      <span className="cardio-stat-delta" data-direction={change === null ? 'neutral' : change >= 0 ? 'up' : 'down'}>
        {changeLabel}
      </span>
    </header>
    <svg className="cardio-stat-chart" viewBox="0 0 304 96" aria-hidden="true">
      <defs>
        <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="var(--accent)" stopOpacity=".3" />
          <stop offset="1" stopColor="var(--accent)" stopOpacity="0" />
        </linearGradient>
      </defs>
      <motion.path fill={`url(#${gradientId})`} initial={false} animate={{ d: chart.area }} transition={{ type: 'spring', stiffness: 200, damping: 17 }} />
      <motion.path fill="none" stroke="var(--accent)" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"
        initial={false} animate={{ d: chart.line }} transition={{ type: 'spring', stiffness: 200, damping: 17 }} />
      <motion.circle r="4.5" fill="var(--accent)" initial={false} animate={{ cx: chart.last[0], cy: chart.last[1] }}
        transition={{ type: 'spring', stiffness: 200, damping: 17 }} />
    </svg>
    <div className="cardio-stat-ranges" aria-label="Cardio period">
      {RANGES.map(option => <button type="button" key={option.id} aria-pressed={range === option.id} onClick={() => setRange(option.id)}>
        {range === option.id && <motion.span className="cardio-stat-pill" layoutId="cardio-stat-pill"
          transition={{ type: 'spring', stiffness: 380, damping: 30 }} />}
        <span>{option.label}</span>
      </button>)}
    </div>
  </section>;
}
