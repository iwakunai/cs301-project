import React, { useEffect, useRef, useState } from 'react';
import { useApi } from '../../api';
import { uploadMime } from '../../api/mediaMime';
import { EvidenceDocumentType } from '../../types';
import { Alert, EmptyState, StatusBadge } from '../../components/UI';
import { MessageSquare, Mic, Paperclip, Send, Trash2, Loader2, CheckCircle2, AlertCircle, ShieldCheck } from 'lucide-react';
import './workspace.css';

type Attachment = { file: File; documentType: EvidenceDocumentType };
type Bubble = { id: string; text: string; files: string[]; status: 'sending' | 'accepted' | 'failed'; sourceId?: string; error?: string };
const types: EvidenceDocumentType[] = ['PASSPORT', 'IDENTITY_CARD', 'PROOF_OF_ADDRESS', 'BANK_STATEMENT', 'INCORPORATION_DOC', 'PAYSLIP', 'SOURCE_OF_WEALTH_DECLARATION', 'BROKERAGE_STATEMENT', 'PROPERTY_SALE_DOC', 'BUSINESS_OWNERSHIP_DOC', 'COMPANY_FINANCIAL_STATEMENT', 'INHERITANCE_GIFT_DOC', 'EMPLOYER_LETTER'];

export function ClientChatSimulator({ clientId, onAccepted }: { clientId: string; onAccepted: () => void }) {
  const api = useApi();
  const [client, setClient] = useState<{ firstName: string; lastName: string; phone: string } | null>(null);
  const [text, setText] = useState('');
  const [attachments, setAttachments] = useState<Attachment[]>([]);
  const [messages, setMessages] = useState<Bubble[]>([]);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const [recording, setRecording] = useState(false);
  const [startingRecording, setStartingRecording] = useState(false);
  const recorder = useRef<MediaRecorder | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    api.getClient(clientId).then(setClient).catch(e => setError(e.message));
    return () => { mounted.current = false; if (timer.current) clearTimeout(timer.current); if (recorder.current?.state === 'recording') recorder.current.stop(); stream.current?.getTracks().forEach(track => track.stop()); };
  }, [api, clientId]);
  function stopRecording() { if (recorder.current?.state === 'recording') recorder.current.stop(); }
  async function startRecording() {
    if (startingRecording || recording) return;
    setStartingRecording(true); setError('');
    try {
      if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) throw new Error('Microphone recording is unavailable. Attach an audio file instead.');
      const captured = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!mounted.current) { captured.getTracks().forEach(track => track.stop()); return; }
      stream.current = captured;
      const mimeType = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/mp4'].find(type => MediaRecorder.isTypeSupported(type));
      if (!mimeType) throw new Error('This browser cannot record a supported audio format.');
      const active = new MediaRecorder(captured, { mimeType, audioBitsPerSecond: 32000 });
      recorder.current = active; const chunks: Blob[] = []; let bytes = 0;
      active.ondataavailable = event => { if (event.data.size) { chunks.push(event.data); bytes += event.data.size; if (bytes > 900000 && active.state === 'recording') active.stop(); } };
      active.onstop = () => {
        if (timer.current) clearTimeout(timer.current);
        captured.getTracks().forEach(track => track.stop());
        if (!mounted.current) return;
        setRecording(false);
        const blob = new Blob(chunks, { type: mimeType.split(';')[0] });
        if (!blob.size) { setError('No audio was recorded.'); return; }
        const extension = mimeType.includes('ogg') ? 'ogg' : mimeType.includes('mp4') ? 'm4a' : 'webm';
        setAttachments(previous => [...previous, { file: new File([blob], `synthetic-client-voice-${Date.now()}.${extension}`, { type: blob.type }), documentType: 'BANK_STATEMENT' }]);
      };
      active.start(500); setRecording(true); timer.current = setTimeout(() => active.state === 'recording' && active.stop(), 60000);
    } catch (e: any) { stream.current?.getTracks().forEach(track => track.stop()); setError(e.message || 'Microphone permission was denied.'); }
    finally { if (mounted.current) setStartingRecording(false); }
  }
  async function send(event: React.FormEvent) {
    event.preventDefault(); setError('');
    if (recording || startingRecording || !client || sending) return;
    if (!text.trim() && !attachments.length) { setError('Write a message or attach a file.'); return; }
    if (attachments.length > 5 || attachments.reduce((n, item) => n + item.file.size, 0) > 1048576) { setError('Maximum five attachments and 1 MiB combined. Use direct upload for larger files.'); return; }
    const audio = attachments.some(item => uploadMime(item.file).startsWith('audio/'));
    const body = text.trim() || (audio ? 'Synthetic client voice message; transcribe attached audio.' : 'Synthetic client document submission.');
    const id = crypto.randomUUID();
    setSending(true); setMessages(previous => [...previous, { id, text: body, files: attachments.map(item => item.file.name), status: 'sending' }]);
    try {
      const files = await Promise.all(attachments.map(async ({ file, documentType }) => ({ fileName: file.name, mimeType: uploadMime(file), documentType, dataBase64: await new Promise<string>((resolve, reject) => { const reader = new FileReader(); reader.onload = () => resolve(String(reader.result).split(',')[1]); reader.onerror = () => reject(new Error('Attachment could not be read.')); reader.readAsDataURL(file); }) })));
      const result = await api.receiveChannelDemo(clientId, { channel: 'WHATSAPP_MESSAGE', title: 'Synthetic client chat message', text: body, attachments: files });
      if (mounted.current) { setMessages(previous => previous.map(message => message.id === id ? { ...message, status: 'accepted', sourceId: result.id } : message)); setText(''); setAttachments([]); onAccepted(); }
    } catch (e: any) { if (mounted.current) setMessages(previous => previous.map(message => message.id === id ? { ...message, status: 'failed', error: e.message || 'Message was not accepted.' } : message)); }
    finally { if (mounted.current) setSending(false); }
  }
  const totalBytes = attachments.reduce((total, attachment) => total + attachment.file.size, 0);
  return <div className="interaction-chat-workspace">
    <Alert type="info" title="Synthetic client intake">Send fictional incoming messages into this local CRM. This simulator has no external WhatsApp connection; your staff permissions and client ownership checks remain active.</Alert>
    <div className="interaction-chat-thread">
      <header><div className="interaction-chat-avatar"><MessageSquare size={21} aria-hidden="true" /></div><div className="min-w-0 flex-1"><strong>{client ? `${client.firstName} ${client.lastName}` : 'Loading authorized client…'}</strong><p>{client?.phone || 'Authorizing client context'}</p></div><StatusBadge status="LOCAL SIMULATOR" variant="neutral" /></header>
      <div className="interaction-chat-messages" aria-live="polite" aria-label="Synthetic message outcomes">{messages.length === 0 && <EmptyState icon={<MessageSquare size={24} />} title="Capture a synthetic conversation" description="Submit a client message, document or recorded voice note. Accepted sources appear in Interactions for staff review." />}{messages.map(message => <article key={message.id} className={`interaction-chat-bubble interaction-chat-${message.status}`}><p className="whitespace-pre-wrap break-words">{message.text}</p>{message.files.map(name => <p key={name} className="interaction-chat-file"><Paperclip size={13} aria-hidden="true" />{name}</p>)}<footer>{message.status === 'accepted' ? <><CheckCircle2 size={14} aria-hidden="true" />Accepted by CRM · awaiting staff review</> : message.status === 'sending' ? <><Loader2 size={14} className="animate-spin" aria-hidden="true" />Sending to local provider…</> : <><AlertCircle size={14} aria-hidden="true" />Not accepted · {message.error}</>}</footer>{message.sourceId && <details><summary>Saved source reference</summary><p className="break-all">{message.sourceId}</p></details>}</article>)}</div>
    </div>
    {error && <Alert type="error">{error}</Alert>}
    <form onSubmit={send} className="interaction-chat-composer space-y-3">
      <label className="block text-sm font-medium">Client message<textarea aria-label="Client chat message" value={text} onChange={event => setText(event.target.value)} disabled={sending} maxLength={16000} rows={3} className="mt-1 w-full border border-neutral-300 rounded-lg p-3" placeholder="Please review my attached documents…" /></label>
      <label className="block text-sm font-medium">Attach documents or audio <span className="font-normal text-neutral-500">(optional)</span><input aria-label="Client chat attachments" type="file" multiple disabled={sending || recording || startingRecording} accept="application/pdf,image/png,image/jpeg,image/tiff,audio/wav,audio/x-wav,audio/webm,audio/ogg,audio/mpeg,audio/mp4" onChange={event => { setAttachments(previous => [...previous, ...Array.from(event.target.files || []).map(file => ({ file, documentType: 'PASSPORT' as EvidenceDocumentType }))]); event.target.value = ''; }} className="mt-1 w-full border border-neutral-300 rounded-lg p-2" /></label>
      {attachments.length > 0 && <p className={`text-xs ${attachments.length > 5 || totalBytes > 1048576 ? 'text-rose-700 font-semibold' : 'text-neutral-500'}`}>{attachments.length} of 5 attachments · {(totalBytes / 1024).toFixed(1)} of 1,024 KiB combined</p>}
      {attachments.map((item, index) => <div key={`${item.file.name}-${index}`} className="interaction-chat-attachment"><Paperclip size={16} aria-hidden="true" /><span className="flex-1 min-w-0 break-all">{item.file.name}<small>{(item.file.size / 1024).toFixed(1)} KiB</small></span>{!uploadMime(item.file).startsWith('audio/') && <select aria-label={`Chat document type ${index + 1}`} value={item.documentType} disabled={sending} onChange={event => setAttachments(previous => previous.map((attachment, position) => position === index ? { ...attachment, documentType: event.target.value as EvidenceDocumentType } : attachment))} className="border border-neutral-300 rounded-lg p-2">{types.map(type => <option key={type} value={type}>{type.replaceAll('_', ' ')}</option>)}</select>}<button aria-label={`Remove attachment ${item.file.name}`} type="button" disabled={sending} onClick={() => setAttachments(previous => previous.filter((_, position) => position !== index))} className="task-button task-button-quiet text-red-700"><Trash2 size={15} />Remove</button></div>)}
      {recording && <p role="status" className="interaction-recording-notice"><Mic size={15} aria-hidden="true" />Microphone recording is active. Stop recording to attach and review the voice note.</p>}
      <div className="interaction-chat-composer-actions"><button type="button" disabled={sending || startingRecording || !client} onClick={recording ? stopRecording : startRecording} className="task-button task-button-secondary"><Mic size={16} />{recording ? 'Stop voice recording' : startingRecording ? 'Opening microphone…' : 'Record client voice note'}</button><button disabled={sending || recording || startingRecording || !client} className="task-button task-button-primary">{sending ? <Loader2 size={16} className="animate-spin" /> : <Send size={16} />}{sending ? 'Sending…' : 'Send client message'}</button></div>
      <div className="interaction-chat-guidance"><ShieldCheck size={16} className="shrink-0" aria-hidden="true" /><p>Five files / 1 MiB maximum; voice recording stops after 60 seconds. Originals are registered privately. OCR and transcription run asynchronously and need staff review. This panel's conversation display is temporary; saved CRM sources persist.</p></div>
    </form>
  </div>;
}
