
import { useMemo, useState } from "react";
import { trainingHeatmap } from "../../lib/training/activity";
import type { Session } from "../../lib/training/types";
import "./mono-activity.css";

export function MonoActivityHeatmap({ sessions, today }: { sessions: Session[]; today: string }) {
  const { days, activeDays, workouts } = useMemo(() => trainingHeatmap(sessions, today), [sessions, today]);
  const [selected, setSelected] = useState<string | null>(null);
  const detail = days.find(day => day.date === selected);
  return <section className="activity-panel mono-activity" aria-label="Training calendar">
    <div className="mono-activity-summary"><span><strong>{activeDays}</strong><span> training days</span></span><span>20 weeks</span></div>
    <div className="mono-activity-scroll">
      <div className="mono-activity-months" aria-hidden="true">{Array.from({ length: 5 }, (_, index) => {
        const date = days[Math.floor(index * 19 / 4) * 7].date;
        return <span key={date}>{new Date(`${date}T12:00:00Z`).toLocaleDateString("en-US", { month: "short", timeZone: "UTC" })}</span>;
      })}</div>
      <div className="mono-activity-grid" aria-label="Daily workout activity">{days.map(day =>
        <button key={day.date} type="button" disabled={day.future}
          data-level={Math.min(day.count, 4)} data-future={day.future || undefined} aria-pressed={selected === day.date}
          aria-label={`${day.date}: ${day.count} workouts${day.future ? ", future date" : ""}`}
          title={`${day.date}: ${day.count} workouts`}
          onClick={() => setSelected(day.date)} onFocus={() => setSelected(day.date)} onPointerEnter={() => setSelected(day.date)} />
      )}</div>
    </div>
    <p className="mono-activity-detail" aria-live="polite">{detail ? `${detail.date} · ${detail.count} ${detail.count === 1 ? "workout" : "workouts"}` : `${workouts} workouts recorded`}</p>

  </section>;
}
