import { useState } from 'react';
import { createRoot } from 'react-dom/client';
import { LoadingState, RequestError } from '../../src/components/Feedback';
import { AssetAttribution, BrandSignature, MotionProvider, MotionToggle } from '../../src/brand/Brand';
import { WorkspaceErrorBoundary } from '../../src/components/ErrorBoundary';
import { request } from '../../src/api/httpClient';
import type { ApiError } from '../../src/api/types';
import '../../src/index.css';
import '../../src/design-system.css';

function Crash(): never { throw new Error('Synthetic render failure'); }
function Fixture() {
  const [waiting, setWaiting] = useState(true);
  const [error, setError] = useState<ApiError | null>(null);
  const [crash, setCrash] = useState(false);
  async function run(method: string) { setError(null); try { await request('/feedback-test', method, method === 'POST' ? {} : undefined); } catch (e) { setError(e as ApiError); } }
  return <MotionProvider><WorkspaceErrorBoundary>{crash ? <Crash /> : <main className="workspace-main" style={{maxWidth:760,margin:'auto'}}><BrandSignature /><h1>Feedback verification</h1><label>Unsaved draft<input aria-label="Unsaved draft" defaultValue="Review before approving" /></label><div className="flex flex-wrap gap-3 my-4"><button onClick={() => setWaiting(v => !v)}>Toggle waiting</button><button onClick={() => run('GET')}>Read request</button><button onClick={() => run('POST')}>Save request</button><button onClick={() => setCrash(true)}>Trigger render failure</button><MotionToggle /></div>{waiting && <LoadingState fullPage={new URLSearchParams(location.search).has('full-page')} label="Retrieving authorized records…" />}<LoadingState label="Awaiting document extraction…" compact background />{error && <RequestError error={error} onRetry={() => run('GET')} />}<AssetAttribution /></main>}</WorkspaceErrorBoundary></MotionProvider>;
}
createRoot(document.getElementById('root')!).render(<Fixture />);
