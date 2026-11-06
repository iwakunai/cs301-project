import { useState } from 'react';
import { createRoot } from 'react-dom/client';
import { ApiContext } from '../../src/api';
import type { ApiClient } from '../../src/api/types';
import { InteractionComposer, type CaptureMethod } from '../../src/features/interactions/InteractionComposer';
import '../../src/index.css';
import '../../src/design-system.css';
import '../../src/features/interactions/workspace.css';

// Isolated UI fixture; no network, credentials, providers or saved client data.
function Fixture() {
  const [method, setMethod] = useState<CaptureMethod | null>('note');
  const [saved, setSaved] = useState<string[]>([]);
  const api = { createInteractionSource: async (_clientId: string, data: { rawContent: string }) => {
    setSaved(current => [...current, data.rawContent]); return { id: 'source-fixture' };
  } } as unknown as ApiClient;
  return <ApiContext.Provider value={api}>
    <p role="status" aria-label="Saved notes">{JSON.stringify(saved)}</p>
    <InteractionComposer clientId="client-fixture" clientName="Aisha Rahman" method={method} onMethodChange={setMethod}
      onClose={() => setMethod(null)} onSaved={() => {}} onTransferBlocked={() => {}} />
  </ApiContext.Provider>;
}
createRoot(document.getElementById('root')!).render(<Fixture />);
