import React, { useEffect, useId, useRef, useState } from 'react';
import { BrandTip } from '../Feedback';
import { FileText, Upload, X } from 'lucide-react';
import { EvidenceDocumentType } from '../../types';
import { AUDIO_ACCEPT, DOCUMENT_ACCEPT, DOCUMENT_CATEGORIES, DIRECT_FILE_LIMIT, SelectedFile, clockTime, fileMime, fileSize, isAudio, selectionError } from './fileRules';
import './files.css';

function FilePreview({ item, onDuration }: { item: SelectedFile; onDuration?: (id: string, duration: number) => void }) {
  const [url, setUrl] = useState('');
  const preview = useRef<HTMLElement | null>(null);
  const [unavailable, setUnavailable] = useState(false);
  useEffect(() => { const local = URL.createObjectURL(new Blob([item.file], { type: fileMime(item.file) })); setUrl(local); setUnavailable(false); return () => URL.revokeObjectURL(local); }, [item.file]);
  useEffect(() => { if (url) preview.current?.closest('.file-card')?.scrollIntoView({ block: 'nearest' }); }, [url]);
  const mime = fileMime(item.file);
  if (!url) return <p className="capture-helper">Preparing local preview…</p>;
  if (isAudio(item.file)) return <div ref={element => { preview.current = element; }} className="file-preview"><audio aria-label={`Preview ${item.file.name}`} controls preload="metadata" src={url} onError={() => setUnavailable(true)} onLoadedMetadata={event => { const duration = event.currentTarget.duration; if (Number.isFinite(duration)) onDuration?.(item.id, duration); }} />{item.duration !== undefined && <p>{clockTime(item.duration)} duration{item.duration > 600 ? ' · exceeds the 10-minute transcription limit' : ''}</p>}{unavailable && <p>This browser could not preview the recording. The server will check the original format and duration.</p>}</div>;
  return <details ref={element => { preview.current = element; }} className="file-preview"><summary>Preview selected document</summary>{mime === 'image/png' || mime === 'image/jpeg' ? <img src={url} alt={`Selected document: ${item.file.name}`} onError={() => setUnavailable(true)} /> : mime === 'application/pdf' ? <><iframe sandbox="" src={url} title={`Preview ${item.file.name}`} /><p>If the PDF preview is unavailable, use the local preview link below.</p></> : <p>TIFF preview depends on your browser. Open the local original to inspect it.</p>}{unavailable && <p>Preview unavailable. Inspect the original before submitting.</p>}<a href={url} target="_blank" rel="noopener noreferrer">Open local preview in a new tab</a></details>;
}

