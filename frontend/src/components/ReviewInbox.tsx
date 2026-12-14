import { useCallback, useEffect, useMemo, useState } from 'react';
import { apiRequest, errorMessage } from '../lib/training/api';
import { groupWeeklyProposals, type Proposal, type ProposalDecision, type ReviewAnalysis, type WeeklyReview } from '../lib/training/weekly-reviews';
import { AnalysisRecoveryNotice, WeeklyReviewSection } from './WeeklyReviewSection';
import { ProposalCard } from './ProposalCard';
import './weekly-reviews.css';

interface Analysis extends ReviewAnalysis {
  answer: string | null;
  date: string;
  error: string | null;
  events?: unknown;
  review?: { status: 'completed' | 'failed'; review_scope?: 'historical_records'; decision: 'maintain' | 'propose' | 'insufficient_data'; hypothesis: string; uncertainties: string[]; context_questions?: string[];
    maintenance_notes?: Array<{ exercise: string; status: string; text: string; dates: string[]; source: string }> } | null;
}

export function ReviewInbox({ visible, onPlanChange }: { visible: boolean; onPlanChange: () => void }) {
  const [analyses, setAnalyses] = useState<Analysis[]>([]);
  const [reviews, setReviews] = useState<WeeklyReview[]>([]);
  const [proposals, setProposals] = useState<Proposal[]>([]);
  const [error, setError] = useState('');
  const [deciding, setDeciding] = useState<number | null>(null);
  const groups = useMemo(() => groupWeeklyProposals(reviews, proposals), [reviews, proposals]);

  const refresh = useCallback(async () => {
    try {
      const [analysisData, proposalData, reviewData] = await Promise.all([
        apiRequest<{ analyses: Analysis[] }>('/api/analyses'),
        apiRequest<{ proposals: Proposal[] }>('/api/proposals'),
        apiRequest<WeeklyReview[]>('/api/weekly-reviews'),
      ]);
      setAnalyses(analysisData.analyses);
      setProposals(proposalData.proposals);
      setReviews(reviewData);
      setError('');
    } catch (cause) {
      setError(errorMessage(cause));
    }
  }, []);

  useEffect(() => {
    if (!visible) return;
    let active = true;
    const update = () => { if (active) void refresh(); };
    const stream = new EventSource('/api/analyses/events');
    stream.addEventListener('analysis', update);
    stream.addEventListener('resync', update);
    void refresh();
    return () => { active = false; stream.close(); };
  }, [refresh, visible]);

  async function decide(id: number, decision: ProposalDecision) {
    if (deciding !== null) return;
    setDeciding(id);
    try {
      await apiRequest('/api/proposals/decision', { id, decision });
      await refresh();
      await onPlanChange();
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setDeciding(null);
    }
  }

  if (!visible) return null;
  const pending = proposals.filter(item => item.status === 'pending' && groups.unlinkedPending.some(unlinked => unlinked.id === item.id));
  const issues = analyses.filter(item => item.recovery || item.status === 'failed' || item.review?.status === 'failed');

  return <section className="tl-exercise agent-workspace" aria-label="Training reviews">
    <h2>Training reviews</h2>
    {error && <p role="alert">Could not load training reviews: {error}</p>}
    {pending.map(item => <ProposalCard key={item.id} item={item} deciding={deciding} onDecision={decide} />)}
    <WeeklyReviewSection analyses={analyses} groups={groups.weeks} deciding={deciding} onDecision={decide} />
    {issues.filter(item => !reviews.some(review => review.summary.analysis_ids.includes(item.id))).map(item =>
      <AnalysisRecoveryNotice key={item.id} item={item} />)}
    {!pending.length && !groups.weeks.length && !issues.length && !error && <p role="status">No training reviews to show.</p>}
    <button type="button" className="tl-button" onClick={() => void refresh()}>Refresh reviews</button>
  </section>;
}
