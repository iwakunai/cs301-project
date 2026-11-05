import React, { useState } from 'react';
import { createRoot } from 'react-dom/client';
import { DocumentUploader } from '../../src/features/onboarding/DocumentUploader';
import '../../src/index.css';
import '../../src/design-system.css';

// Real uploader and HTTP adapter; Playwright intercepts synthetic endpoints only.
function Fixture() {
  const [open, setOpen] = useState(true);
  const [saved, setSaved] = useState(0);
  return <main><h1>Document upload test</h1><button onClick={() => setOpen(true)}>Upload document</button>
    <p role="status" aria-label="Saved original count">Saved originals: {saved}</p>
    <DocumentUploader clientId="synthetic-client" clientName="Synthetic Client" open={open} closed={false}
      suggestedCategory="PASSPORT" onRequestOpen={() => setOpen(true)} onClose={() => setOpen(false)}
      onSaved={count => setSaved(value => value+count)} /></main>;
}
createRoot(document.getElementById('root')!).render(<Fixture />);
