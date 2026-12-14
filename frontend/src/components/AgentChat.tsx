import { AnalysisTimeline } from './AnalysisTimeline';
import { useEffect, useState } from 'react';
import { apiRequest, errorMessage } from '../lib/training/api';
import { groupWeeklyProposals, type AnalysisRecovery, type WeeklyReview, type Proposal } from '../lib/training/weekly-reviews';
import { AnalysisRecoveryNotice, WeeklyReviewSection } from './WeeklyReviewSection';
import { ProposalCard } from './ProposalCard';
import { JhonyReviewPacketButton } from './JhonyReviewPacketButton';
import { JhonyReviewImport } from './JhonyReviewImport';
import './weekly-reviews.css';
import { AgentConversation } from './AgentConversation';

interface WorkoutAnalysis {
  events?: unknown;
  recovery?: AnalysisRecovery | null;
  review?: { status: 'completed' | 'failed'; review_scope?: 'historical_records'; decision: 'maintain' | 'propose' | 'insufficient_data'; hypothesis: string; uncertainties: string[]; context_questions?: string[];
    maintenance_notes?: Array<{ exercise: string; status: string; text: string; dates: string[]; source: string }> } | null;
  id: number;
  status: 'queued' | 'running' | 'completed' | 'failed';
  routine: string;
  date: string;
  answer: string | null;
  error: string | null;

}

export function AgentChat({ onPlanChange }: { onPlanChange?: () => void | Promise<void> }) {
  const [weeklyReviews, setWeeklyReviews] = useState<WeeklyReview[]>([]);
  const [analyses, setAnalyses] = useState<WorkoutAnalysis[]>([]);
  const [analysisError, setAnalysisError] = useState('');
  const [connection, setConnection] = useState('Connecting…');
  const [proposals, setProposals] = useState<Proposal[]>([]);
  const weeklyGroups = groupWeeklyProposals(weeklyReviews, proposals);
  const pendingProposals = proposals.filter(item => item.status === 'pending');
  const [deciding, setDeciding] = useState<number | null>(null);
  async function refresh() {
    try {
      const [data, decisions, weekly] = await Promise.all([
        apiRequest<{ analyses: WorkoutAnalysis[] }>('/api/analyses'),
        apiRequest<{ proposals: Proposal[] }>('/api/proposals'),
        apiRequest<WeeklyReview[]>('/api/weekly-reviews')]);
      setAnalyses(data.analyses); setProposals(decisions.proposals); setWeeklyReviews(weekly); setAnalysisError('');
    } catch (error) { setAnalysisError(errorMessage(error)); }
  }
  useEffect(() => {
    let active = true;
    async function refreshAnalyses() {
      try {
        const [data, decisions, weekly] = await Promise.all([
          apiRequest<{ analyses: WorkoutAnalysis[] }>('/api/analyses'),
          apiRequest<{ proposals: Proposal[] }>('/api/proposals'),
          apiRequest<WeeklyReview[]>('/api/weekly-reviews')]);
        if (active) { setAnalyses(data.analyses); setProposals(decisions.proposals); setWeeklyReviews(weekly); setAnalysisError(''); }
      } catch (error) {
        if (active) setAnalysisError(errorMessage(error));
      }
    }
    let refreshing = false;
    let pending = false;
    async function update() {
      if (refreshing) { pending = true; return; }
      refreshing = true;
      do { pending = false; await refreshAnalyses(); } while (active && pending);
      refreshing = false;
    }
    const stream = new EventSource('/api/analyses/events');
    stream.onopen = () => { if (active) { setConnection('Live'); void update(); } };
    stream.onerror = () => { if (active) setConnection('Reconnecting…'); };
    stream.addEventListener('analysis', () => void update());
    stream.addEventListener('resync', () => void update());
    void update();
    return () => { active = false; stream.close(); };
  }, []);
  async function decide(id: number, decision: 'approve' | 'reject' | 'undo') {
    if (deciding !== null) return;
    setDeciding(id);
    try {
      const result = await apiRequest<{ proposals: Proposal[] }>('/api/proposals/decision', { id, decision });
      setProposals(result.proposals);
      await onPlanChange?.();
      setAnalysisError('');
    } catch (error) { setAnalysisError(errorMessage(error)); }
    finally { setDeciding(null); }
  }

  const unlinkedIssues = analyses.filter(item => !weeklyReviews.some(week => week.summary.analysis_ids.includes(item.id))
    && (item.recovery || item.status === 'failed' || item.review?.status === 'failed'));
  return (
    <section className="tl-exercise agent-workspace">
      <header className="agent-heading"><h2>JHONY</h2><span>{connection}</span></header>
      <JhonyReviewImport onImported={() => void refresh()} />
      {pendingProposals.length > 0 && <section aria-label="Propostas para decidir">
        <h3>Propostas para decidir</h3>
        {pendingProposals.map(item => <ProposalCard key={item.id} item={item} deciding={deciding} onDecision={decide} />)}
      </section>}
      {analysisError && <p role="alert">Could not refresh analyses: {analysisError}</p>}
      <details className="agent-conversation-panel"><summary>Ask JHONY</summary><AgentConversation /></details>
      <details className="agent-week-history">
        <summary>Histórico de revisões</summary>
        <AnalysisTimeline analyses={analyses} connection={connection} pendingCount={proposals.filter(item => item.status === 'pending').length} />
        <WeeklyReviewSection analyses={analyses} groups={weeklyGroups.weeks} deciding={deciding} onDecision={decide} />
        {unlinkedIssues.map(item => <AnalysisRecoveryNotice key={item.id} item={item} />)}
      </details>
      <details className="agent-week-history"><summary>Exportar dados do ciclo</summary><JhonyReviewPacketButton /></details>
    </section>
  );
}
