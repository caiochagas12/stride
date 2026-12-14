import { ArrowRight, Dumbbell, History } from "lucide-react";
import type { Session } from "../lib/training/types";
import { Button } from "./training/Button";
import { WeeklyTrainingSummary } from "./DashboardSummary";
import { TrainingActivity } from "./progress/TrainingActivity";
import { CardioStatCard } from "./CardioStatCard";
import "./dashboard-summary.css";
import "./progress/progress.css";

type Props = {
  sessions: Session[];
  referenceDay: string;
  latestSession?: Session;
  onChooseWorkout: () => void;
  onLogWorkout: () => void;
  onOpenHistory: () => void;
};

const displayDate = (date: string, options: Intl.DateTimeFormatOptions) =>
  new Date(`${date}T12:00:00`).toLocaleDateString("en-US", options);

export function HomeDashboard({ sessions, referenceDay, latestSession, onChooseWorkout, onLogWorkout, onOpenHistory }: Props) {
  const latestSetCount = latestSession?.exercises.reduce((total, exercise) =>
    total + exercise.sets.filter(set => set.set_type !== "warmup").length, 0) ?? 0;

  return <div className="home-dashboard">
    <time className="home-date" dateTime={referenceDay}>
      {displayDate(referenceDay, { weekday: "long", month: "long", day: "numeric" })}
    </time>
    <div className="home-overview">
      <section className="home-start" aria-labelledby="home-start-title">
        <div className="home-start-copy">
          <Dumbbell size={20} aria-hidden="true" />
          <h2 id="home-start-title">Start a workout</h2>
          <p>Choose a saved routine or log a session from scratch.</p>
        </div>
        <div className="dashboard-actions">
          <Button className="tl-button lime home-primary" onClick={onChooseWorkout}>
            Choose workout <ArrowRight size={18} aria-hidden="true" />
          </Button>
          <Button className="tl-button home-secondary" onClick={onLogWorkout}>Log workout</Button>
        </div>
      </section>
      <WeeklyTrainingSummary sessions={sessions} referenceDay={referenceDay} />
    </div>
    <CardioStatCard sessions={sessions} referenceDay={referenceDay} />
    <section className="progress-dashboard" aria-label="Training activity">
      <TrainingActivity sessions={sessions} today={referenceDay} />
    </section>
    <section className="dashboard-latest" aria-labelledby="home-latest-title">
      <div className="home-section-heading">
        <h2 id="home-latest-title">Last workout</h2>
        {latestSession && <Button className="tl-button home-log-link" onClick={onOpenHistory}>
          <History size={17} aria-hidden="true" /> View log
        </Button>}
      </div>
      {latestSession ? <article>
        <div className="home-last-copy">
          <strong>{latestSession.routine}</strong>
          <span>{displayDate(latestSession.date, { month: "short", day: "numeric", year: "numeric" })}</span>
        </div>
        <div className="home-last-stats">
          <span>{latestSession.exercises.length} {latestSession.exercises.length === 1 ? "exercise" : "exercises"}</span>
          <span>{latestSetCount} {latestSetCount === 1 ? "set" : "sets"}</span>
        </div>
      </article> : <p className="home-empty">No workouts recorded yet.</p>}
    </section>
  </div>;
}
