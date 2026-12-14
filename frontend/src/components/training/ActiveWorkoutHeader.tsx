import { X } from 'lucide-react';
import { Button } from './Button';

export function ActiveWorkoutHeader({ routine, completedSets, totalSets, busy, onExit }: {
  routine: string;
  completedSets: number;
  totalSets: number;
  busy: boolean;
  onExit: () => void;
}) {
  return <header className="tl-active-workout-header">
    <Button
      type="button"
      className="tl-active-workout-exit"
      disabled={busy}
      onClick={onExit}
      aria-label="Save workout for later and exit"
      title="Save workout for later and exit"
    >
      <X size={20} aria-hidden="true" />
    </Button>
    <div className="tl-active-workout-title">
      <strong>{routine}</strong>
      <span>{completedSets} of {totalSets} sets</span>
    </div>
    <Button
      type="submit"
      form="active-workout-form"
      className="tl-active-workout-finish"
      disabled={busy || totalSets === 0}
    >
      {busy ? 'Saving…' : 'Finish'}
    </Button>
  </header>;
}