export function FilePicker({ items, onChange, mode, multiple = false, disabled = false, maxFiles = 1, maxBytes = DIRECT_FILE_LIMIT, combinedLimit, label, suggestedCategory, onMoveFile }: {
  items: SelectedFile[]; onChange: React.Dispatch<React.SetStateAction<SelectedFile[]>>; mode: 'audio' | 'documents' | 'mixed';
  multiple?: boolean; disabled?: boolean; maxFiles?: number; maxBytes?: number; combinedLimit?: number; label: string;
  suggestedCategory?: EvidenceDocumentType; onMoveFile?: (item: SelectedFile) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const hintId = useId(); const errorId = useId();
  const [messages, setMessages] = useState<string[]>([]); const [dragging, setDragging] = useState(false);
  function choose(files: File[]) {
    if (disabled || !files.length) return;
    let next = multiple ? [...items] : [];
    const errors: string[] = [];
    for (const file of files) {
      const error = selectionError(file, mode, maxBytes);
      if (error) { errors.push(`${file.name}: ${error}`); continue; }
      if (next.some(item => item.file.name === file.name && item.file.size === file.size && item.file.lastModified === file.lastModified)) { errors.push(`${file.name}: This appears to be selected already. The existing selection was kept.`); continue; }
      if (next.length >= maxFiles) { errors.push(`Select up to ${maxFiles} ${maxFiles === 1 ? 'file' : 'files'} at a time. ${file.name} was not added.`); continue; }
      next.push({ id: crypto.randomUUID(), file, category: isAudio(file) ? undefined : suggestedCategory, status: 'selected' });
    }
    // An invalid replacement must not erase a valid selection.
    if (next.length || multiple) onChange(next);
    setMessages(errors);
  }
  const total = items.reduce((sum, item) => sum + item.file.size, 0);
  return <div className="file-selector">
    <div className={`file-drop-zone ${dragging ? 'is-dragging' : ''}`} onDragOver={event => { event.preventDefault(); if (!disabled) setDragging(true); }} onDragLeave={() => setDragging(false)} onDrop={event => { event.preventDefault(); setDragging(false); choose(Array.from(event.dataTransfer.files)); }}>
      <Upload size={24} aria-hidden="true" /><strong>{label}</strong>
      <button type="button" disabled={disabled} className="task-button task-button-secondary" onClick={() => input.current?.click()} aria-describedby={`${hintId} ${messages.length ? errorId : ''}`}>{items.length ? multiple ? 'Add more files' : 'Replace file' : mode === 'audio' ? 'Choose audio file' : mode === 'mixed' ? 'Choose attachments' : 'Choose documents'}</button>
      <input ref={input} className="file-native-input" aria-label={label} tabIndex={-1} type="file" multiple={multiple} disabled={disabled} accept={mode === 'audio' ? AUDIO_ACCEPT : mode === 'documents' ? DOCUMENT_ACCEPT : `${DOCUMENT_ACCEPT},${AUDIO_ACCEPT}`} onChange={event => { choose(Array.from(event.target.files || [])); event.target.value = ''; }} />
      <p id={hintId}>{mode === 'audio' ? 'MP3, M4A, WAV, FLAC, WebM or Ogg' : mode === 'documents' ? 'PDF, TIFF, JPEG or PNG' : 'PDF, TIFF, JPEG, PNG or supported audio'} · {fileSize(maxBytes)} per file{multiple ? ` · up to ${maxFiles} files` : ''}{combinedLimit ? ` · ${fileSize(combinedLimit)} combined` : ''}</p>
      <small>Or drop {multiple ? 'files' : 'a file'} here. Selecting does not upload.</small>
    </div>
    {messages.length > 0 && <div id={errorId} role="alert" className="file-errors">{messages.map((message, index) => <p key={index}>{message}</p>)}</div>}
    {multiple && items.length > 0 && <p className="file-selection-total">{items.length} of {maxFiles} files · {fileSize(total)}{combinedLimit ? ` of ${fileSize(combinedLimit)} combined` : ' selected'}</p>}
    {combinedLimit && total > combinedLimit && <p className="file-errors" role="alert">The combined size exceeds {fileSize(combinedLimit)}. Remove a file or use direct upload for larger originals.</p>}
    <div className="file-selection-list">{items.map(item => {
      const locked = disabled || ['uploading', 'saved', 'uncertain'].includes(item.status || '');
      return <article key={item.id} className="file-card">
        <div className="file-card-heading"><FileText size={20} aria-hidden="true" /><div><strong>{item.file.name}</strong><span>{fileSize(item.file.size)} · {isAudio(item.file) ? 'Audio recording' : 'Document'}{item.status === 'saved' ? ' · Original saved' : item.status === 'uncertain' ? ' · Acceptance not confirmed' : ''}</span></div><button type="button" disabled={locked} className="task-button task-button-quiet" aria-label={`Remove ${item.file.name}`} onClick={() => onChange(items.filter(file => file.id !== item.id))}><X size={16} />Remove</button></div>
        {!isAudio(item.file) && <label className="file-category-label">Document category<select aria-label={`Document category for ${item.file.name}`} disabled={locked} value={item.category || ''} onChange={event => onChange(items.map(file => file.id === item.id ? { ...file, category: event.target.value as EvidenceDocumentType || undefined, registration: undefined, status: 'selected', error: undefined } : file))}><option value="">Choose document category</option>{DOCUMENT_CATEGORIES.map(([value, text]) => <option key={value} value={value}>{text}</option>)}</select></label>}
        <FilePreview item={item} onDuration={(id, duration) => { if (item.duration !== duration) onChange(current => current.map(file => file.id === id ? { ...file, duration } : file)); }} />
        {item.duration !== undefined && item.duration > 600 && <p role="alert" className="file-errors">Choose a recording up to 10 minutes. Keep the original unchanged and select an appropriate recording.</p>}
        {item.status === 'uploading' && <><div role="status"><span>{item.progress === undefined ? 'Preparing original upload…' : item.progress === 100 ? 'Transfer complete. Awaiting server acceptance…' : `Uploading original · ${item.progress}%`}</span><progress max={100} value={item.progress} aria-label={`Upload progress for ${item.file.name}`} /></div><BrandTip context="upload" /></>}
        {item.error && <p role="alert" className="file-errors">{item.error}</p>}
        {onMoveFile && !locked && <button type="button" className="task-button task-button-quiet" onClick={() => onMoveFile(item)}>Use {isAudio(item.file) ? 'audio' : 'document'} upload instead</button>}
      </article>;
    })}</div>
  </div>;
}
