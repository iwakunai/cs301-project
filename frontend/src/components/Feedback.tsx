import { useEffect, useState, type ReactNode } from 'react';
import { Mascot } from '../brand/Brand';
import { brandTips, failureCopy, type TipContext } from '../brand/messages';
import type { ApiError } from '../api/types';

export function BrandTip({ context }: { context: TipContext }) {
  return <p className="brand-tip"><span aria-hidden="true">◆</span> {brandTips[context]}</p>;
}

/** Waiting time is presentation state, never a substitute for persisted job progress. */
export function LoadingState({ label, context = 'workspace', compact = false, background = false }: { label: string; context?: TipContext; compact?: boolean; background?: boolean }) {
  const [visible, setVisible] = useState(false);
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const reveal = window.setTimeout(() => setVisible(true), 180);
    const waiting = window.setTimeout(() => setSlow(true), 8000);
    return () => { clearTimeout(reveal); clearTimeout(waiting); };
  }, []);
  return <div className={`loading-state ${compact ? 'loading-state-compact' : ''}`} aria-busy="true">
    <div className="loading-state-status" role="status" aria-live="polite"><p>{label}</p>{slow && <p className="loading-detail">{background ? 'The saved job is still awaiting a result. You can use another section and return to check its status.' : 'This is taking longer than usual. If the request times out, check its status before repeating an action.'}</p>}</div>
    {visible && <div className="loading-decoration"><Mascot animate /><BrandTip context={context} /></div>}
  </div>;
}

export function RequestError({ error, onRetry }: { error: Partial<ApiError>; onRetry?: () => void }) {
  const copy = failureCopy(error);
  const [wait, setWait] = useState(error.retryAfterSeconds || 0);
  useEffect(() => {
    setWait(error.retryAfterSeconds || 0);
  }, [error]);
  useEffect(() => {
    if (wait <= 0) return;
    const timer = window.setTimeout(() => setWait(value => Math.max(0, value - 1)), 1000);
    return () => clearTimeout(timer);
  }, [wait]);
  const canRetry = onRetry && !error.outcomeUnknown && ![401, 403, 409, 413, 415, 422].includes(error.status || 0);
  return <section className="request-error" role="alert">
    <div><span className="feedback-code">{error.status ? `HTTP ${error.status}` : 'Request'}{error.code ? ` · ${error.code}` : ''}</span><h2>{copy.title}</h2>
      {error.message && <p>{error.message}</p>}<p>{copy.recovery}</p>
      {copy.hint && <p className="brand-tip">{copy.hint}</p>}
      {wait > 0 && <p className="retry-wait" aria-hidden="true">Try again in {wait} seconds.</p>}
      {canRetry && <button type="button" className="task-button task-button-secondary" disabled={wait > 0} onClick={onRetry}>Try again</button>}
    </div>
  </section>;
}

export function AccessState({ notFound, description, action }: { notFound: boolean; description: string; action: ReactNode }) {
  return <section className="workspace-access-message themed-access">
    <Mascot name={notFound ? 'vault' : 'money'} />
    <p className="eyebrow">{notFound ? 'Page not found' : 'Access restricted'}</p>
    <h1>{notFound ? 'This treasure map leads nowhere.' : 'This page is outside your role'}</h1>
    <p>{description}</p>{action}
  </section>;
}
