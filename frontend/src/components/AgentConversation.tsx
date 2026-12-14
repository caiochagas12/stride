import { useState, type FormEvent } from 'react';
import { apiRequest, errorMessage } from '../lib/training/api';
import { createClientId } from '../lib/training/client-id';
import './agent-conversation.css';

interface AgentResponse {
  answer: string;
  tool_calls: Array<{ tool: string; args: unknown; result: unknown }>;
  verification: { status: 'record_facts' | 'no_records' | 'insufficient_evidence'; scope: string };
}
type Turn = { id: string; question: string; time: string } & (
  { status: 'pending' } | { status: 'answered'; response: AgentResponse } | { status: 'failed'; error: string }
);
const labels = { record_facts: 'Calculated from records', no_records: 'No records', insufficient_evidence: 'Not enough evidence' };

export function AgentConversation() {
  const [question, setQuestion] = useState('');
  const [turns, setTurns] = useState<Turn[]>([]);
  const busy = turns.some(turn => turn.status === 'pending');
  async function send(text: string, retry?: Turn) {
    if (busy || !text.trim()) return;
    const pending: Turn = { id: retry?.id ?? createClientId(), question: text.trim(),
      time: new Date().toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' }), status: 'pending' };
    setTurns(current => retry ? current.map(turn => turn.id === retry.id ? pending : turn) : [...current, pending]);
    setQuestion('');
    try {
      const response = await apiRequest<AgentResponse>('/api/ask', { question: pending.question });
      setTurns(current => current.map(turn => turn.id === pending.id ? { ...pending, status: 'answered', response } : turn));
    } catch (error) {
      setTurns(current => current.map(turn => turn.id === pending.id ? { ...pending, status: 'failed', error: errorMessage(error) } : turn));
    }
  }
  function submit(event: FormEvent) { event.preventDefault(); void send(question); }
  return <section className="agent-conversation" aria-label="Conversation">
    <header><h2>Ask your agent</h2><span>Read-only</span></header>
    <div className="agent-turns" role="log" aria-live="polite" aria-relevant="additions text">
      {turns.map(turn => <article key={turn.id} className="agent-turn">
        <p className="agent-question"><strong>You</strong><time>{turn.time}</time><span>{turn.question}</span></p>
        {turn.status === 'pending' ? <p role="status">Reading your records…</p> : turn.status === 'failed' ? <div role="alert">
          <p>{turn.error}</p><button type="button" className="tl-button" disabled={busy} onClick={() => void send(turn.question, turn)}>Retry question</button>
        </div> : <div className="agent-reply">
          <span className="agent-verification">{labels[turn.response.verification.status]}</span>
          <p>{turn.response.answer}</p>
          <details><summary>Consulted records ({turn.response.tool_calls.length})</summary>
            <p>{turn.response.verification.scope}</p>
            <pre>{JSON.stringify(turn.response.tool_calls, null, 2)}</pre>
          </details>
        </div>}
      </article>)}
    </div>
    <form onSubmit={submit}>
      <label htmlFor="agent-question">Question</label>
      <textarea id="agent-question" value={question} onChange={event => setQuestion(event.target.value)}
        placeholder="How many sets did I record this week?" maxLength={10000} required disabled={busy}/>
      <div className="agent-question-actions"><button className="tl-button lime" disabled={busy || !question.trim()}>{busy ? 'Thinking…' : 'Ask agent'}</button>
        {!turns.length && <button type="button" className="tl-button" disabled={busy} onClick={() => void send('How many sets did I record this week?')}>This week</button>}
      </div>
    </form>
    <details className="agent-chat-scope"><summary>About this conversation</summary><p>Each question independently reads your records. Include exercise names and dates for comparisons. This history clears when you leave Agent. Training changes require a separate review and approval.</p></details>
  </section>;
}
