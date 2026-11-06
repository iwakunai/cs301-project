import React, { useEffect, useRef, useState } from 'react';
import { useApi } from '../../api';
import { SubmissionError } from '../../components/files/SubmissionError';
import { EvidenceDocumentType } from '../../types';
import { Alert, Modal } from '../../components/UI';
import { FilePicker } from '../../components/files/FilePicker';
import { SelectedFile, fileMime } from '../../components/files/fileRules';
import { sendRegisteredFile } from '../../components/files/registeredUpload';
import { takeDocumentHandoff } from '../../components/files/fileHandoff';
import { audioChecksum } from '../../components/files/audioChecksum';
import { useDraftGuard } from '../../components/draftGuard';

export function DocumentUploader({ clientId, clientName, open, onClose, onRequestOpen, closed, suggestedCategory, onSaved }: {
  clientId: string; clientName: string; open: boolean; onClose: () => void; onRequestOpen: () => void; closed: boolean;
  suggestedCategory?: EvidenceDocumentType; onSaved: (saved: number, failed: number) => void;
}) {
  const api = useApi(); const [files, setFiles] = useState<SelectedFile[]>([]); const [busy, setBusy] = useState(false); const [error, setError] = useState('');
  const mounted = useRef(true);
  useEffect(() => { mounted.current = true; const item = takeDocumentHandoff(clientId); if (item) { setFiles([item]); onRequestOpen(); } return () => { mounted.current = false; }; }, [clientId]);
  const pending = files.filter(file => file.status !== 'saved');
  useDraftGuard(pending.length > 0, busy);
  async function submit(event: React.FormEvent) {
    event.preventDefault(); if (busy || closed) return; setError('');
    if (!pending.length) { setError('Choose at least one document.'); return; }
    if (pending.some(item => !item.category)) { setError('Choose a category for each unsaved document. This attempt has not submitted any originals.'); return; }
    const previouslySaved = files.filter(file => file.status === 'saved').length;
    setBusy(true); let saved = 0; let failed = 0; let intakeOff = false;
    try {
      for (const item of pending) {
        if (!mounted.current) break;
        const update = (patch: Partial<SelectedFile>) => { if (mounted.current) setFiles(current => current.map(file => file.id === item.id ? { ...file, ...patch } : file)); };
        update({ status: 'uploading', progress: undefined, error: undefined });
        try {
          const registration = await sendRegisteredFile(api, item, async () => api.registerEvidenceUpload(clientId, item.category!, item.file.name, item.file.size, fileMime(item.file), await audioChecksum(item.file)), update);
          update({ status: 'saved', registration, progress: 100, error: undefined }); saved++;
        } catch (failure: any) {
          update({ status: failure.uncertain ? 'uncertain' : 'failed', error: failure.message || 'Upload failed. The selected original was kept.' }); failed++;
          // Intake off is a setting, not this file's fault: the remaining files would fail the same way.
          if (failure.code === 'DOCUMENT_UNAVAILABLE') { intakeOff = true; break; }
          if ([401, 403].includes(failure.status) || failure.code === 'REVIEW_CLOSED') break;
        }
      }
      if (mounted.current) {
        const totalSaved = previouslySaved + saved;
        onSaved(saved, pending.length - saved);
        if (!failed && saved === pending.length) { setFiles([]); onClose(); }
        else if (intakeOff) setError(`Document intake is off right now, so ${totalSaved ? `${totalSaved} ${totalSaved === 1 ? 'original is' : 'originals are'} saved in this selection` : 'nothing was saved'}. Files not yet saved are kept here; try again later.`);
        else setError(`${totalSaved} ${totalSaved === 1 ? 'original' : 'originals'} saved in this selection. This attempt saved ${saved}; ${pending.length - saved} still need attention. Successful originals will not be uploaded again.`);
      }
    } finally { if (mounted.current) setBusy(false); }
  }
  return <>
    {!open && pending.length > 0 && <div className="capture-context" role="status">{pending.length} selected {pending.length === 1 ? 'document' : 'documents'} kept for this client. <button type="button" className="task-button task-button-quiet" onClick={onRequestOpen}>Continue document upload</button></div>}
    <Modal isOpen={open} onClose={onClose} busy={busy} unsavedChanges={false} title="Upload supporting evidence" description="Choose and inspect originals, then submit them for extraction and human review." maxWidth="max-w-2xl">
      <form onSubmit={submit} className="space-y-4">
        <div className="capture-context"><strong>{clientName}</strong><span className="block text-xs mt-1">{clientId} · Current evidence review cycle</span></div>
        {closed && <Alert type="warning" title="Evidence review is closed">Open a new review cycle in Documents before adding more evidence. Selected files are kept in this workspace.</Alert>}
        <SubmissionError message={error} title="Document upload needs attention" />
        <FilePicker items={files} onChange={setFiles} mode="documents" multiple maxFiles={5} label="Select document" disabled={busy || closed} suggestedCategory={suggestedCategory} />
        <p className="capture-helper">Up to five documents per batch, 20 MiB each and up to 10 pages per document. TIFF previews depend on your browser. Word files are not supported. Selecting and uploading do not approve evidence or activate the client.</p>
        {files.some(item => item.status === 'saved') && <button type="button" disabled={busy} className="task-button task-button-quiet" onClick={() => setFiles(current => current.filter(item => item.status !== 'saved'))}>Clear saved files from this list</button>}
        <div className="capture-footer"><button type="button" disabled={busy || files.some(item => item.status === 'uncertain')} className="task-button task-button-quiet" onClick={() => { if (!pending.length || window.confirm('Discard the selected documents that have not been saved?')) { setFiles(current => current.filter(file => file.status === 'saved')); setError(''); } }}>Discard selected files</button><button type="button" disabled={busy} className="task-button task-button-secondary" onClick={onClose}>Close and keep selection</button><button type="submit" disabled={busy || closed || !pending.length || pending.some(item => !item.category)} className="task-button task-button-primary">{busy ? 'Uploading originals…' : pending.some(item => item.status === 'uncertain') ? 'Check outcome / retry' : pending.some(item => item.status === 'failed') ? 'Retry unsaved documents' : pending.length === 1 ? 'Upload document' : 'Upload documents'}</button></div>
      </form>
    </Modal>
  </>;
}
