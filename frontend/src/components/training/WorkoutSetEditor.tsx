import { Check, Plus } from 'lucide-react';
import { useRef } from 'react';
import type { DraftExercise } from '../../lib/training/types';
import { canCompleteSet, previousSetDefaults, setDefaultsFromPrevious } from '../../lib/training/live-workout';
import { setTypeLabel } from '../../lib/training/recording';
import { Button } from './Button';

interface Props {
  exercise: DraftExercise;
  isEditing: boolean;
  canUndo: boolean;
  onUpdate: (index: number, field: 'load_kg' | 'reps' | 'rir', value: string) => void;
  onComplete: (index: number) => void;
  onRemove: (index: number) => void;
  onUndo: () => void;
  onAdd: () => void;
}

export function WorkoutSetEditor({ exercise, isEditing, canUndo, onUpdate, onComplete, onRemove, onUndo, onAdd }: Props) {
  const fields = useRef<Record<string, HTMLInputElement | null>>({});
  const focus = (set: number, field: 'load_kg' | 'reps' | 'rir') => fields.current[`${set}-${field}`]?.focus();
  const advance = (event: React.KeyboardEvent<HTMLInputElement>, set: number, field: 'load_kg' | 'reps' | 'rir') => {
    if (event.key !== 'Enter') return;
    event.preventDefault();
    if (event.currentTarget.validity.valid && event.currentTarget.value !== '') focus(set, field);
  };
  const finish = (event: React.KeyboardEvent<HTMLInputElement>, set: number) => {
    if (event.key !== 'Enter') return;
    event.preventDefault();
    const current = exercise.sets[set];
    if (!canCompleteSet(current)) return;
    if (!isEditing) onComplete(set);
    focus(set + 1, 'load_kg');
  };
  return (
  <>
    <div className="tl-set-head">
      <span>SET</span>
      <span>KG</span>
      <span>REPS</span>
      <span>
        RIR <small>(Optional)</small>
      </span>
      <span />
    </div>
    {exercise.sets.map((s, si) => (
      <div className={`tl-set ${s.completed && !isEditing ? "is-completed" : ""}`} key={si}>
        <details className="tl-set-menu">
          <summary aria-label={`Options for ${exercise.name} set ${si + 1}`} title={setTypeLabel(s.set_type)}>
            {s.set_type === 'warmup' ? 'W' : s.set_type === 'drop' ? 'D' : si + 1}<span aria-hidden="true">⋮</span>
          </summary>
          <div className="tl-set-options">
          <Button type="button" className="tl-set-delete"
            disabled={exercise.sets.length <= 1}
            onClick={event => {
              event.currentTarget.closest("details")?.removeAttribute("open");
              onRemove(si);
            }}>Remove set</Button></div>
        </details>
        <input
          aria-label={`${exercise.name} set ${si + 1} weight`}
          inputMode="decimal"
          type="number"
          min="0"
          step="any"
          required
          placeholder={previousSetDefaults(exercise.sets, si)?.load_kg || "kg"}
          value={s.load_kg}
          ref={element => { fields.current[`${si}-load_kg`] = element; }}
          onChange={(e) =>
            onUpdate(si, "load_kg", e.target.value)
          }
          onKeyDown={event => advance(event, si, 'reps')}
        />
        <input
          aria-label={`${exercise.name} set ${si + 1} reps`}
          inputMode="numeric"
          type="number"
          min="1"
          step="1"
          required
          placeholder={previousSetDefaults(exercise.sets, si)?.reps || "reps"}
          value={s.reps}
          ref={element => { fields.current[`${si}-reps`] = element; }}
          onChange={(e) =>
            onUpdate(si, "reps", e.target.value)
          }
          onKeyDown={event => advance(event, si, 'rir')}
        />
        <input
          aria-label={`${exercise.name} set ${si + 1} RIR`}
          inputMode="decimal"
          type="number"
          min="0"
          max="15"
          step="any"
          placeholder="—"
          value={s.rir}
          ref={element => { fields.current[`${si}-rir`] = element; }}
          onChange={(e) =>
            onUpdate(si, "rir", e.target.value)
          }
          onKeyDown={event => finish(event, si)}
        />
        {!isEditing ? <Button
          type="button"
          className={`tl-set-complete ${s.completed ? "filled" : ""}`}
          aria-label={`${s.completed ? "Unmark" : "Complete"} ${exercise.name} set ${si + 1}`}
          aria-pressed={s.completed === true}
          disabled={!s.completed && !canCompleteSet(setDefaultsFromPrevious(s, previousSetDefaults(exercise.sets, si)))}
          title={s.completed ? "Set completed" : "Enter weight and reps; RIR is optional"}
          onClick={() => onComplete(si)}
        ><Check size={20} /></Button> : <span className="tl-set-check"><Check size={15} /></span>}


      </div>
    ))}
    {canUndo && (
      <div className="tl-set-undo" role="status">
        Set removed.
        <Button type="button" disabled={exercise.sets.length >= 20} onClick={onUndo}>Undo</Button>
      </div>
    )}
    <Button
      type="button"
      disabled={exercise.sets.length >= 20}
      className="tl-button tl-add-set"
      onClick={() => onAdd()}
    >
      <Plus size={14} />
      Add set
    </Button>
  </>
  );
}
