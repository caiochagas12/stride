import { MonoActivityHeatmap } from "./MonoActivityHeatmap";
import { useMemo, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import type { Session } from "../../lib/training/types";
import { shiftDay, weeklyVolume } from "../../lib/training/activity";

const dayLabel = (day: string) => new Date(`${day}T12:00:00Z`).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
export function TrainingActivity({ sessions, today }: { sessions: Session[]; today: string }) {
  const [weekOffset, setWeekOffset] = useState(0);
  const volume = useMemo(() => weeklyVolume(sessions, shiftDay(today, weekOffset * 7), today), [sessions, today, weekOffset]);
  const maximum = Math.max(1, ...volume.muscles.map(row => row.sets));
  return <div className="training-activity">
    <section className="activity-panel" aria-label="Weekly muscle volume">
      <header className="activity-heading"><h2>Weekly volume</h2><nav aria-label="Volume week">
        <button type="button" aria-label="Previous week" onClick={() => setWeekOffset(value => value - 1)}><ChevronLeft size={18}/></button>
        <span>{dayLabel(volume.start)} – {dayLabel(volume.end)}</span>
        <button type="button" aria-label="Next week" disabled={weekOffset === 0} onClick={() => setWeekOffset(value => Math.min(0, value + 1))}><ChevronRight size={18}/></button>
      </nav></header>
      <p className="activity-total"><strong>{volume.totalSets}</strong> working sets <span>· {volume.workouts} workouts</span></p>
      {volume.muscles.length ? <ul className="muscle-volume-list">{volume.muscles.map(row => <li key={row.muscle}>
        <span>{row.muscle === "Other" ? "Unclassified" : row.muscle}</span><strong>{row.sets}</strong>
        <meter min={0} max={maximum} value={row.sets} aria-label={`${row.muscle}: ${row.sets} working sets`}/>
      </li>)}</ul> : <p className="progress-empty">No workouts logged this week.</p>}
      <small className="activity-note">Primary muscle only · Warm-ups excluded</small>
    </section>
    <MonoActivityHeatmap sessions={sessions} today={today} />
  </div>;
}
