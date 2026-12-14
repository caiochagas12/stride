import { exerciseLabel } from "../../lib/training/exercise-label";
import type { Draft } from '../../lib/training/types';
import { combineExercises, ungroupExercise } from '../../lib/training/drafts';

export function SupersetControl({ draft, exerciseId, onChange }: {
  draft: Draft; exerciseId: string; onChange: (draft: Draft) => void;
}) {
  const exercise = draft.exercises.find(entry => entry.exerciseId === exerciseId);
  if (!exercise) return null;
  const partners = draft.exercises.filter(entry => entry.exerciseId !== exerciseId
    && exercise.superset_group && entry.superset_group === exercise.superset_group);
  return <details className="tl-superset-control">
    <summary>{partners.length ? `Superset with ${partners.map(entry => exerciseLabel(entry.name)).join(' + ')}` : '+ Superset'}</summary>
    <label>Combine with
      <select aria-label={`Combine ${exercise.name} with`} value="" onChange={event => {
        if (!event.target.value) return;
        onChange(combineExercises(draft, exerciseId, event.target.value));
        event.currentTarget.closest('details')?.removeAttribute('open');
      }}>
        <option value="">Choose an exercise</option>
        {draft.exercises.filter(entry => entry.exerciseId !== exerciseId && !partners.includes(entry))
          .map(entry => <option key={entry.exerciseId} value={entry.exerciseId}>{exerciseLabel(entry.name)}</option>)}
      </select>
    </label>
    {!!partners.length && <button type="button" className="tl-button" onClick={() => onChange(ungroupExercise(draft, exerciseId))}>Remove superset</button>}
  </details>;
}
