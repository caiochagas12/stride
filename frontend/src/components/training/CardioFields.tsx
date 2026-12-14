import type { CardioDraft } from '../../lib/training/types';

interface Props {
  entries: CardioDraft[];
  onChange: (entries: CardioDraft[]) => void;
}
const fields = [
  ['duration_minutes', 'Duration (min)', true],
  ['distance_km', 'Distance (km)', false],
  ['speed_kmh', 'Speed (km/h)', false],
  ['incline_percent', 'Incline (%)', false],
] as const;

export function CardioFields({ entries, onChange }: Props) {
  const update = (index: number, field: keyof CardioDraft, value: string) =>
    onChange(entries.map((entry, i) => i === index ? { ...entry, [field]: value } : entry));
  return <section className="tl-cardio" aria-label="Cardio log">
    <h2>Cardio</h2>
    {entries.map((entry, index) => <fieldset className="tl-cardio-entry" key={index}>
      <legend>Activity {index + 1}</legend>
      <label>Activity
        <input aria-label={`Cardio ${index + 1} activity`} required maxLength={80}
          placeholder="Walking, cycling…" value={entry.modality}
          onChange={event => update(index, 'modality', event.target.value)}/>
      </label>
      {fields.map(([field, label, required]) => <label key={field}>{label}
        <input aria-label={`Cardio ${index + 1} ${label}`} type="text" inputMode="decimal"
          required={required} value={entry[field]} placeholder={required ? '' : '—'}
          onChange={event => update(index, field, event.target.value)}/>
      </label>)}
      <button type="button" className="tl-button" onClick={() => onChange(entries.filter((_, i) => i !== index))}>Remove activity {index + 1}</button>
    </fieldset>)}
    <button type="button" className="tl-button" disabled={entries.length >= 20}
      onClick={() => onChange([...entries, { modality: '', duration_minutes: '', distance_km: '', speed_kmh: '', incline_percent: '' }])}>+ Add cardio</button>
  </section>;
}
