import { useState } from 'react';
import { apiRequest, errorMessage } from '../../lib/training/api';

type BodyContext = {
  period: { start: string; end: string };
  weight: Array<{ date: string; kg: number }>;
  waist: Array<{ date: string; cm: number; location: string | null }>;
};

function parseBodyContext(value: unknown): BodyContext {
  if (typeof value !== 'object' || value === null || !('period' in value) || !('weight' in value) || !('waist' in value)) {
    throw new Error('Dados corporais inválidos.');
  }
  const { period, weight, waist } = value;
  if (typeof period !== 'object' || period === null || !('start' in period) || !('end' in period) ||
      typeof period.start !== 'string' || typeof period.end !== 'string' || !Array.isArray(weight) || !Array.isArray(waist)) {
    throw new Error('Dados corporais incompatíveis.');
  }
  if (!weight.every(item => typeof item === 'object' && item !== null && 'date' in item && 'kg' in item && typeof item.date === 'string' && typeof item.kg === 'number') ||
      !waist.every(item => typeof item === 'object' && item !== null && 'date' in item && 'cm' in item && 'location' in item && typeof item.date === 'string' && typeof item.cm === 'number' && (typeof item.location === 'string' || item.location === null))) {
    throw new Error('Dados corporais incompatíveis.');
  }
  return { period: { start: period.start, end: period.end }, weight: weight as BodyContext['weight'], waist: waist as BodyContext['waist'] };
}

function formatContext(context: BodyContext) {
  const weight = context.weight.length ? context.weight.map(item => `- ${item.date}: ${item.kg} kg`).join('\n') : '- No registered values.';
  const waist = context.waist.length ? context.waist.map(item => `- ${item.date}: ${item.cm} cm${item.location ? ` (${item.location})` : ''}`).join('\n') : '- No registered values.';
  return `BODY MEASUREMENTS\nPeriod: ${context.period.start} to ${context.period.end}\nOnly registered values are included. Missing dates mean no record.\n\nWeight (kg):\n${weight}\n\nWaist (cm):\n${waist}`;
}

export function BodyContextButton({ onResult }: { onResult: (message: string, kind: 'success' | 'error') => void }) {
  const [busy, setBusy] = useState(false);

  async function copy() {
    setBusy(true);
    try {
      const context = parseBodyContext(await apiRequest<unknown>('/api/nutrition/body-context'));
      await navigator.clipboard.writeText(formatContext(context));
      onResult('Dados corporais dos últimos 30 dias copiados para o JHONY.', 'success');
    } catch (error) {
      onResult(errorMessage(error), 'error');
    } finally {
      setBusy(false);
    }
  }

  return <button type="button" onClick={() => void copy()} disabled={busy}>{busy ? 'Extraindo…' : 'Copiar peso e cintura dos últimos 30 dias'}</button>;
}
