import { useEffect, useState } from 'react';
import { apiRequest, errorMessage } from '../lib/training/api';

type ImportResult = {
  status: 'verified_no_changes' | 'proposal_pending' | 'proposal_decided' | 'rejected';
  message: string;
  summary: string;
  week?: { start: string; end: string };
};

export function JhonyReviewImport({ onImported }: { onImported: () => void }) {
  const [text, setText] = useState('');
  const [result, setResult] = useState<ImportResult | null>(null);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const [retryNotice, setRetryNotice] = useState('');

  async function retryReview() {
    setRetrying(true);
    setError('');
    try {
      const response = await apiRequest<{ message: string }>('/api/jhony-review/retry', {});
      setRetryNotice(response.message);
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setRetrying(false);
    }
  }

  useEffect(() => {
    let active = true;
    function refresh() {
      void apiRequest<ImportResult | null>('/api/jhony-review/import')
        .then(next => { if (active) setResult(next); })
        .catch(() => undefined);
    }
    refresh();
    const timer = window.setInterval(refresh, 5000);
    return () => { active = false; window.clearInterval(timer); };
  }, []);

  async function submit() {
    if (!text.trim() || saving) return;
    setSaving(true);
    setError('');
    try {
      const next = await apiRequest<ImportResult>('/api/jhony-review/import', { text });
      setResult(next);
      setText('');
      onImported();
    } catch (reason) {
      setError(`Erro: ${errorMessage(reason)}`);
    } finally {
      setSaving(false);
    }
  }

  return <section className="jhony-import" aria-label="Parecer do ciclo">
    <h3>Parecer do ciclo</h3>
    {result?.week && <p><time dateTime={result.week.start}>{result.week.start.split('-').reverse().join('/')}</time>
      {' a '}<time dateTime={result.week.end}>{result.week.end.split('-').reverse().join('/')}</time></p>}
    {result && <p className={result.status === 'rejected' ? 'jhony-import-error' : 'jhony-import-result'}
      data-status={result.status} role={result.status === 'rejected' ? 'alert' : 'status'}>{result.message}</p>}
    {!result && <p>Aguardando o primeiro parecer do JHONY.</p>}
    {result?.summary && <p style={{ whiteSpace: 'pre-wrap' }}>{result.summary}</p>}
    {result?.status === 'rejected' && <>
      <button type="button" disabled={retrying} onClick={() => void retryReview()}>Tentar novamente com o JHONY</button>
      {retryNotice && <p role="status">{retryNotice}</p>}
    </>}
    {error && <p className="jhony-import-error" role="alert">{error}</p>}
    <details><summary>Importar parecer manualmente</summary>
    <p>Cole a resposta completa, incluindo o bloco JSON.</p>
    <textarea value={text} onChange={event => setText(event.target.value)}
      placeholder="Texto do JHONY e bloco JSON" aria-label="Resposta do JHONY" />
    <button type="button" onClick={() => void submit()} disabled={!text.trim() || saving}>
      {saving ? 'Conferindo…' : 'Conferir resposta'}
    </button>
    </details>
  </section>;
}
