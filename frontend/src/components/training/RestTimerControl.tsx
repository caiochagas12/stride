import { Timer } from 'lucide-react';
import { useRef, useState } from 'react';
import { formatRestTime, REST_DURATION_OPTIONS } from '../../lib/training/rest-timer';
import { RestWheelPicker } from './RestWheelPicker';

export function RestTimerControl({ onChange, valueSeconds }: { onChange: (seconds: number) => void; valueSeconds?: number }) {
  const details = useRef<HTMLDetailsElement>(null);
  const selectedSeconds = valueSeconds && REST_DURATION_OPTIONS.includes(valueSeconds as typeof REST_DURATION_OPTIONS[number]) ? valueSeconds : 90;
  const [open, setOpen] = useState(false);

  return <details className="tl-rest-control" ref={details} onToggle={event => setOpen(event.currentTarget.open)}>
    <summary aria-label="Choose rest time"><Timer size={18} aria-hidden="true" /> Rest: {formatRestTime(selectedSeconds)}</summary>
    {open && <div className="tl-rest-options">
      <RestWheelPicker value={selectedSeconds} onValueChange={seconds => {
        onChange(seconds);
        if (details.current) details.current.open = false;
      }} />
    </div>}
  </details>;
}
