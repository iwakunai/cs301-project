import React, { useEffect, useRef, useState } from 'react';
import { useApi } from '../../api';
import { SubmissionError } from '../../components/files/SubmissionError';
import { Alert, Modal } from '../../components/UI';
import { FilePicker } from '../../components/files/FilePicker';
import { AudioRecorder } from '../../components/files/AudioRecorder';
import { useAudioRecorder } from '../../components/files/useAudioRecorder';
import { CHANNEL_FILE_LIMIT, SelectedFile, fileMime, isAudio, readAttachment } from '../../components/files/fileRules';
import { useDraftGuard } from '../../components/draftGuard';
import { handoffDocument } from '../../components/files/fileHandoff';

export function ChannelIntake({ clientId, clientName, open, chat = false, onClose, onAccepted, onMoveAudio }: {
  clientId: string; clientName: string; open: boolean; chat?: boolean; onClose: () => void;
  onAccepted: (sourceId: string) => void; onMoveAudio: (item: SelectedFile) => boolean;
}) {
  const api = useApi(); const [text, setText] = useState(''); const [title, setTitle] = useState('Synthetic inbound enquiry');
  const [channel, setChannel] = useState<'EMAIL' | 'WHATSAPP_MESSAGE'>('EMAIL'); const [files, setFiles] = useState<SelectedFile[]>([]);
  const [busy, setBusy] = useState(false); const [error, setError] = useState(''); const [outcomes, setOutcomes] = useState<Array<{ id: string; title: string; sourceId: string }>>([]);
  const attempt = useRef<{ signature: string; messageId: string } | null>(null);
  const mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  const total = files.reduce((sum, file) => sum + file.file.size, 0);
  const recorder = useAudioRecorder(file => setFiles(current => [...current, { id: crypto.randomUUID(), file, status: 'selected' }]), 60, Math.max(0, Math.min(900000, CHANNEL_FILE_LIMIT - total)));
  useDraftGuard(!!text || files.length > 0 || recorder.active, busy);
  function close() { if (recorder.active) recorder.stop(recorder.state === 'requesting'); onClose(); }
  function move(item: SelectedFile) {
    if (isAudio(item.file)) { if (onMoveAudio(item)) setFiles(current => current.filter(file => file.id !== item.id)); }
    else { handoffDocument(clientId, item); window.location.hash = `#client/${clientId}/evidence`; }
  }
  async function send(event: React.FormEvent) {
    event.preventDefault(); if (busy || recorder.active) return; setError('');
    if (!text.trim() && !files.length) { setError('Write a message or select a file.'); return; }
    if (total > CHANNEL_FILE_LIMIT || files.length > 5) { setError('Use up to five files and 1 MiB combined. Direct document/audio upload supports larger originals.'); return; }
    if (files.some(item => !isAudio(item.file) && !item.category)) { setError('Choose a document category for each document before receiving the message.'); return; }
    if (files.some(item => (item.duration || 0) > 600)) { setError('Audio transcription supports recordings up to 10 minutes.'); return; }
    const effectiveChannel = chat ? 'WHATSAPP_MESSAGE' : channel;
    const signature = JSON.stringify([effectiveChannel, title, text, files.map(item => [item.id, item.category])]);
    if (attempt.current?.signature !== signature) attempt.current = { signature, messageId: crypto.randomUUID() };
    const messageId = attempt.current.messageId;
    setBusy(true);
    try {
      const attachments = await Promise.all(files.map(async item => ({ fileName: item.file.name, mimeType: fileMime(item.file), documentType: item.category || 'BANK_STATEMENT' as const, dataBase64: await readAttachment(item.file) })));
      if (!mounted.current) return;
      const result = await api.receiveChannelDemo(clientId, { channel: effectiveChannel, title: chat ? 'Synthetic client chat message' : title.trim(), text: text.trim() || 'Synthetic client attachment submission.', attachments, messageId });
      if (!mounted.current) return;
      setOutcomes(current => [...current, { id: messageId, title: chat ? text.trim() || 'Attachment submission' : title, sourceId: result.id }]);
      setText(''); setFiles([]); attempt.current = null; onAccepted(result.id);
    } catch (failure: any) { if (mounted.current) setError(failure.message || 'The message outcome was not confirmed. Your draft was kept. Retrying unchanged content reuses the message identity.'); }
    finally { if (mounted.current) setBusy(false); }
  }
  return <>
    {!open && (text || files.length > 0) && <div className="capture-context">Unsaved {chat ? 'simulator' : 'inbound message'} draft kept for this client.</div>}
    <Modal isOpen={open} onClose={close} busy={busy} unsavedChanges={recorder.active} discardMessage="Stop recording and keep this draft before closing?" title={chat ? 'Client chat simulator' : 'Simulate a synthetic inbound message'} description="Local demo tools. No external email or WhatsApp message is sent." maxWidth="max-w-2xl">
      <form onSubmit={send} className="space-y-4">
        <div className="capture-context"><strong>{clientName}</strong><span className="block text-xs">{clientId} · Synthetic inbound intake</span></div>
        {outcomes.length > 0 && <div role="status" className="space-y-2">{outcomes.map(item => <p key={item.id}>Accepted by CRM · awaiting review: {item.title}<span className="block text-xs break-all">Source {item.sourceId}</span></p>)}</div>}
        <SubmissionError message={error} title="Message needs attention" />
        {!chat && <><label className="block text-sm font-medium">Inbound channel<select value={channel} disabled={busy || recorder.active} onChange={event => setChannel(event.target.value as typeof channel)} className="w-full border rounded-lg p-3 mt-1"><option value="EMAIL">Synthetic email</option><option value="WHATSAPP_MESSAGE">Synthetic WhatsApp message</option></select></label><label className="block text-sm font-medium">Message title<input required maxLength={200} value={title} disabled={busy} onChange={event => setTitle(event.target.value)} className="w-full border rounded-lg p-3 mt-1" /></label></>}
        <label className="block text-sm font-medium">{chat ? 'Client message' : 'Synthetic message text'}<textarea aria-label={chat ? 'Client chat message' : 'Synthetic message text'} disabled={busy} maxLength={16000} rows={4} value={text} onChange={event => setText(event.target.value)} className="w-full border rounded-lg p-3 mt-1" /></label>
        <FilePicker items={files} onChange={setFiles} mode="mixed" multiple maxFiles={5} combinedLimit={CHANNEL_FILE_LIMIT} label={chat ? 'Client chat attachments' : 'Inbound message attachments'} disabled={busy || recorder.active} onMoveFile={move} />
        <AudioRecorder recorder={recorder} maxSeconds={60} disabled={busy || files.length >= 5 || total >= CHANNEL_FILE_LIMIT - 4096} />
        <p className="capture-helper">Documents enter evidence review; audio enters transcription. Accepted sources remain unapproved. This message history is temporary; saved CRM sources persist.</p>
        <div className="capture-footer"><button type="button" disabled={busy || recorder.active} className="task-button task-button-quiet" onClick={() => { if (window.confirm('Discard this unsaved message and its selected attachments?')) { setText(''); setFiles([]); setError(''); attempt.current = null; } }}>Discard draft</button><button type="button" data-dialog-cancel disabled={busy} className="task-button task-button-secondary" onClick={close}>Close and keep draft</button><button type="submit" disabled={busy || recorder.active || total > CHANNEL_FILE_LIMIT || files.some(item => !isAudio(item.file) && !item.category) || (!text.trim() && !files.length)} className="task-button task-button-primary">{busy ? 'Receiving message…' : chat ? 'Send client message' : 'Receive synthetic message'}</button></div>
      </form>
    </Modal>
  </>;
}
