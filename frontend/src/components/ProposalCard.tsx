import { planDifferences } from '../lib/training/plan-review';
import { proposalDecisions, type Proposal, type ProposalDecision } from '../lib/training/weekly-reviews';

const fieldLabels: Record<string, string> = { name: 'Exercise', exerciseId: 'ID', muscle: 'Muscle',
  load_convention: 'Load convention', restSeconds: 'Rest (s)', sets: 'Sets', minReps: 'Minimum reps',
  maxReps: 'Maximum reps', targetRirMin: 'Minimum RIR', targetRirMax: 'Maximum RIR', nextTargets: 'Next-session targets' };
function describeValue(key: string, value: unknown): string {
  if (value == null) return 'Not set';
  if (key === 'nextTargets' && Array.isArray(value)) return value.map((s, i) => `S${i + 1}: ${s.load_kg} kg × ${s.reps}`).join(' · ');
  return String(value);
}

function exerciseDifferences(before: Record<string, unknown>, after: Record<string, unknown>) {
  return [...new Set([...Object.keys(before), ...Object.keys(after)])]
    .filter(key => key !== 'exerciseId' && JSON.stringify(before[key]) !== JSON.stringify(after[key]))
    .map(key => ({ key, before: before[key], after: after[key] }));
}
interface Props {
  item: Proposal;
  deciding: number | null;
  onDecision: (id: number, decision: ProposalDecision) => void;
}
export function ProposalCard({ item, deciding, onDecision }: Props) {
  return <article className="agent-proposal" aria-label={`Proposal ${item.id}`}>
        <details className="agent-proposal-review"><summary><strong>{item.payload.routine_name}{item.payload.kind !== 'plan' && ` · ${String(item.payload.before.name)}`}</strong></summary>
        {item.payload.justification && <details aria-label="Decision basis"><summary>Why this suggestion?</summary>
          <h4>Goal considered</h4>
          <p>{item.payload.justification.goal.text ?? 'No confirmed goal recorded.'}</p>
          {item.payload.justification.goal.profile_version !== null && <small>Profile version {item.payload.justification.goal.profile_version}</small>}
          <p>{item.payload.justification.goal.relation}</p>
          {!!item.payload.justification.calculations.length && <>
            <h4>Calculated basis</h4>
            <ul>{item.payload.justification.calculations.map((calculation, i) => <li key={i}>{calculation.text}</li>)}</ul>
          </>}
          <details><summary>Supporting records ({item.payload.justification.records.length})</summary>
            {item.payload.justification.records.length ? item.payload.justification.records.map((record, i) => <div key={`${record.session_id}-${record.exercise}-${i}`}>
              <p><strong>{record.exercise}</strong><br />{record.date} · {record.routine}</p>
              <small>{record.load_convention}</small>
              <ul>{record.sets.map((set, index) => <li key={index}>S{index + 1}: {set.load_kg} kg × {set.reps} reps · RIR {set.rir ?? 'not recorded'}</li>)}</ul>
            </div>) : <p>No comparable execution records support this change.</p>}
          </details>
          {!!item.payload.justification.uncertainties.length && <>
            <h4>Uncertainty</h4>
            <ul>{item.payload.justification.uncertainties.map((text, i) => <li key={i}>{text}</li>)}</ul>
          </>}
        </details>}
        {!item.payload.justification && item.payload.kind === 'plan' && !!item.payload.recorded_facts?.length && <details>
          <summary>Recorded facts</summary>
          <ul>{item.payload.recorded_facts.map((fact, i) => <li key={`${fact.id}-${i}`}>{fact.text}</li>)}</ul>
        </details>}
        <p><strong>{item.payload.kind === 'plan'
          ? item.payload.reason_source === 'program_facts_model_decision' ? 'Calculated evidence · model proposal: ' : 'Model hypothesis: '
          : 'Calculated rule: '}</strong>{item.payload.reason}</p>
        {item.payload.kind === 'plan' && !!item.payload.recorded_facts?.length && <small>{item.payload.reason_source === 'program_facts_model_decision'
          ? 'Based on verified records. The proposal still requires your approval.'
          : 'Model interpretation. Check the recorded facts before approving.'}</small>}
        {item.payload.kind === 'plan' ? <>
          <ul>{planDifferences(item.payload.before, item.payload.after).map((text, i) => <li key={i}>{text}</li>)}</ul>
          {!item.payload.justification && !!item.payload.uncertainties?.length && <p>Limitations: {item.payload.uncertainties.join(' ')}</p>}
        </> : <ul>{exerciseDifferences(item.payload.before, item.payload.after).map(({ key, before, after }) =>
          <li key={key}>{fieldLabels[key] || key}: {describeValue(key, before)} → {describeValue(key, after)}</li>)}</ul>}
        <p role="status">{{ pending: 'Pending approval. Not applied.', approved: 'Approved for future workouts.', rejected: 'Rejected. Plan unchanged.', stale: 'Outdated. A new review is required.', reverted: 'Change undone.' }[item.status]}</p>
        {proposalDecisions(item.status).includes('approve') && <div className="agent-proposal-actions">
          <button className="tl-button" disabled={deciding !== null} onClick={() => onDecision(item.id, 'approve')}>Approve</button>
          <button className="tl-button" disabled={deciding !== null} onClick={() => onDecision(item.id, 'reject')}>Reject</button>
        </div>}
        {proposalDecisions(item.status).includes('undo') && <button className="tl-button" disabled={deciding !== null} onClick={() => onDecision(item.id, 'undo')}>Undo change</button>}
        <details><summary>Evidence and references</summary>
          {item.payload.justification || item.payload.kind === 'plan' ? <p>Based on confirmed context and calculated history. Program validation does not establish the model’s judgment.</p>
            : <pre style={{ whiteSpace: 'pre-wrap' }}>{JSON.stringify(item.payload.evidence, null, 2)}</pre>}
          {item.payload.sources.map(url => <p key={url}><a href={url} target="_blank" rel="noreferrer">Reference</a></p>)}
          <p>Research does not establish this individual prescription.</p>
        </details>
        </details>
      </article>;
}
