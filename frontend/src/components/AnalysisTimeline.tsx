import { assessmentSummary, visibleAnalyses } from '../lib/training/analysis-events';
import { Clock3, LoaderCircle } from 'lucide-react';

import './analysis-timeline.css';

interface Item {
  id: number; routine: string; date: string; status: string; events?: unknown; answer: string | null;
  recovery?: unknown;
  review?: { status: string; hypothesis: string; decision: string; review_scope?: 'historical_records'; context_questions?: string[];
    maintenance_notes?: Array<{ exercise: string; status: string; text: string; dates: string[]; source: string }> } | null;
}
export function AnalysisTimeline({ analyses,                   pendingCount = 0 }: { analyses: Item[]; connection: string; pendingCount?: number }) {
  if (!analyses.length) return null;
  const latest = [...analyses].sort((a, b) => b.date.localeCompare(a.date))
    .find(item => item.status === 'completed' && !item.recovery && item.review?.status === 'completed');
  const active = visibleAnalyses(analyses).find(item => item.status === 'running' || item.status === 'queued');
  return <section className="analysis-monitor" aria-label="Agent processing">
    {active && <p role="status" className="agent-analysis-loading">
      {active.status === 'running'
        ? <LoaderCircle className="agent-analysis-spinner" size={20} aria-hidden="true" />
        : <Clock3 size={20} aria-hidden="true" />}
      <span>{active.status === 'running' ? 'Review in progress' : 'Review queued'}</span>
      <strong>{active.routine}</strong>
    </p>}
    {latest && <div className="analysis-result" role="status"><h3>Latest assessment</h3>
      <small>{latest.routine} · {latest.date}</small>
      <p><strong>{latest.review?.review_scope === 'historical_records'
        ? 'Historical summary. Current plan changes were not evaluated.'
        : assessmentSummary(latest.review?.decision, pendingCount)}</strong></p>
      {latest.review?.decision === 'maintain' && <p>Keep the plan structure for now. Load and rep targets are reviewed separately.</p>}
      {!!latest.review?.maintenance_notes?.length && <details className="agent-maintenance"><summary>Why keep or wait?</summary>
        {latest.review.maintenance_notes.map(note => <article key={note.exercise}>
          <strong>{note.exercise}</strong><p>{note.text}</p><small>Recorded evidence · {note.dates.join(' / ')}</small>
        </article>)}
      </details>}
      {latest.review?.context_questions?.map(question => <p key={question}>{question}</p>)}</div>}



























  </section>;
}
