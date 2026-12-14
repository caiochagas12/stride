export const stageLabels = {
  queued: 'Queued', running: 'Analysis started', selection_requested: 'Requesting Ollama selection',
  selection_validating: 'Checking selection', selection_rejected: 'Selection rejected',
  selection_verified: 'Selection verified', review_requested: 'Requesting planning review',
  review_validating: 'Checking review against recorded facts', review_rejected: 'Review rejected',
  review_verified: 'Review verified', retry_scheduled: 'Waiting for Ollama. Automatic retry scheduled',
  needs_attention: 'Needs attention', completed: 'Analysis completed', interrupted: 'Interrupted. Queued for recovery',
  superseded: 'Replaced by a newer analysis',
} satisfies Record<string, string>;
export type AnalysisEvent = { id: number; analysis_id: number; stage: keyof typeof stageLabels;
  created_at: string; attempt?: number; next_attempt_at?: string };

export function visibleAnalyses<T extends { status: string; recovery?: unknown; review?: { status: string } | null }>(analyses: readonly T[]): T[] {
  const isActive = (item: T) => item.status !== 'completed' || Boolean(item.recovery) || item.review?.status === 'failed';
  const active = analyses.filter(isActive);
  const history = analyses.filter(item => !isActive(item)).slice(0, 3);
  return [...active.filter(item => item.status === 'running'), ...active.filter(item => item.status !== 'running'), ...history];
}

export function parseAnalysisEvents(value: unknown): AnalysisEvent[] {
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is AnalysisEvent => item !== null && typeof item === 'object'
    && Number.isSafeInteger(item.id) && item.id > 0 && Number.isSafeInteger(item.analysis_id) && item.analysis_id > 0
    && typeof item.stage === 'string' && Object.hasOwn(stageLabels, item.stage)
    && typeof item.created_at === 'string' && Number.isFinite(Date.parse(item.created_at))
    && (item.attempt === undefined || (Number.isSafeInteger(item.attempt) && item.attempt > 0))
    && (item.next_attempt_at === undefined || (typeof item.next_attempt_at === 'string'
      && Number.isFinite(Date.parse(item.next_attempt_at)))));
}
export function assessmentSummary(decision: string | undefined, pendingCount: number): string {
  if (pendingCount > 0) return `${pendingCount} suggestions awaiting your decision.`;
  if (decision === 'maintain') return 'No broad changes to your plan.';
  if (decision === 'insufficient_data') return 'More information needed before making changes.';
  return 'Review completed. See your decision history.';
}
