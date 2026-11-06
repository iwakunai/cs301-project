import React, { useId, useState } from 'react';
import { useApi } from '../../api';
import { SubmissionError } from '../../components/files/SubmissionError';
import { InteractionChannel } from '../../types';
import { Alert, Modal } from '../../components/UI';
import { FilePicker } from '../../components/files/FilePicker';
import { AudioRecorder } from '../../components/files/AudioRecorder';
import { useAudioRecorder } from '../../components/files/useAudioRecorder';
import { DIRECT_FILE_LIMIT, SelectedFile, fileMime } from '../../components/files/fileRules';
import { sendRegisteredFile } from '../../components/files/registeredUpload';
import { audioChecksum } from '../../components/files/audioChecksum';
import { useDraftGuard } from '../../components/draftGuard';

export type CaptureMethod = 'note' | 'upload' | 'record';
export function InteractionComposer({ clientId, clientName, method, onMethodChange, onClose, onSaved, initialFile, onInitialFileUsed, onTransferBlocked }: {
  clientId: string; clientName: string; method: CaptureMethod | null; onMethodChange: (method: CaptureMethod) => void;
  onClose: () => void; onSaved: (message: string, sourceId?: string) => void; initialFile?: SelectedFile | null; onInitialFileUsed?: () => void;
  onTransferBlocked: (blocked: boolean) => void;
}) {
  const api = useApi();
  const noteHintId = useId();
  const [title, setTitle] = useState(''); const [text, setText] = useState(''); const [channel, setChannel] = useState<InteractionChannel>('INTERNAL_NOTE');
  const noteWordCount = text.trim() ? text.trim().split(/\s+/u).length : 0;
  const [files, setFiles] = useState<SelectedFile[]>([]); const [busy, setBusy] = useState(false); const [error, setError] = useState('');
  const recorder = useAudioRecorder(file => setFiles([{ id: crypto.randomUUID(), file, status: 'selected' }]), 300, DIRECT_FILE_LIMIT);
  React.useEffect(() => { onTransferBlocked(busy || files[0]?.status === 'uncertain'); }, [busy, files[0]?.status]);
  React.useEffect(() => { if (initialFile) { setFiles([{ ...initialFile, registration: undefined, status: 'selected' }]); onInitialFileUsed?.(); } }, [initialFile]);
  const hasDraft = !!(title || text || files.length || recorder.active);
  useDraftGuard(hasDraft, busy);
  function switchMethod(next: CaptureMethod) {
    if (busy) return;
    if (recorder.active) {
      if (!window.confirm('Stop microphone capture and keep any recorded audio before switching methods?')) return;
      recorder.stop(recorder.state === 'requesting');
    }
    setError(''); onMethodChange(next);
  }
  function close() { if (recorder.active) recorder.stop(recorder.state === 'requesting'); setError(''); onClose(); }
  function clear() {
    if (!window.confirm('Discard the unsaved note and selected recording?')) return;
    recorder.stop(true); setTitle(''); setText(''); setChannel('INTERNAL_NOTE'); setFiles([]); setError('');
  }
  async function submit(event: React.FormEvent) {
    event.preventDefault(); if (busy || recorder.active) return;
    if (method === 'note' && noteWordCount < 8) { setError('Interaction notes must contain at least 8 words.'); return; }
    setBusy(true); setError('');
    try {
      if (method === 'note') {
        const source = await api.createInteractionSource(clientId, { channel, title, rawContent: text });
        setTitle(''); setText(''); onSaved('Note saved as an unapproved source. Review its summary before it joins the timeline.', source.id);
      } else {
        const item = files[0]; if (!item) throw new Error('Choose or record audio first.');
        if (item.duration !== undefined && item.duration > 600) throw new Error('Choose audio up to 10 minutes.');
        const update = (patch: Partial<SelectedFile>) => setFiles(current => current.map(file => file.id === item.id ? { ...file, ...patch } : file));
        update({ status: 'uploading', progress: undefined, error: undefined });
        try {
          const registration = await sendRegisteredFile(api, item, async () => api.registerAudioUpload(clientId, item.file.name, item.file.size, fileMime(item.file), await audioChecksum(item.file)), update);
          setFiles([]); onSaved('Original recording saved. Transcription is queued; you can continue client work and return to review the transcript.', registration.evidenceId);
        } catch (failure: any) { update({ status: failure.uncertain ? 'uncertain' : 'failed', error: failure.message || 'The original could not be uploaded. Your selected recording was kept.' }); throw failure; }
      }
      onClose();
    } catch (failure: any) { setError(failure.message || 'The source could not be saved. Your draft was kept.'); }
    finally { setBusy(false); }
  }
  return <>
    {method === null && hasDraft && <div className="capture-context" role="status">You have an unsaved capture draft for this client. <button type="button" className="task-button task-button-quiet" onClick={() => onMethodChange(files.length ? 'upload' : 'note')}>Continue draft</button><button type="button" className="task-button task-button-quiet" onClick={clear}>Discard draft</button></div>}
    <Modal isOpen={method !== null} onClose={close} busy={busy} unsavedChanges={recorder.active} discardMessage="Stop microphone capture and keep the draft before closing?" title="Capture client interaction" description="Save a source for review. Nothing is approved automatically." maxWidth="max-w-2xl">
      <form onSubmit={submit} className="space-y-4">
        <div className="capture-context"><strong>{clientName}</strong><span className="block text-xs mt-1">{clientId} · Synthetic client workspace</span></div>
        <div className="capture-methods" aria-label="Capture method">{([['note', 'Write a note'], ['upload', 'Upload audio'], ['record', 'Record audio']] as const).map(([value, label]) => <button key={value} type="button" aria-pressed={method === value} disabled={busy || recorder.state === 'stopping'} className="task-button task-button-secondary" onClick={() => switchMethod(value)}>{label}</button>)}</div>
        <SubmissionError message={error} title="Capture needs attention" />
        {method === 'note' ? <>
          <label className="block text-sm font-medium">Interaction Title<input aria-label="Interaction Title" required maxLength={200} disabled={busy} value={title} onChange={event => setTitle(event.target.value)} className="w-full border rounded-lg p-3 mt-1" placeholder="For example, account review meeting" /></label>
          <label className="block text-sm font-medium">Interaction channel<select aria-label="Interaction Channel" disabled={busy} value={channel} onChange={event => setChannel(event.target.value as InteractionChannel)} className="w-full border rounded-lg p-3 mt-1"><option value="INTERNAL_NOTE">Internal agent note</option><option value="IN_PERSON">In-person consultation</option><option value="EMAIL">Staff-entered email note</option><option value="WHATSAPP_MESSAGE">Staff-entered WhatsApp message</option></select></label>
          <label className="block text-sm font-medium">Interaction Notes &amp; Summary<textarea aria-label="Interaction Notes & Summary" aria-describedby={noteHintId} required maxLength={32000} disabled={busy} rows={6} value={text} onChange={event => { setText(event.target.value); setError(''); }} className="w-full border rounded-lg p-3 mt-1" placeholder="Client requests, discussion and possible next steps…" /></label>
          <p id={noteHintId} className="capture-helper">Minimum 8 words. {noteWordCount} {noteWordCount === 1 ? 'word' : 'words'} entered.</p>
        </> : <>
          {method === 'record' && <AudioRecorder recorder={recorder} maxSeconds={300} disabled={busy || files[0]?.status === 'uncertain'} beforeStart={() => { if (files.length && !window.confirm('Replace the selected recording with a new recording?')) return false; setFiles([]); return true; }} />}
          <FilePicker items={files} onChange={setFiles} mode="audio" label="Select audio recording" disabled={busy || recorder.active || files[0]?.status === 'uncertain'} />
          <p className="capture-helper">Record up to 5 minutes or upload audio up to 10 minutes. Listen before uploading, then review the transcript and summary.</p>
          {method === 'upload' && <button type="button" className="task-button task-button-quiet" disabled={busy} onClick={() => switchMethod('record')}>Use the microphone instead</button>}
        </>}
        <div className="capture-footer"><button type="button" className="task-button task-button-quiet" disabled={busy || recorder.active || files[0]?.status === 'uncertain'} onClick={clear}>Discard draft</button><button type="button" data-dialog-cancel className="task-button task-button-secondary" disabled={busy} onClick={close}>Close and keep draft</button><button type="submit" className="task-button task-button-primary" disabled={busy || recorder.active || (method === 'note' ? !title.trim() || noteWordCount < 8 : !files.length || (files[0].duration || 0) > 600)}>{busy ? 'Saving source…' : method === 'note' ? 'Save note for review' : files[0]?.status === 'uncertain' ? 'Check outcome / retry' : 'Upload and transcribe'}</button></div>
      </form>
    </Modal>
  </>;
}
