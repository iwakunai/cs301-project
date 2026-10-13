import React, { useState, useEffect, useRef } from 'react';
import { useApi } from '../../api';
import { uploadMime } from '../../api/mediaMime';
import { useAuth } from '../../auth/AuthContext';
import {
  InteractionSource,
  InteractionChannel,
  AiProposal,
  ApprovedInteraction,
  EvidenceDocumentType
} from '../../types';
import { ClientChatSimulator } from './ClientChatSimulator';
import { AiProposalReview } from './AiProposalReview';
import { StatusBadge, Modal, Alert, PageHeader, SectionHeader, EmptyState, Skeleton } from '../../components/UI';
import './workspace.css';
import {
  MessageSquare,
  Mic,
  Mail,
  FileText,
  Sparkles,
  CheckCircle2,
  Clock,
  Plus,
  Upload,
  RefreshCw,
  Loader2,
  ChevronRight,
  Headphones,
  Check,
  Search,
  ArrowRight,
  ShieldCheck
} from 'lucide-react';
interface InteractionsTabProps {
  clientId: string;
  onClientChanged?: () => void;
}
export const InteractionsTab: React.FC<InteractionsTabProps> = ({ clientId, onClientChanged }) => {
  const api = useApi();
  const { role } = useAuth();
  const [sources, setSources] = useState<InteractionSource[]>([]);
  const [approvedInteractions, setApprovedInteractions] = useState<ApprovedInteraction[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successNotice, setSuccessNotice] = useState<string | null>(null);
  const [workspaceView, setWorkspaceView] = useState<'sources' | 'timeline'>('sources');
  const [sourceFilter, setSourceFilter] = useState<'all' | 'ready' | 'processing' | 'failed'>('all');
  const [sourceSearch, setSourceSearch] = useState('');
  const [manualSource, setManualSource] = useState<InteractionSource | null>(null);
  const [manualSummary, setManualSummary] = useState('');
  const [savingManual, setSavingManual] = useState(false);
  const saveManual = async (event: React.FormEvent) => {
    event.preventDefault(); if (!manualSource) return; setSavingManual(true);
    try { const client = await api.getClient(clientId); await api.manualSourceDecision(clientId, manualSource.id, 'APPROVE', manualSummary, [], manualSource.version, client.version); setManualSource(null); setManualSummary(''); await fetchData(); }
    catch (error: any) { setErrorMessage(error.message || 'Manual decision could not be saved.'); }
    finally { setSavingManual(false); }
  };
  // Active AI proposal being reviewed
  const [activeProposal, setActiveProposal] = useState<AiProposal | null>(null);
  const [activeSourceForProposal, setActiveSourceForProposal] = useState<InteractionSource | null>(null);
  // Polling state for AI generation
  const [pollingJobId, setPollingJobId] = useState<string | null>(null);
  const [pollingProgress, setPollingProgress] = useState<number>(0);
  // Manual Note Modal
  const [isNoteModalOpen, setIsNoteModalOpen] = useState<boolean>(false);
  const [noteTitle, setNoteTitle] = useState<string>('');
  const [noteContent, setNoteContent] = useState<string>('');
  const [noteChannel, setNoteChannel] = useState<InteractionChannel>('INTERNAL_NOTE');
  const [isSubmittingNote, setIsSubmittingNote] = useState<boolean>(false);
  const [chatOpen, setChatOpen] = useState(false);
  const [channelOpen, setChannelOpen] = useState(false);
  const [demoChannel, setDemoChannel] = useState<'EMAIL' | 'WHATSAPP_MESSAGE'>('EMAIL');
  const [demoTitle, setDemoTitle] = useState('Synthetic inbound enquiry');
  const [demoText, setDemoText] = useState('');
  const [demoAttachments, setDemoAttachments] = useState<Array<{ file: File; documentType: EvidenceDocumentType }>>([]);
  const [sendingDemo, setSendingDemo] = useState(false);
  const [demoError, setDemoError] = useState('');
  async function receiveDemo(event: React.FormEvent) {
    event.preventDefault(); setDemoError(''); setSendingDemo(true);
    try {
      if (demoAttachments.length > 5 || demoAttachments.reduce((total, item) => total + item.file.size, 0) > 1024 * 1024) throw new Error('Use at most five attachments with a combined size of 1 MiB. Upload larger evidence through Documents / Onboarding.');
      const attachments = await Promise.all(demoAttachments.map(async ({ file, documentType }) => {
        const dataBase64 = await new Promise<string>((resolve, reject) => { const reader = new FileReader(); reader.onload = () => resolve(String(reader.result).split(',')[1]); reader.onerror = () => reject(new Error('An attachment could not be read.')); reader.readAsDataURL(file); });
        return { fileName: file.name, mimeType: uploadMime(file), documentType, dataBase64 };
      }));
      await api.receiveChannelDemo(clientId, { channel: demoChannel, title: demoTitle, text: demoText, attachments });
      setChannelOpen(false); setDemoText(''); setDemoAttachments([]); setSuccessNotice('Synthetic inbound message accepted through the real local channel adapter.'); await fetchData();
    } catch (error: any) { setDemoError(error.message || 'The synthetic message was not accepted.'); }
    finally { setSendingDemo(false); }
  }
  // Audio Upload Modal
  const [isAudioModalOpen, setIsAudioModalOpen] = useState<boolean>(false);
  const [audioFile, setAudioFile] = useState<File | null>(null);
  const [isUploadingAudio, setIsUploadingAudio] = useState<boolean>(false);
  const [recording, setRecording] = useState(false);
  const [requestingMicrophone, setRequestingMicrophone] = useState(false);
  const [audioPreviewUrl, setAudioPreviewUrl] = useState('');
  const recorder = useRef<MediaRecorder | null>(null);
  const recordingRequest = useRef(0);
  const recordingTimer = useRef<number | undefined>(undefined);
  function stopRecording(discard = false) {
    if (discard) recordingRequest.current++;
    window.clearTimeout(recordingTimer.current);
    const active = recorder.current;
    if (active) {
      if (discard) active.onstop = null;
      if (active.state !== 'inactive') active.stop();
      active.stream.getTracks().forEach(track => track.stop());
    }
    recorder.current = null; setRecording(false); setRequestingMicrophone(false);
  }
  async function startRecording() {
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) { setErrorMessage('Microphone recording is unavailable in this browser. Upload an audio file instead.'); return; }
    const attempt = ++recordingRequest.current; setRequestingMicrophone(true);
    let stream: MediaStream | null = null;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (attempt !== recordingRequest.current) { stream.getTracks().forEach(track => track.stop()); return; }
      const mimeType = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/mp4'].find(type => MediaRecorder.isTypeSupported(type));
      if (!mimeType) throw new Error('No supported recording format is available. Upload a WAV, MP3 or M4A file instead.');
      const active = new MediaRecorder(stream, { mimeType });
      const chunks: BlobPart[] = [];
      active.ondataavailable = event => { if (event.data.size) chunks.push(event.data); };
      active.onstop = () => {
        const type = active.mimeType.split(';')[0];
        const extension = type === 'audio/ogg' ? 'ogg' : type === 'audio/mp4' ? 'm4a' : 'webm';
        setAudioFile(new File(chunks, `synthetic-meeting-${Date.now()}.${extension}`, { type }));
      };
      active.onerror = () => { setErrorMessage('Recording failed. Upload an audio file or try recording again.'); stopRecording(true); };
      recorder.current = active; active.start(); setAudioFile(null); setRecording(true);
      recordingTimer.current = window.setTimeout(() => stopRecording(), 5 * 60 * 1000);
    } catch (error: any) { stream?.getTracks().forEach(track => track.stop()); setErrorMessage(error.message || 'Microphone permission was denied. Upload an audio file instead.'); }
    finally { if (attempt === recordingRequest.current) setRequestingMicrophone(false); }
  }
  useEffect(() => { if (!isAudioModalOpen) { stopRecording(true); setAudioFile(null); } return () => stopRecording(true); }, [isAudioModalOpen]);
  useEffect(() => {
    if (!audioFile) { setAudioPreviewUrl(''); return; }
    const url = URL.createObjectURL(audioFile); setAudioPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [audioFile]);
  const fetchData = async () => {
    setIsLoading(true);
    setErrorMessage(null);
    try {
      const [srcs, approved] = await Promise.all([
        api.listInteractionSources(clientId),
        api.listApprovedInteractions(clientId)
      ]);
      setSources(srcs);
      setApprovedInteractions(approved);
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to load interactions.');
    } finally {
      setIsLoading(false);
    }
  };
  useEffect(() => {
    fetchData();
  }, [clientId]);
  useEffect(() => {
    if (!sources.some(source => ['AI_REQUESTED','GENERATING'].includes(source.aiStatus) || ['PENDING','RUNNING'].includes(source.transcriptionStatus || ''))) return;
    let checks = 0;
    const timer = window.setInterval(async () => {
      if (++checks > 150) { window.clearInterval(timer); setErrorMessage('Processing continues on the server. Refresh later to check the result.'); return; }
      try { const updated = await api.listInteractionSources(clientId); setSources(updated); }
      catch (error: any) { window.clearInterval(timer); setErrorMessage(error.message || 'Source status could not be retrieved.'); }
    }, 2000);
    return () => window.clearInterval(timer);
  }, [clientId, sources.map(source => `${source.id}:${source.aiStatus}:${source.transcriptionStatus}`).join(',')]);
  // Poll durable server job state
  useEffect(() => {
    if (!pollingJobId) return;
    let checks = 0;
    const interval = setInterval(async () => {
      if (++checks > 150) { clearInterval(interval); setPollingJobId(null); setErrorMessage('The job is still processing. Refresh later to check its saved status.'); return; }
      try {
        const job = await api.getInteractionJob(clientId, pollingJobId);
        setPollingProgress(job.progressPercent);
        if (job.status === 'COMPLETED' && job.proposalId) {
          clearInterval(interval);
          setPollingJobId(null);
          // Fetch proposal
          const prop = await api.getAiProposal(clientId, job.proposalId);
          setActiveProposal(prop);
          fetchData();
        } else if (job.status === 'FAILED') {
          clearInterval(interval);
          setPollingJobId(null);
          setErrorMessage('AI extraction job encountered a worker processing error.');
        }
      } catch (err: any) {
        setErrorMessage(err.message || 'Job status could not be retrieved. Refresh to retry.');
        clearInterval(interval);
        setPollingJobId(null);
      }
    }, 800);
    return () => clearInterval(interval);
  }, [pollingJobId, clientId]);
  const handleTriggerAiJob = async (source: InteractionSource) => {
    setErrorMessage(null);
    try {
      const client = await api.getClient(clientId);
      const jobAccepted = await api.queueAiJob(clientId, source.id, source.version, client.version);
      setPollingJobId(jobAccepted.jobId);
      setActiveSourceForProposal(source);
      setPollingProgress(0);
      fetchData();
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to queue AI processing job.');
    }
  };
  const handleOpenProposal = async (source: InteractionSource) => {
    if (!source.aiProposalId) return;
    try {
      const prop = await api.getAiProposal(clientId, source.aiProposalId);
      setActiveProposal(prop);
      setActiveSourceForProposal(source);
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to load proposal details.');
    }
  };
  const handleCreateNote = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSubmittingNote(true);
    setErrorMessage(null);
    try {
      await api.createInteractionSource(clientId, {
        channel: noteChannel,
        title: noteTitle,
        rawContent: noteContent
      });
      setIsNoteModalOpen(false);
      setNoteTitle('');
      setNoteContent('');
      setSuccessNotice('Interaction note captured successfully.');
      fetchData();
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to save note.');
    } finally {
      setIsSubmittingNote(false);
    }
  };
  const handleAudioUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsUploadingAudio(true);
    setErrorMessage(null);
    try {
      if (!audioFile) throw new Error('Choose an audio recording first.');
      const registration = await api.registerAudioUpload(clientId, audioFile.name, audioFile.size, uploadMime(audioFile) || 'audio/mpeg');
      await api.uploadFile(registration, audioFile);
      setIsAudioModalOpen(false);
      setSuccessNotice('Audio recording uploaded. Transcription is queued; refresh to see its progress.');
      fetchData();
    } catch (err: any) {
      setErrorMessage(err.message || 'Audio registration failed.');
    } finally {
      setIsUploadingAudio(false);
    }
  };
  const readyCount = sources.filter(source => source.aiStatus === 'PROPOSAL_READY').length;
  const processingCount = sources.filter(source => ['AI_REQUESTED', 'GENERATING'].includes(source.aiStatus) || ['PENDING', 'RUNNING'].includes(source.transcriptionStatus || '')).length;
  const failedCount = sources.filter(source => source.aiStatus === 'FAILED' || source.transcriptionStatus === 'FAILED').length;
  const visibleSources = sources.filter(source => {
    const matchesFilter = sourceFilter === 'all' ||
      (sourceFilter === 'ready' && source.aiStatus === 'PROPOSAL_READY') ||
      (sourceFilter === 'processing' && (['AI_REQUESTED', 'GENERATING'].includes(source.aiStatus) || ['PENDING', 'RUNNING'].includes(source.transcriptionStatus || ''))) ||
      (sourceFilter === 'failed' && (source.aiStatus === 'FAILED' || source.transcriptionStatus === 'FAILED'));
    return matchesFilter && `${source.title} ${source.channel} ${source.transcribedText || source.rawContent}`.toLowerCase().includes(sourceSearch.toLowerCase());
  });
  const displayDate = (value: string) => new Intl.DateTimeFormat('en-SG', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Singapore' }).format(new Date(value));

  return (
    <div className="space-y-6">
      <PageHeader eyebrow="Relationship workspace" title="Interactions & AI" description="Capture conversations, review source-backed drafts and maintain the approved relationship record." actions={<button onClick={() => setIsNoteModalOpen(true)} className="task-button task-button-primary"><Plus size={16} />Capture note</button>} />
      {/* Notifications */}
      {errorMessage && (
        <Alert type="error" title="Interaction Error" onDismiss={() => setErrorMessage(null)}>
          {errorMessage}
        </Alert>
      )}
      {successNotice && (
        <Alert type="success" title="Success" onDismiss={() => setSuccessNotice(null)}>
          {successNotice}
        </Alert>
      )}
      {/* Active AI Proposal Review Drawer/Panel */}
      {activeProposal && activeSourceForProposal && (
          <AiProposalReview key={activeProposal.id}
          proposal={activeProposal}
          source={activeSourceForProposal}
          onDecisionComplete={(decision) => {
            setActiveProposal(null);
            setActiveSourceForProposal(null);
            setSuccessNotice({APPROVE: 'Proposal approved. The summary and selected follow-up tasks are saved.', REJECT: 'Proposal rejected. No approved interaction or follow-up tasks were created.', CLARIFY: 'Clarification requested. The draft remains unapproved and can be edited.'}[decision]);
            if (decision === 'APPROVE') onClientChanged?.();
            fetchData();
          }}
          onClose={() => {
            setActiveProposal(null);
            setActiveSourceForProposal(null);
          }}
        />
      )}
      {pollingJobId && <div className="interaction-job" role="status">
        <Loader2 size={20} className="animate-spin shrink-0" />
        <div className="min-w-0 flex-1"><strong>Preparing a source-backed draft</strong><p>The saved job is processing. No relationship record or task is approved yet.</p><details><summary>Job reference</summary><span className="break-all">{pollingJobId}</span></details></div>
        <div className="interaction-job-progress"><progress max={100} value={pollingProgress} aria-label="Draft processing progress" /><span>{pollingProgress}%</span></div>
      </div>}

      <div className="interaction-workflow" aria-label="Interaction review workflow">
        <div><span className="interaction-step">1</span><span><strong>Capture a source</strong><small>Notes, messages or recordings</small></span></div>
        <ArrowRight size={16} aria-hidden="true" />
        <div><span className="interaction-step">2</span><span><strong>Review the draft</strong><small>Check quotes and optional actions</small></span></div>
        <ArrowRight size={16} aria-hidden="true" />
        <div><span className="interaction-step interaction-step-approved"><Check size={15} /></span><span><strong>Approve explicitly</strong><small>Only reviewed records join the timeline</small></span></div>
      </div>

      <details className="interaction-capture-panel">
        <summary><span><strong>More capture options</strong><small>Record audio or receive a synthetic inbound message</small></span><ChevronRight size={18} aria-hidden="true" /></summary>
        <div className="interaction-capture-grid">
          <button onClick={() => setIsAudioModalOpen(true)}><Mic size={21} /><span><strong>Meeting recording</strong><small>Upload audio or use the microphone</small></span></button>
          <button aria-label="Open client chat simulator" onClick={() => setChatOpen(true)}><MessageSquare size={21} /><span><strong>Client chat simulator</strong><small>Synthetic local messages and voice notes</small></span></button>
          <button aria-label="Simulate inbound message" onClick={() => { setDemoError(''); setChannelOpen(true); }}><Mail size={21} /><span><strong>Inbound message</strong><small>Test the local email or message adapter</small></span></button>
        </div>
        <p>Local prototype · Use synthetic inputs. Configured providers process saved sources; results always require staff review.</p>
      </details>

      <div className="interaction-view-tabs" aria-label="Interaction views">
        <button aria-pressed={workspaceView === 'sources'} onClick={() => setWorkspaceView('sources')}><FileText size={16} />Source review<span>{sources.length}</span>{readyCount > 0 && <small>{readyCount} ready</small>}</button>
        <button aria-pressed={workspaceView === 'timeline'} onClick={() => setWorkspaceView('timeline')}><ShieldCheck size={16} />Approved timeline<span>{approvedInteractions.length}</span></button>
        <button className="interaction-refresh" onClick={fetchData} disabled={isLoading} aria-label="Refresh interactions"><RefreshCw size={16} className={isLoading ? 'animate-spin' : ''} /><span>Refresh</span></button>
      </div>

      {workspaceView === 'sources' ? <section className="interaction-source-workspace" aria-label="Interaction source review" aria-busy={isLoading}>
        <SectionHeader title="Source review queue" description="Captured sources remain separate from approved client records." />
        <div className="interaction-source-toolbar">
          <div className="interaction-filter-group" aria-label="Filter sources">
            {([{value:'all',label:'All sources',count:sources.length},{value:'ready',label:'Ready to review',count:readyCount},{value:'processing',label:'Processing',count:processingCount},{value:'failed',label:'Needs attention',count:failedCount}] as const).map(filter => <button key={filter.value} aria-pressed={sourceFilter === filter.value} onClick={() => setSourceFilter(filter.value)}>{filter.label}<span>{filter.count}</span></button>)}
          </div>
          <label className="interaction-search"><Search size={16} aria-hidden="true" /><input aria-label="Search interaction sources" placeholder="Search captured sources" value={sourceSearch} onChange={event => setSourceSearch(event.target.value)} /></label>
        </div>
        {isLoading && !sources.length ? <div className="space-y-3" role="status" aria-label="Loading interaction sources"><Skeleton className="h-36 w-full" /><Skeleton className="h-36 w-full" /></div> : errorMessage && !sources.length ? <EmptyState title="Sources could not be loaded" description="Check the error above and refresh to retrieve the saved records." action={<button className="task-button task-button-secondary" onClick={fetchData}><RefreshCw size={16} />Try again</button>} /> : !visibleSources.length ? <EmptyState icon={<MessageSquare size={24} />} title={sources.length ? 'No sources match this view' : 'Start with a client conversation'} description={sources.length ? 'Try a different filter or clear your search.' : 'Capture a note, upload a meeting recording or receive a synthetic client message. Review it before approval.'} action={sources.length ? <button className="task-button task-button-secondary" onClick={() => { setSourceFilter('all'); setSourceSearch(''); }}>Clear filters</button> : <button className="task-button task-button-primary" onClick={() => setIsNoteModalOpen(true)}><Plus size={16} />Capture first note</button>} /> : <div className="interaction-source-list">{visibleSources.map(src => {
          const hasReadyProposal = src.aiStatus === 'PROPOSAL_READY';
          const isApproved = src.aiStatus === 'APPROVED';
          const processing = ['AI_REQUESTED','GENERATING'].includes(src.aiStatus) || ['PENDING','RUNNING'].includes(src.transcriptionStatus || '');
          return <article key={src.id} className={`interaction-source-card ${hasReadyProposal ? 'interaction-source-ready' : ''}`}>
            <header className="interaction-source-header">
              <div className="interaction-channel-icon" aria-hidden="true">{src.channel === 'PHONE_AUDIO' ? <Headphones size={19} /> : src.channel === 'EMAIL' ? <Mail size={19} /> : src.channel === 'WHATSAPP_MESSAGE' ? <MessageSquare size={19} /> : <FileText size={19} />}</div>
              <div className="min-w-0 flex-1"><h3>{src.title}</h3><p>{src.channel.replace(/_/g, ' ')} · {displayDate(src.sourceMetadata.timestamp)}</p></div>
              <div className="interaction-source-status"><StatusBadge status={src.aiStatus} variant={isApproved ? 'success' : src.aiStatus === 'FAILED' ? 'danger' : hasReadyProposal ? 'warning' : processing ? 'info' : 'neutral'} />{src.transcriptionStatus && <span className="text-xs text-neutral-500">Transcription: {src.transcriptionStatus.toLowerCase()}</span>}</div>
            </header>
            <div className="interaction-source-preview"><span>{src.transcribedText ? 'Transcript excerpt' : 'Source excerpt'}</span><p>{(src.transcribedText || src.rawContent).slice(0, 420)}{(src.transcribedText || src.rawContent).length > 420 ? '…' : ''}</p></div>
            {(src.aiError || src.transcriptionError) && <Alert type="error" title="Processing did not complete">{src.aiError || src.transcriptionError} Review manually, correct the local provider before retrying, or upload replacement audio.</Alert>}
            <details className="interaction-source-details"><summary>Read full source &amp; provenance <ChevronRight size={15} aria-hidden="true" /></summary>
              <div className="interaction-original-content">{src.transcribedText || src.rawContent || 'Text is not available yet. Check transcription status before reviewing.'}</div>
              <dl className="interaction-provenance"><div><dt>Source reference</dt><dd>{src.id} · v{src.version}</dd></div>{src.sourceMetadata.audioFileName && <div><dt>Original recording</dt><dd>{src.sourceMetadata.audioFileName}</dd></div>}{src.provider && <div><dt>Provider</dt><dd>{src.provider}{src.model ? ` · ${src.model}` : ''}{src.language ? ` · ${src.language}` : ''}</dd></div>}{src.sourceSha256 && <div><dt>Original SHA-256</dt><dd>{src.sourceSha256}</dd></div>}</dl>
              {src.transcriptSegments?.length ? <details className="interaction-transcript-segments"><summary>Transcript timestamps</summary><div>{src.transcriptSegments.map((segment,index) => <p key={index}><time>{segment.startSeconds.toFixed(1)}–{segment.endSeconds.toFixed(1)}s</time><span>{segment.text}</span></p>)}</div></details> : null}
            </details>
            <footer className="interaction-source-actions"><span>{isApproved ? 'Reviewed and approved' : hasReadyProposal ? 'Draft available · your review is required' : processing ? 'Saved processing job · awaiting result' : 'Captured source · not approved'}</span><div>
              {!isApproved && <button className="task-button task-button-secondary" onClick={() => { setManualSource(src); setManualSummary(src.transcribedText || src.rawContent); }}>Review manually</button>}
              {['NONE','REJECTED','FAILED'].includes(src.aiStatus) && <button onClick={() => handleTriggerAiJob(src)} className="task-button task-button-secondary"><Sparkles size={15} />{src.aiStatus === 'FAILED' ? 'Retry draft processing' : 'Prepare a draft'}</button>}
              {hasReadyProposal && <button onClick={() => handleOpenProposal(src)} className="task-button task-button-primary"><Sparkles size={15} />Review AI proposal</button>}
              {isApproved && <button onClick={() => setWorkspaceView('timeline')} className="task-button task-button-quiet"><Check size={15} />View approved timeline</button>}
            </div></footer>
          </article>;
        })}</div>}
      </section> : <section className="interaction-timeline-workspace" aria-label="Approved relationship timeline" aria-busy={isLoading}>
        <SectionHeader title="Approved relationship timeline" description="Reviewed summaries saved by an explicit staff approval. Source drafts do not appear here." />
        {isLoading && !approvedInteractions.length ? <Skeleton className="h-40 w-full" /> : !approvedInteractions.length ? <EmptyState icon={<ShieldCheck size={25} />} title="No approved interactions yet" description="Review a captured source and approve its summary to begin this client's relationship timeline." action={<button className="task-button task-button-secondary" onClick={() => setWorkspaceView('sources')}>Go to source review</button>} /> : <div className="interaction-timeline">{approvedInteractions.map(item => <article key={item.id}>
          <div className="interaction-timeline-marker"><Check size={15} aria-hidden="true" /></div>
          <div className="interaction-timeline-record"><header><div><StatusBadge status="APPROVED" variant="success" /><h3>{item.title}</h3></div><time>{displayDate(item.timestamp)}</time></header><p className="whitespace-pre-wrap">{item.summary}</p>
            {item.keyPoints?.length > 0 && <details><summary>Reviewed key points ({item.keyPoints.length})</summary><ul>{item.keyPoints.map((point,index) => <li key={index}>{point}</li>)}</ul></details>}
            <footer><ShieldCheck size={14} aria-hidden="true" />Approved by {item.approvedByStaffName}</footer>
            <details className="interaction-record-reference"><summary>Record reference &amp; source</summary><p>{item.id}</p>{item.sourceId && <p>Source: {item.sourceId}</p>}</details>
          </div>
        </article>)}</div>}
      </section>}
      {/* Capture Note Modal */}
      <Modal
        isOpen={isNoteModalOpen}
        onClose={() => setIsNoteModalOpen(false)}
        title="Capture Client Interaction Note"
        description="Records an unedited relationship interaction for client file."
      >
        <form onSubmit={handleCreateNote} className="space-y-4">
          {errorMessage && <Alert type="error" title="Note was not saved">{errorMessage}</Alert>}
          <div>
            <label className="block text-sm font-semibold text-neutral-700 mb-1">Interaction Title</label>
            <input aria-label="Interaction Title"
              type="text"
              required
              value={noteTitle}
              onChange={(e) => setNoteTitle(e.target.value)}
              placeholder="e.g. In-Person meeting regarding tax certificate"
              className="w-full text-sm border border-neutral-300 rounded-lg px-3 py-2 focus:outline-hidden focus:ring-1 focus:ring-neutral-900"
            />
          </div>
          <div>
            <label className="block text-sm font-semibold text-neutral-700 mb-1">Interaction Channel</label>
            <select aria-label="Interaction Channel"
              value={noteChannel}
              onChange={(e) => setNoteChannel(e.target.value as InteractionChannel)}
              className="w-full text-sm border border-neutral-300 rounded-lg px-3 py-2 bg-white focus:outline-hidden focus:ring-1 focus:ring-neutral-900"
            >
              <option value="INTERNAL_NOTE">Internal RM Note</option>
              <option value="IN_PERSON">In-Person Client Consultation</option>
              <option value="WHATSAPP_MESSAGE">Staff-entered WhatsApp message</option>
              <option value="EMAIL">Staff-entered email note</option>
            </select>
          </div>
          <div>
            <label className="block text-sm font-semibold text-neutral-700 mb-1">Interaction Notes &amp; Summary</label>
            <textarea aria-label="Interaction Notes &amp; Summary"
              rows={4}
              required
              value={noteContent}
              onChange={(e) => setNoteContent(e.target.value)}
              placeholder="Record details of conversation, client requests, and next steps..."
              className="w-full text-sm border border-neutral-300 rounded-lg p-3 focus:outline-hidden focus:ring-1 focus:ring-neutral-900"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2 border-t border-neutral-100">
            <button data-dialog-cancel
              type="button"
              onClick={() => setIsNoteModalOpen(false)}
              className="px-4 py-2 text-sm font-medium text-neutral-600 hover:bg-neutral-100 rounded-lg transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmittingNote}
              className="px-4 py-2 text-sm font-semibold text-white bg-blue-600 hover:bg-blue-700 rounded-lg transition-colors flex items-center gap-1.5 shadow-xs disabled:opacity-50"
            >
              {isSubmittingNote && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              Save Source
            </button>
          </div>
        </form>
      </Modal>
      <Modal isOpen={!!manualSource} onClose={() => setManualSource(null)} title="Review and approve a manual summary" description="Your explicit approval creates a relationship timeline record. Add follow-up tasks in the Tasks tab."><form onSubmit={saveManual} className="space-y-4">{errorMessage && <Alert type="error" title="Summary was not approved">{errorMessage}</Alert>}<details className="interaction-review-original"><summary>Compare with the saved source</summary><p>{manualSource?.transcribedText || manualSource?.rawContent}</p></details><label className="block text-sm font-medium">Approved summary<textarea required rows={6} value={manualSummary} onChange={event => setManualSummary(event.target.value)} className="w-full border border-neutral-300 rounded-lg p-3 mt-2" /></label><button type="submit" disabled={savingManual} className="px-4 py-2 rounded-lg bg-blue-600 text-white disabled:opacity-50">{savingManual ? 'Saving…' : 'Approve summary'}</button></form></Modal>
      <Modal isOpen={chatOpen} onClose={() => setChatOpen(false)} title="Client chat simulator" description="Send synthetic client messages through the local provider into the CRM.">{chatOpen && <ClientChatSimulator key={clientId} clientId={clientId} onAccepted={() => { void fetchData(); }} />}</Modal>
      <Modal isOpen={channelOpen} onClose={() => { if (!sendingDemo) setChannelOpen(false); }} title="Simulate a synthetic inbound message" description="Exercise the real local MIME or signed mock WhatsApp adapter. No external message is sent."><form onSubmit={receiveDemo} className="space-y-4">{demoError && <Alert type="error">{demoError}</Alert>}<label className="block text-sm font-medium">Inbound channel<select value={demoChannel} onChange={event => setDemoChannel(event.target.value as 'EMAIL' | 'WHATSAPP_MESSAGE')} className="w-full border border-neutral-300 rounded-lg p-2 mt-2"><option value="EMAIL">Email — real MIME parsing</option><option value="WHATSAPP_MESSAGE">WhatsApp — signed mock provider</option></select></label><label className="block text-sm font-medium">Message title<input required maxLength={200} value={demoTitle} onChange={event => setDemoTitle(event.target.value)} className="w-full border border-neutral-300 rounded-lg p-3 mt-2" /></label><label className="block text-sm font-medium">Synthetic message text<textarea required maxLength={16000} rows={4} value={demoText} onChange={event => setDemoText(event.target.value)} className="w-full border border-neutral-300 rounded-lg p-3 mt-2" /></label><label className="block text-sm font-medium">Optional synthetic evidence attachments<input type="file" multiple accept="application/pdf,image/png,image/jpeg,image/tiff" onChange={event => setDemoAttachments(Array.from(event.target.files || []).map(file => ({ file, documentType: 'PASSPORT' })))} className="w-full border border-neutral-300 rounded-lg p-2 mt-2" /></label>{demoAttachments.map((item, index) => <div key={`${item.file.name}-${index}`} className="flex gap-3 items-center text-sm"><span className="min-w-0 flex-1 truncate">{item.file.name}</span><select aria-label={`Document type for ${item.file.name}`} value={item.documentType} onChange={event => setDemoAttachments(previous => previous.map((attachment, position) => position === index ? { ...attachment, documentType: event.target.value as EvidenceDocumentType } : attachment))} className="border border-neutral-300 rounded-lg p-2"><option value="PASSPORT">Passport</option><option value="IDENTITY_CARD">Identity card</option><option value="PROOF_OF_ADDRESS">Proof of address</option><option value="BANK_STATEMENT">Bank statement</option></select></div>)}<p className="text-xs text-neutral-500">Maximum five attachments and 1 MiB combined. Your staff account and client ownership are checked by the server. Signatures and provider secrets stay outside the browser.</p><button disabled={sendingDemo} className="bg-blue-600 text-white rounded-lg px-4 py-2 text-sm disabled:opacity-50">{sendingDemo ? 'Receiving…' : 'Receive synthetic message'}</button></form></Modal>
      {/* Audio Upload Modal */}
      <Modal
        isOpen={isAudioModalOpen}
        onClose={() => setIsAudioModalOpen(false)}
        title="Register Audio Recording"
        description="Upload or record synthetic meeting audio. Processing runs as a saved background job; review the transcript before approval."
      >
        <form onSubmit={handleAudioUpload} className="space-y-4">
          <Alert type="info">
            Supported audio formats: MP3, M4A, WAV, FLAC, WebM and Ogg. Microphone capture is limited to five minutes per recording. Use fictional conversations only. A missing local model produces a visible failure rather than a fabricated transcript.
          </Alert>
          <div className="border border-neutral-200 rounded-lg p-4 space-y-3"><p className="text-sm font-semibold">Record a synthetic meeting</p><div className="flex items-center gap-3"><button type="button" disabled={requestingMicrophone || isUploadingAudio} onClick={() => recording ? stopRecording() : startRecording()} className={`inline-flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-medium ${recording ? 'bg-rose-600 text-white' : 'bg-blue-50 text-blue-700'} disabled:opacity-50`}><Mic size={16} />{requestingMicrophone ? 'Requesting microphone…' : recording ? 'Stop recording' : 'Start recording'}</button>{recording && <span role="status" className="text-sm text-rose-700">Microphone recording is active</span>}</div><p className="text-xs text-neutral-500">Your browser will ask for microphone permission. Audio stays local and is uploaded only when you choose Upload recording.</p></div>
          <div>
            <label className="block text-sm font-semibold text-neutral-700 mb-1">Select audio recording</label>
            <input aria-label="Select audio recording"
              type="file"
              required={!audioFile}
              disabled={recording || requestingMicrophone || isUploadingAudio}
              accept="audio/mpeg,audio/wav,audio/x-wav,audio/mp4,audio/flac,audio/webm,audio/ogg"
              onChange={(e) => { const file = e.target.files?.[0]; setAudioFile(file ? new File([file], file.name, { type: uploadMime(file) }) : null); }}
              className="w-full text-sm border border-neutral-300 rounded-lg px-3 py-2 font-sans focus:outline-hidden focus:ring-1 focus:ring-neutral-900"
            />
          </div>
          {audioFile && <div className="space-y-2"><p className="text-sm text-neutral-600">Ready to upload: {audioFile.name} · {Math.ceil(audioFile.size / 1024)} KB</p>{audioPreviewUrl && <audio controls src={audioPreviewUrl} className="w-full" />}</div>}
          <div className="flex justify-end gap-2 pt-2 border-t border-neutral-100">
            <button data-dialog-cancel
              type="button"
              onClick={() => setIsAudioModalOpen(false)}
              className="px-4 py-2 text-sm font-medium text-neutral-600 hover:bg-neutral-100 rounded-lg transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isUploadingAudio || recording || requestingMicrophone || !audioFile}
              className="px-4 py-2 text-sm font-semibold text-white bg-blue-600 hover:bg-blue-700 rounded-lg transition-colors flex items-center gap-1.5 shadow-xs disabled:opacity-50"
            >
              {isUploadingAudio && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              Upload recording
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
