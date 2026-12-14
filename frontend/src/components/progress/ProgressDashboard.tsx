import { TrainingActivity } from "./TrainingActivity";
import { equipmentLabels } from "../../lib/training/equipment";
import { exerciseLabel } from "../../lib/training/exercise-label";
import { useEffect, useMemo, useState } from "react";
import type { Session, Metric } from "../../lib/training/types";
import { apiRequest, errorMessage } from "../../lib/training/api";
import { loadSeries, parseMeasurements, hasKnownConvention } from "../../lib/training/progress";
import type { Measurements } from "../../lib/training/progress";
import { MonoRoundedStreamChart } from "./MonoRoundedStreamChart";
import { MeasurementForm } from "../nutrition/MeasurementForm";
import "./progress.css";

type MeasureState = { kind: "loading" } | { kind: "ready"; data: Measurements } | { kind: "error"; message: string };
export function ProgressDashboard({ sessions, referenceDay }: { sessions: Session[]; referenceDay: string }) {
  const [measurements, setMeasurements] = useState<MeasureState>({ kind: "loading" });
  const [measurementFeedback, setMeasurementFeedback] = useState<{ kind: "status" | "alert"; text: string } | null>(null);
  const [metric, setMetric] = useState<Metric>("load_kg");
  const [selected, setSelected] = useState("");
  const groups = useMemo(() => loadSeries(sessions, metric), [sessions, metric]);
  const current = groups.find(group => group.key === selected) ?? groups[0];
  const unknown = sessions.some(session => session.exercises.some(exercise => !hasKnownConvention(exercise.load_convention)));
  async function refresh() {
    setMeasurements({ kind: "loading" });
    try { setMeasurements({ kind: "ready", data: parseMeasurements(await apiRequest<unknown>("/api/measurements")) }); }
    catch (error) { setMeasurements({ kind: "error", message: errorMessage(error) }); }
  }
  useEffect(() => { void refresh(); }, []);
  const unit = metric === "load_kg" ? "kg" : metric === "reps" ? "reps" : "kg·reps";
  return <section className="progress-dashboard" aria-label="Progress charts">
    <TrainingActivity sessions={sessions} today={referenceDay}/>
    {measurements.kind === "loading" ? <p role="status">Loading measurements…</p> : measurements.kind === "error" ? <div role="alert"><p>{measurements.message}</p><button type="button" onClick={() => void refresh()}>Retry</button></div> : <div className="progress-body-grid">
      <MonoRoundedStreamChart title="Body weight" unit="kg" data={measurements.data.weight} emptyHint="No weigh-ins yet."/>
      <MonoRoundedStreamChart title="Waist" unit="cm" data={measurements.data.waist} emptyHint="No waist measurements yet."/>
    </div>}
    {measurementFeedback && <p role={measurementFeedback.kind}>{measurementFeedback.text}</p>}
    <MeasurementForm
      onSaved={async () => {
        setMeasurementFeedback({ kind: "status", text: "Measurement saved." });
        await refresh();
      }}
      onError={text => setMeasurementFeedback({ kind: "alert", text })}
    />
    <section className="progress-load" aria-label="Exercise progression">
      <div className="progress-load-controls"><label>Exercise<select value={current?.key ?? ""} onChange={event => setSelected(event.target.value)} disabled={!groups.length}>{groups.length ? groups.map(group => <option key={group.key} value={group.key}>{exerciseLabel(group.name)}{groups.filter(other => exerciseLabel(other.name) === exerciseLabel(group.name)).length > 1 ? ` · ${equipmentLabels[group.equipment]}` : ""}</option>) : <option value="">No comparable exercises</option>}</select></label>
      <label>Metric<select value={metric} onChange={event => { const next = event.target.value; if (next === "load_kg" || next === "reps" || next === "volume") setMetric(next); }}><option value="load_kg">Top weight</option><option value="reps">Total reps</option><option value="volume">Volume (kg × reps)</option></select></label></div>
      <MonoRoundedStreamChart title={metric === "load_kg" ? "Top weight" : metric === "reps" ? "Total reps" : "Training volume"} unit={unit} data={current?.points ?? []} emptyHint="No comparable workouts yet."/>
      {unknown && <details className="progress-data"><summary>Comparison limits</summary><p className="progress-note">Exercises without a load convention are excluded. Different load conventions remain separate.</p></details>}
    </section>

  </section>;
}
