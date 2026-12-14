import { TRACKER_LIMITS as LIMITS } from "../../generated/tracker-contract";
import { changeEquipment, equipmentOf, equipmentLabels, isEquipment } from "../../lib/training/equipment";
import type { DraftExercise } from '../../lib/training/types';

interface Props {
  exercise: DraftExercise;
  onChange: (update: (exercise: DraftExercise) => DraftExercise) => void;
  onSetCount: (count: number) => void;
}

export function PlannedExerciseFields({ exercise, onChange, onSetCount }: Props) {
  function updateNumber(field: 'loadStepKg' | 'restSeconds', value: string) {
    onChange(current => {
      const updated = { ...current };
      if (value === '') delete updated[field];
      else updated[field] = Number(value);
      return updated;
    });
  }

  return <>
    <details className="tl-equipment-settings">
      <summary>{equipmentLabels[equipmentOf(exercise)]}</summary>
      <label>Equipment<select aria-label={`Equipment for ${exercise.name}`} value={equipmentOf(exercise)}
        onChange={event => { const equipment = event.target.value; if (isEquipment(equipment)) onChange(current => changeEquipment(current, equipment)); }}>
        {Object.entries(equipmentLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      </select></label>
      <label>Load recorded<select aria-label={`Load recorded for ${exercise.name}`} value={exercise.load_convention}
        onChange={event => onChange(current => { const updated = { ...current, load_convention: event.target.value }; delete updated.nextTargets; delete updated.loadReference; return updated; })}>
        {[...new Set([exercise.load_convention, "Not specified", "Weight per dumbbell", "Displayed cable stack load", "Displayed machine load", "Total loaded plates (both sides)", "Plates per side", "Total loaded plates (both sides, excluding bar)"])].map(value => <option key={value}>{value}</option>)}
      </select></label>
    </details>
    <div className="tl-routine-settings">
      <label>Load increment (kg)
        <input type="number" min="0.01" max={LIMITS.loadStep} step="any" value={exercise.loadStepKg ?? ''}
          aria-label={`Load increment for ${exercise.name}`}
          onChange={event => updateNumber('loadStepKg', event.target.value)} />
      </label>
      <label>Number of sets
        <select aria-label={`${exercise.name} number of sets`} value={exercise.sets.length}
          onChange={event => onSetCount(Number(event.target.value))}>
          {Array.from({ length: 20 }, (_, i) => <option key={i} value={i + 1}>{i + 1}</option>)}
        </select>
      </label>
      <label className="tl-rest-setting">Rest (seconds)
        <input type="number" inputMode="numeric" min="1" step="1"
          aria-label={`Rest in seconds for ${exercise.name}`} value={exercise.restSeconds ?? ''}
          onChange={event => updateNumber('restSeconds', event.target.value)} />
      </label>
    </div>
    <div className="tl-entry-meta">
      <label>Target reps (min)
        <input aria-label={`${exercise.name} target min reps`} type="number" min="1" max="100" required
          value={exercise.minReps ?? 8} onChange={event => {
            const value = event.target.value;
            onChange(current => ({ ...current, minReps: value, nextTargets: undefined }));
          }} />
      </label>
      <label>Target reps (max)
        <input aria-label={`${exercise.name} target max reps`} type="number" min={exercise.minReps || 1}
          max="100" required value={exercise.maxReps ?? 12} onChange={event => {
            const value = event.target.value;
            onChange(current => ({ ...current, maxReps: value, nextTargets: undefined }));
          }} />
      </label>
    </div>
  </>;
}
