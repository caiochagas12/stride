import { useEffect, useRef, useState } from 'react';
import { apiRequest, errorMessage } from '../../lib/training/api';
import '../progress/progress.css';
import { MeasurementForm } from './MeasurementForm';
import { BodyContextButton } from './BodyContextButton';

type NutritionView = {
  reference_date: string;
  facts: string[];
  hypotheses: string[];
  recent: { mean_kg: number | null; days: number };
  previous: { mean_kg: number | null; days: number };
  delta_percent: number | null;
  ree_kcal_day: number | null;
};

function parseReport(raw: unknown): NutritionView {
  if (typeof raw !== 'object' || raw === null) throw new Error('Relatório inválido.');
  const textList = (value: unknown): value is string[] => Array.isArray(value) && value.every(item => typeof item === 'string');
  const nullableNumber = (value: unknown): value is number | null => value === null || typeof value === 'number' && Number.isFinite(value);
  const window = (value: unknown): value is NutritionView['recent'] => typeof value === 'object' && value !== null && 'mean_kg' in value && nullableNumber(value.mean_kg) && 'days' in value && typeof value.days === 'number';
  if (!('reference_date' in raw) || typeof raw.reference_date !== 'string' ||
      !('facts' in raw) || !textList(raw.facts) || !('hypotheses' in raw) || !textList(raw.hypotheses) ||
      !('recent' in raw) || !window(raw.recent) || !('previous' in raw) || !window(raw.previous) ||
      !('ree_kcal_day' in raw) || !nullableNumber(raw.ree_kcal_day) || !('delta_percent' in raw) || !nullableNumber(raw.delta_percent)) throw new Error('Relatório nutricional incompatível.');
  return { reference_date: raw.reference_date, facts: raw.facts,
    hypotheses: raw.hypotheses, recent: raw.recent, previous: raw.previous,
    delta_percent: raw.delta_percent, ree_kcal_day: raw.ree_kcal_day };
}

const format = (value: number | null, digits = 2) => value === null ? 'Não informado' : value.toLocaleString('pt-BR', { maximumFractionDigits: digits });

export function NutritionPage() {
  const [view, setView] = useState<NutritionView | null>(null);
  const [feedback, setFeedback] = useState<{ kind: 'success' | 'error' | 'warning'; text: string } | null>(null);
  const status = useRef<HTMLParagraphElement>(null);
  async function refresh() { setView(parseReport(await apiRequest<unknown>('/api/nutrition'))); }
  useEffect(() => { void refresh().catch(error => setFeedback({ kind: 'error', text: errorMessage(error) })); }, []);
  useEffect(() => { if (feedback) status.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); }, [feedback]);
  async function saved(text: string) {
    setFeedback({ kind: 'success', text });
    try { await refresh(); }
    catch { setFeedback({ kind: 'warning', text: `${text} Não foi possível atualizar o resumo. Recarregue a página.` }); }
  }
  return <section className="nutrition-panel progress-dashboard progress-stream" aria-label="Nutrição e evolução corporal">
    <h2>Nutrição e evolução corporal</h2>
    {feedback && <p className="nutrition-feedback" data-kind={feedback.kind} role={feedback.kind === 'error' ? 'alert' : 'status'} ref={status}>{feedback.text}</p>}
    {!view ? <button onClick={() => void refresh().catch(error => setFeedback({ kind: 'error', text: errorMessage(error) }))}>Carregar resumo</button> : <>
      <dl className="nutrition-metrics">
        <div><dt>Média recente · {view.recent.days}/7 dias</dt><dd>{format(view.recent.mean_kg)} kg</dd></div>
        <div><dt>Média anterior · {view.previous.days}/7 dias</dt><dd>{format(view.previous.mean_kg)} kg</dd></div>
        <div><dt>Variação entre médias</dt><dd>{view.delta_percent === null ? 'Dados insuficientes' : `${format(view.delta_percent)}%`}</dd></div>
        <div><dt>REE estimado de repouso</dt><dd>{view.ree_kcal_day === null ? 'Dados insuficientes' : `${format(view.ree_kcal_day, 0)} kcal/dia`}</dd></div>
      </dl>
      <ul>{view.facts.map(text => <li key={text}>{text}</li>)}</ul>
      {view.hypotheses.length > 0 && <><h3>Hipóteses</h3><ul>{view.hypotheses.map(text => <li key={text}>{text}</li>)}</ul></>}
    </>}
    <BodyContextButton onResult={(text, kind) => setFeedback({ text, kind })}/>
    <MeasurementForm onSaved={() => saved('Medição salva. O histórico foi preservado.')} onError={text => setFeedback({ kind: 'error', text })}/>

  </section>;
}
