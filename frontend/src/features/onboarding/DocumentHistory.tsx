import React, { useEffect, useRef, useState } from 'react';
import { useApi } from '../../api';
import type { DocumentOcrJob, OnboardingHistory } from '../../types';
import { Modal } from '../../components/UI';

export function DocumentHistory({ clientId, reviewCycle, onInspect }: {
  clientId: string; reviewCycle: number; onInspect: (id: string) => void;
}) {
  const api = useApi();
  const [history, setHistory] = useState<OnboardingHistory | null>(null);
  const [selected, setSelected] = useState<DocumentOcrJob | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const sequence = useRef(0);
  useEffect(() => {
    setHistory(null); setSelected(null); setError(''); setBusy(false);
    return () => { sequence.current++; };
  }, [clientId, reviewCycle]);
  async function load(page = 1) {
    const request = ++sequence.current; setBusy(true); setError(''); setSelected(null);
    try { const data = await api.getOnboardingHistory(clientId, page); if (request === sequence.current) setHistory(data); }
    catch (e: any) { if (request === sequence.current) setError(e.message || 'History could not be loaded.'); }
    finally { if (request === sequence.current) setBusy(false); }
  }
  async function inspectDecisions(jobId: string) {
    const request = ++sequence.current; setBusy(true); setError('');
    try { const data = await api.getDocumentJob(clientId, jobId); if (request === sequence.current) setSelected(data); }
    catch (e: any) { if (request === sequence.current) setError(e.message || 'Saved decisions could not be loaded.'); }
    finally { if (request === sequence.current) setBusy(false); }
  }
  return <section className="review-panel">
    <details onToggle={e => { if (e.currentTarget.open && !history && !busy) void load(); }}>
      <summary className="cursor-pointer font-semibold">Previous document reviews</summary>
      <p className="review-help mt-3">Read-only originals and decisions from earlier cycles. They do not satisfy the current checklist.</p>
      {busy && <p role="status">Retrieving saved history...</p>}
      {error && <div role="alert"><p>{error}</p><button className="review-button" onClick={() => load(history?.page || 1)}>Retry history</button></div>}
      {history && <>
        {history.decisions.map((d, i) => <div key={`${d.reviewCycle}-${i}`} className="review-definition mt-3">
          <span>Cycle {d.reviewCycle} - {d.decision.replaceAll('_', ' ')}</span>
          <p>{d.reason}</p><small>{d.createdAt.slice(0, 10)}</small>
        </div>)}
        {history.items.map(item => <article key={item.evidenceId} aria-label={`Historical document: ${item.fileName}`} className="review-job mt-3">
          <h4 className="font-semibold break-all">{item.fileName}</h4>
          <p className="review-help">{item.documentType.replaceAll('_', ' ')} - {item.reviewCycle ? `Cycle ${item.reviewCycle}` : 'Earlier original; cycle was not recorded'}{item.uploadedAt ? ` - ${item.uploadedAt.slice(0, 10)}` : ''}</p>
          <div className="flex flex-wrap gap-2 mt-2">
            <button className="review-button" onClick={() => onInspect(item.evidenceId)}>Inspect historical original</button>
            {item.jobId && <button disabled={busy} className="review-button" onClick={() => inspectDecisions(item.jobId!)}>View saved candidates</button>}
          </div>
        </article>)}
        {!history.items.length && !history.decisions.length && <p>No previous document reviews on this page.</p>}
        <div className="flex flex-wrap gap-3 mt-4">
          <button className="review-button" disabled={busy || history.page === 1} onClick={() => load(history.page - 1)}>Newer history</button>
          <span>Page {history.page}</span>
          <button className="review-button" disabled={busy || !history.hasMore} onClick={() => load(history.page + 1)}>Older history</button>
        </div>
      </>}
    </details>
    <Modal isOpen={!!selected} onClose={() => setSelected(null)} title="Saved document decisions" description="Historical values are read-only and remain attached to their original." maxWidth="max-w-3xl">
      <h3 className="font-semibold break-all">{selected?.fileName}</h3>
      {selected?.extractions.map((candidate, index) => <article key={candidate.candidateId || index} className="review-panel mt-3">
        <h4 className="font-semibold">{candidate.fieldLabel} - {candidate.disposition.replaceAll('_', ' ')}</h4>
        <p>Extracted: {candidate.extractedValue}</p>
        {candidate.overrideValue && <p>Reviewed value: {candidate.overrideValue}</p>}
        <p className="review-help">Page {candidate.pageNumber}</p>
        {candidate.sourceQuote && <blockquote className="review-source-quote">{candidate.sourceQuote}</blockquote>}
        {candidate.decisionReason && <p>Decision reason: {candidate.decisionReason}</p>}
      </article>)}
      {selected && !selected.extractions.length && <p>No extracted candidates were saved for this original.</p>}
    </Modal>
  </section>;
}
