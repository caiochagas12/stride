export type BodyMeasurement = { kind: 'weight' | 'waist'; date: string; value: number; protocol: string; location?: string };
export type MeasurementResult = { status: 'saved' } | {
  status: 'confirmation_required'; current: number | null; token: string | null; suspect: boolean; changed: boolean;
};

export function parseMeasurementResult(value: unknown): MeasurementResult {
  if (typeof value !== 'object' || value === null || !('status' in value)) throw new Error('Resposta de medição inválida.');
  if (value.status === 'saved') return { status: 'saved' };
  if (value.status === 'confirmation_required' && 'current' in value && (value.current === null || typeof value.current === 'number' && Number.isFinite(value.current)) &&
      'token' in value && (value.token === null || typeof value.token === 'string') && 'suspect' in value && typeof value.suspect === 'boolean' && 'changed' in value && typeof value.changed === 'boolean') {
    return { status: value.status, current: value.current, token: value.token, suspect: value.suspect, changed: value.changed };
  }
  throw new Error('Confirmação de medição incompatível.');
}
