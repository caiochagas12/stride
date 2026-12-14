import { useEffect, useState } from 'react';
import type { Session } from '../lib/training/types';
import { apiRequest, errorMessage } from '../lib/training/api';
import { parseMeasurements, type Measurements } from '../lib/training/progress';
import { measurementSummary, weekActivity } from '../lib/training/dashboard';
import './dashboard-summary.css';

interface Props {
  sessions: Session[];
  referenceDay: string;
}
type MeasurementState = { kind: 'loading' } | { kind: 'ready'; data: Measurements } | { kind: 'error'; message: string };
const dateDay = (date: string) => new Date(`${date}T12:00:00Z`);
const day = (date: string) => dateDay(date).toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
const value = (number: number) => number.toLocaleString('en-US', { maximumFractionDigits: 2 });

function MeasurementCard({ title, unit, summary }: { title: string; unit: string; summary: ReturnType<typeof measurementSummary> }) {
  return <article className="dashboard-card" aria-label={title}>
    <h2>{title}</h2>
    {summary ? <>
      <strong>{value(summary.value)} <small>{unit}</small></strong>
      <time dateTime={summary.date}>{day(summary.date)}</time>
      {summary.change && <p>{summary.change.value > 0 ? '+' : ''}{value(summary.change.value)} {unit} since {day(summary.change.since)}</p>}
    </> : <p className="dashboard-empty">No measurement</p>}
  </article>;
}

export function DashboardSummary({ sessions, referenceDay }: Props) {
  const [measurements, setMeasurements] = useState<MeasurementState>({ kind: 'loading' });
  const [request, setRequest] = useState(0);
  useEffect(() => {
    let active = true;
    setMeasurements({ kind: 'loading' });
    apiRequest<unknown>('/api/measurements').then(response => {
      const data = parseMeasurements(response);
      if (active) setMeasurements({ kind: 'ready', data });
    }).catch(error => { if (active) setMeasurements({ kind: 'error', message: errorMessage(error) }); });
    return () => { active = false; };
  }, [request]);
  return <section className="dashboard-summary" aria-label="Training summary">
    <WeeklyTrainingSummary sessions={sessions} referenceDay={referenceDay} />
    {measurements.kind === 'loading' ? <p className="dashboard-measure-state" role="status">Loading measurements…</p>
      : measurements.kind === 'error' ? <div className="dashboard-measure-state" role="alert">
        <p>Measurements unavailable.</p>
        <button type="button" className="tl-button" onClick={() => setRequest(current => current + 1)}>Retry measurements</button>
      </div> : <>
        <MeasurementCard title="Body weight" unit="kg" summary={measurementSummary(measurements.data.weight, referenceDay)}/>
        <MeasurementCard title="Waist" unit="cm" summary={measurementSummary(measurements.data.waist, referenceDay)}/>
      </>}
  </section>;
}

export function WeeklyTrainingSummary({ sessions, referenceDay }: Props) {
  const week = weekActivity(sessions, referenceDay);
  return (
    <article className="dashboard-card dashboard-week" aria-label="This week">
      <div className="dashboard-week-heading">
        <div>
          <h2>This week</h2>
          <p>{day(week.start)} – {day(week.end)}</p>
        </div>
        <strong>{week.days.filter(day => day.workouts > 0).length} <small>training days</small></strong>
      </div>
      <div className="dashboard-week-days" role="list" aria-label="Recorded workouts by day">
        {week.days.map(({ date, workouts }) => {
          const parsed = dateDay(date);
          const weekday = parsed.toLocaleDateString('en-US', { weekday: 'long' });
          return <time className="dashboard-week-day" role="listitem" key={date} dateTime={date}
            aria-label={`${weekday}, ${workouts} ${workouts === 1 ? 'workout' : 'workouts'} recorded`}
            aria-current={date === referenceDay ? 'date' : undefined}>
            <span aria-hidden="true">{parsed.toLocaleDateString('en-US', { weekday: 'short' })}</span>
            <span className="dashboard-week-mark" data-active={workouts > 0 || undefined} aria-hidden="true" />
          </time>;
        })}
      </div>
    </article>
  );
}
