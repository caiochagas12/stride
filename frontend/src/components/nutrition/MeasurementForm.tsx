import { useEffect, useId, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { apiRequest, errorMessage } from '../../lib/training/api';
import { parseMeasurementResult } from '../../lib/training/body-measurement';
import type { BodyMeasurement, MeasurementResult } from '../../lib/training/body-measurement';

const today = () => {
  const parts = new Intl.DateTimeFormat('en', { timeZone: 'America/Recife', year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(new Date());
  return ['year', 'month', 'day'].map(type => parts.find(part => part.type === type)?.value ?? '').join('-');
};
type Confirmation = { entry: BodyMeasurement; result: Extract<MeasurementResult, { status: 'confirmation_required' }> };

export function MeasurementForm({ onSaved, onError }: { onSaved: () => Promise<void>; onError: (message: string) => void }) {
  const [kind, setKind] = useState<'weight' | 'waist'>('weight');
  const [busy, setBusy] = useState(false);
  const [confirmation, setConfirmation] = useState<Confirmation | null>(null);
  const form = useRef<HTMLFormElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    if (confirmation && !dialog.current?.open) dialog.current?.showModal();
    if (!confirmation) dialog.current?.close();
  }, [confirmation]);
  async function save(entry: BodyMeasurement, approval?: Confirmation['result']) {
    setBusy(true);
    try {
      const result = parseMeasurementResult(await apiRequest<unknown>('/api/nutrition/measurement', {
        ...entry, ...(approval ? { confirmed: true, expected: approval.token } : {}),
      }));
      if (result.status === 'confirmation_required') { setConfirmation({ entry, result }); return; }
      setConfirmation(null);
      form.current?.reset(); setKind('weight');
      const details = form.current?.closest('details');
      if (details) details.open = false;
      await onSaved();
    } catch (error) {
      setConfirmation(null);
      onError(errorMessage(error));
    } finally { setBusy(false); }
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const value = Number(String(data.get('value')).replace(',', '.'));
    if (!Number.isFinite(value) || value <= 0) { onError('Informe um valor numérico válido.'); return; }
    void save({ kind, date: String(data.get('date')), value, protocol: '',
      ...(kind === 'waist' ? { location: 'umbigo' } : {}) });
  }
  const unit = confirmation?.entry.kind === 'waist' ? 'cm' : 'kg';
  return <>
    <details className="progress-add-measure"><summary>Registrar peso ou cintura</summary>
      <form ref={form} className="progress-measure-form" onSubmit={submit}>
        <label>Medição<select value={kind} disabled={busy} onChange={event => {
          if (event.target.value === 'weight' || event.target.value === 'waist') setKind(event.target.value);
        }}><option value="weight">Peso</option><option value="waist">Cintura</option></select></label>
        <label>Data<input type="date" name="date" required defaultValue={today()} disabled={busy}/></label>
        <label>Valor ({kind === 'weight' ? 'kg' : 'cm, no umbigo'})<input key={kind} required name="value" inputMode="decimal" disabled={busy}/></label>
        <button disabled={busy}>{busy ? 'Salvando…' : 'Salvar medição'}</button>
      </form>
    </details>
    <dialog ref={dialog} className="nutrition-confirm" aria-labelledby={titleId} onCancel={event => { if (busy) event.preventDefault(); else setConfirmation(null); }}>
      <h2 id={titleId}>Confirmar medição</h2>
      {confirmation && <>
        {confirmation.result.changed && <p>O registro mudou enquanto você conferia. Veja o valor atualizado antes de confirmar.</p>}
        {confirmation.result.current !== null ? <p>Você já registrou {confirmation.entry.kind === 'weight' ? 'peso' : 'cintura'} em {new Date(confirmation.entry.date + 'T12:00:00').toLocaleDateString('pt-BR')}: <strong>{confirmation.result.current.toLocaleString('pt-BR')} {unit}</strong>. Deseja alterar para <strong>{confirmation.entry.value.toLocaleString('pt-BR')} {unit}</strong>?</p>
          : <p>Confirma o registro de <strong>{confirmation.entry.value.toLocaleString('pt-BR')} {unit}</strong> em {new Date(confirmation.entry.date + 'T12:00:00').toLocaleDateString('pt-BR')}?</p>}
        {confirmation.result.suspect && <p>A diferença para uma medição próxima é grande. Confira o valor e a unidade antes de continuar.</p>}
        <div><button type="button" disabled={busy} onClick={() => setConfirmation(null)}>{confirmation.result.current === null ? 'Voltar' : 'Manter valor atual'}</button>
          <button type="button" disabled={busy} onClick={() => void save(confirmation.entry, confirmation.result)}>{busy ? 'Salvando…' : confirmation.result.current === null ? 'Confirmar valor' : 'Alterar medição'}</button></div>
      </>}
    </dialog>
  </>;
}
