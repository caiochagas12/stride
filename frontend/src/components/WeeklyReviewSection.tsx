import { recoveryLabel, reviewFailureHint, weeklyStatusLabel, type ReviewAnalysis, type WeeklyReviewGroup, type ProposalDecision } from '../lib/training/weekly-reviews';
import { ProposalCard } from './ProposalCard';

interface Props {
  groups: WeeklyReviewGroup[];
  analyses: ReviewAnalysis[];
  retrying?: number | null;
  onRetry?: (id: number) => void;
  deciding: number | null;
  onDecision: (id: number, decision: ProposalDecision) => void;
}
export function AnalysisRecoveryNotice({ item, retrying, onRetry }: { item: ReviewAnalysis } & Pick<Props, 'retrying' | 'onRetry'>) {
  return <div key={item.id} className="agent-review-recovery">
      <p role="status"><strong>{item.routine}</strong> · {item.recovery ? recoveryLabel(item.recovery) : 'Needs attention'}</p>
      {(item.status === 'failed' || item.review?.status === 'failed') && <>
        <p>{reviewFailureHint(item.recovery?.last_error)}</p>
        {item.recovery?.last_error && <details><summary>Details</summary><p>{item.recovery.last_error}</p></details>}
        {onRetry && <button type="button" className="tl-button" disabled={retrying != null} onClick={() => onRetry(item.id)}>
          {retrying === item.id ? 'Retrying…' : 'Retry review'}
        </button>}
      </>}
    </div>;

}

const day = (date: string) => new Date(`${date}T12:00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
function ReviewCard({ group, analyses, retrying, onRetry, deciding, onDecision }: { group: WeeklyReviewGroup } & Omit<Props, 'groups'>) {
  const { review, proposals } = group;
  const issues = (review.analyses ?? analyses).filter(item => review.summary.analysis_ids.includes(item.id)
    && (item.recovery || item.status === 'failed' || item.review?.status === 'failed'));
  return <article className="agent-week" aria-label={`Weekly review ${review.week_start}`}>
    <header><h3><time dateTime={review.week_start}>{day(review.week_start)}</time> – <time dateTime={review.week_end}>{day(review.week_end)}</time></h3>
      <span className="agent-week-status" data-status={review.status}>{weeklyStatusLabel(review.status)}</span></header>
    <dl className="agent-week-totals"><div><dt>Workouts</dt><dd>{review.summary.sessions}</dd></div>
      <div><dt>Working sets</dt><dd>{review.summary.working_sets}</dd></div><div><dt>Reps</dt><dd>{review.summary.total_reps}</dd></div></dl>
    {review.summary.missing_rir > 0 && <p className="agent-week-missing">{review.summary.missing_rir} sets without RIR</p>}
    {review.status === 'completed' && proposals.length === 0 && <p role="status">{
      review.analyses?.some(item => item.review?.review_scope === 'historical_records')
        ? 'Historical summary completed. No current plan changes were evaluated.'
        : 'Review completed. No changes proposed.'}</p>}
    {issues.length > 0 && <details className="agent-review-issues"><summary>Reviews needing attention ({issues.length})</summary>
      {issues.map(item => <AnalysisRecoveryNotice key={item.id} item={item} retrying={retrying} onRetry={onRetry} />)}
    </details>}
    {proposals.filter(item => item.status === 'pending').map(item => <ProposalCard key={item.id} item={item} deciding={deciding} onDecision={onDecision} />)}
    {proposals.some(item => item.status !== 'pending') && <details className="agent-week-history"><summary>Decision history</summary>
      {proposals.filter(item => item.status !== 'pending').map(item => <ProposalCard key={item.id} item={item} deciding={deciding} onDecision={onDecision} />)}
    </details>}
  </article>;
}
export function WeeklyReviewSection({ groups, ...actions }: Props) {
  if (!groups.length) return null;
  const actionable = groups.filter(group => group.proposals.some(item => item.status === 'pending') || group.review.status === 'pending');

  return <section className="agent-weekly" aria-label="Weekly reviews">
    {actionable.length > 0 && <h2>Weekly review</h2>}
    {actionable.map(group => <ReviewCard key={group.review.week_start} group={group} {...actions} />)}






  </section>;
}
