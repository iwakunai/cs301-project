import React, { useEffect, useRef, useState } from 'react';
import { useApi } from '../../api';
import { uploadMime } from '../../api/mediaMime';
import { EvidenceDocumentType } from '../../types';
import { Alert } from '../../components/UI';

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
  return <div className="space-y-4">
    <Alert type="info">Synthetic local client chat. This does not connect to personal WhatsApp, use a QR code or send external messages. Your staff permissions remain active.</Alert>
    <div className="rounded-xl border border-neutral-200 overflow-hidden">
      <div className="bg-slate-800 text-white p-4"><strong>{client ? `${client.firstName} ${client.lastName}` : 'Loading authorized client…'}</strong><div className="text-sm text-slate-300">{client?.phone} · matched sender for {clientId}</div></div>
      <div className="bg-slate-50 p-4 space-y-3 min-h-40 max-h-72 overflow-y-auto" aria-live="polite">{messages.length === 0 && <p className="text-sm text-neutral-500">Send a client message, a document or a genuine recorded voice note. Accepted messages appear in the CRM interaction list.</p>}{messages.map(message => <div key={message.id} className="ml-8 bg-white rounded-xl border border-neutral-200 p-3 text-sm"><p className="whitespace-pre-wrap break-words">{message.text}</p>{message.files.map(name => <p key={name} className="text-blue-700 break-all mt-1">Attachment: {name}</p>)}<p className={`text-xs mt-2 ${message.status === 'failed' ? 'text-red-700' : 'text-neutral-500'}`}>{message.status === 'accepted' ? `Accepted by CRM · ${message.sourceId}` : message.status === 'sending' ? 'Sending to local provider…' : `Failed · ${message.error}`}</p></div>)}</div>
    </div>
    {error && <Alert type="error">{error}</Alert>}
    <form onSubmit={send} className="space-y-3">
      <label className="block text-sm font-medium">Client message<textarea aria-label="Client chat message" value={text} onChange={event => setText(event.target.value)} disabled={sending} maxLength={16000} rows={3} className="mt-1 w-full border border-neutral-300 rounded-lg p-3" placeholder="Please review my attached documents…" /></label>
      <label className="block text-sm font-medium">Attach documents or audio<input aria-label="Client chat attachments" type="file" multiple disabled={sending || recording || startingRecording} accept="application/pdf,image/png,image/jpeg,image/tiff,audio/wav,audio/x-wav,audio/webm,audio/ogg,audio/mpeg,audio/mp4" onChange={event => { setAttachments(previous => [...previous, ...Array.from(event.target.files || []).map(file => ({ file, documentType: 'PASSPORT' as EvidenceDocumentType }))]); event.target.value = ''; }} className="mt-1 w-full border border-neutral-300 rounded-lg p-2" /></label>
      {attachments.map((item, index) => <div key={`${item.file.name}-${index}`} className="flex flex-wrap items-center gap-2 text-sm"><span className="flex-1 min-w-40 break-all">{item.file.name} · {(item.file.size / 1024).toFixed(1)} KiB</span>{!uploadMime(item.file).startsWith('audio/') && <select aria-label={`Chat document type ${index + 1}`} value={item.documentType} disabled={sending} onChange={event => setAttachments(previous => previous.map((attachment, position) => position === index ? { ...attachment, documentType: event.target.value as EvidenceDocumentType } : attachment))} className="border border-neutral-300 rounded-lg p-2">{types.map(type => <option key={type} value={type}>{type.replaceAll('_', ' ')}</option>)}</select>}<button type="button" disabled={sending} onClick={() => setAttachments(previous => previous.filter((_, position) => position !== index))} className="text-red-700">Remove</button></div>)}
      <div className="flex flex-wrap gap-3"><button type="button" disabled={sending || startingRecording || !client} onClick={recording ? stopRecording : startRecording} className="border border-neutral-300 rounded-lg px-4 py-2 text-sm">{recording ? 'Stop voice recording' : startingRecording ? 'Opening microphone…' : 'Record client voice note'}</button><button disabled={sending || recording || startingRecording || !client} className="bg-blue-600 text-white rounded-lg px-4 py-2 text-sm disabled:opacity-50">{sending ? 'Sending…' : 'Send client message'}</button></div>
      <p className="text-xs text-neutral-500">Voice recording stops after 60 seconds. Five files / 1 MiB combined maximum. Originals are registered privately; audio transcription and document OCR finish asynchronously and require staff review. This conversation display lasts for this open panel; the CRM sources persist.</p>
    </form>
  </div>;
}
