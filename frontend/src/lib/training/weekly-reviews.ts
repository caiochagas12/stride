import type { FullPlan } from './plan-review';

export interface AnalysisRecovery {
  state: 'waiting_ollama' | 'retry_scheduled' | 'needs_attention';
  attempts: number;
  next_attempt_at: string | null;
  last_error: string;
}
export interface ReviewAnalysis {
  id: number;
  routine: string;
  status: 'queued' | 'running' | 'completed' | 'failed';
  recovery?: AnalysisRecovery | null;
  review?: { status: 'completed' | 'failed'; review_scope?: 'historical_records' } | null;
}
export function reviewFailureHint(error: string | undefined): string {
  if (error?.includes('disponibilidade') || error?.includes('profile.availability')) {
    return 'The saved review has a conflict between the plan and confirmed training days. Check the profile; retry uses updated context when it has changed.';
  }
  return 'The response did not pass verification. A retry requests a new analysis; it does not apply changes.';
}
export function recoveryLabel(recovery: AnalysisRecovery, now = Date.now()): string {
  if (recovery.state === 'needs_attention') return 'Needs attention';
  if (recovery.next_attempt_at) {
    const remaining = Math.max(0, Math.ceil((Date.parse(recovery.next_attempt_at) - now) / 60000));
    return remaining > 0 ? `${recovery.state === 'waiting_ollama' ? 'Waiting for Ollama · ' : ''}Retry in ${remaining} min` : 'Waiting for Ollama';
  }
  return 'Waiting for Ollama';
}

export interface WeeklyReview {
  analyses?: ReviewAnalysis[];
  week_start: string;
  week_end: string;
  status: 'pending' | 'completed' | 'failed' | 'superseded' | 'no_data';
  summary: { sessions: number; working_sets: number; total_reps: number; missing_rir: number; analysis_ids: number[] };
}
export interface ProposalJustification {
  goal: { text: string | null; profile_version: number | null; relation: string };
  records: Array<{ session_id: string | null; date: string; routine: string; exercise: string;
    load_convention: string; sets: Array<{ load_kg: number; reps: number; rir: number | null }> }>;
  calculations: Array<{ text: string }>;
  uncertainties: string[];
  approval_required: true;
}
interface ProposalDetails {
  justification?: ProposalJustification;
  reason_source?: string;
  routine_name: string;
  reason: string;
  sources: string[];
  uncertainties?: string[];
  recorded_facts?: Array<{ id: string; text: string }>;
  evidence: unknown;
}
export interface Proposal {
  id: number;
  analysis_id: number;
  status: 'pending' | 'approved' | 'rejected' | 'stale' | 'reverted';
  payload: ProposalDetails & (
    { kind: 'plan'; before: FullPlan; after: FullPlan } |
    { kind?: undefined; before: Record<string, unknown>; after: Record<string, unknown> }
  );
}
export type ProposalDecision = 'approve' | 'reject' | 'undo';
export interface WeeklyReviewGroup { review: WeeklyReview; proposals: Proposal[] }
export function groupWeeklyProposals(reviews: WeeklyReview[], proposals: Proposal[]) {
  const assigned = new Set<number>();
  const weeks: WeeklyReviewGroup[] = [...reviews]
    .sort((a, b) => b.week_start.localeCompare(a.week_start))
    .map(review => ({ review, proposals: proposals.filter(proposal => {
      if (assigned.has(proposal.id) || !review.summary.analysis_ids.includes(proposal.analysis_id)) return false;
      assigned.add(proposal.id);
      return true;
    }) }));
  return { weeks, unlinkedPending: proposals.filter(proposal => proposal.status === 'pending' && !assigned.has(proposal.id)) };
}
export function proposalDecisions(status: Proposal['status']): ProposalDecision[] {
  return status === 'pending' ? ['approve', 'reject'] : status === 'approved' ? ['undo'] : [];
}
export function weeklyStatusLabel(status: WeeklyReview['status']): string {
  return { pending: 'Review in progress', completed: 'Completed', failed: 'Needs attention',
    superseded: 'Superseded', no_data: 'No analysis available' }[status] ?? 'Review unavailable';
}
