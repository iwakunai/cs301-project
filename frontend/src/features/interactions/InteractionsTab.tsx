import React, { useState, useEffect, useRef } from 'react';
import { useApi } from '../../api';
import { LoadingState } from '../../components/Feedback';
import { InteractionComposer, CaptureMethod } from './InteractionComposer';
import { ChannelIntake } from './ChannelIntake';
import { ClientChatSimulator } from './ClientChatSimulator';
import { SelectedFile } from '../../components/files/fileRules';
import {
  InteractionSource,
  InteractionChannel,
  AiProposal,
  ApprovedInteraction
} from '../../types';
import { AiProposalReview } from './AiProposalReview';
import { ReviewTranscript } from './ReviewTranscript';
import { StatusBadge, Modal, Alert, PageHeader, SectionHeader, EmptyState, Skeleton } from '../../components/UI';
import './workspace.css';
import {
  MessageSquare,
  Mic,
  Mail,
  FileText,
  Plus,
  Sparkles,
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
  clientName: string;
}
export const InteractionsTab: React.FC<InteractionsTabProps> = ({ clientId, clientName, onClientChanged }) => {
  const api = useApi();
  const [sources, setSources] = useState<InteractionSource[]>([]);
  const [approvedInteractions, setApprovedInteractions] = useState<ApprovedInteraction[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successNotice, setSuccessNotice] = useState<string | null>(null);
  const [workspaceView, setWorkspaceView] = useState<'sources' | 'timeline'>('sources');
  const [sourceFilter, setSourceFilter] = useState<'all' | 'ready' | 'processing' | 'failed'>('all');
  const [sourceSearch, setSourceSearch] = useState('');
  const [manualSource, setManualSource] = useState<InteractionSource | null>(null);
  const [previewSource, setPreviewSource] = useState<InteractionSource | null>(null);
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
  const [captureMethod, setCaptureMethod] = useState<CaptureMethod | null>(null);
  const [chatOpen, setChatOpen] = useState(false);
  const [channelOpen, setChannelOpen] = useState(false);
  const [audioTransferBlocked, setAudioTransferBlocked] = useState(false);
  const [handoffAudio, setHandoffAudio] = useState<SelectedFile | null>(null);
  const [highlightedSource, setHighlightedSource] = useState<string | null>(null);
  const [originalUrl, setOriginalUrl] = useState<string | null>(null);
  function openAudio(item: SelectedFile) {
    if (audioTransferBlocked) { window.alert("Check the current audio upload outcome before replacing its original."); return false; }
    if (!window.confirm('Move this audio into direct upload and replace any selected audio draft? Other message draft content will stay here.')) return false;
    setHandoffAudio(item); setChatOpen(false); setChannelOpen(false); setCaptureMethod('upload'); return true;
  }
  function captured(message: string, sourceId?: string) {
    setSuccessNotice(message); setHighlightedSource(sourceId || null); setWorkspaceView('sources'); setSourceFilter('all'); setSourceSearch(''); void fetchData();
  }
  const focusedSource = useRef<string | null>(null);
  useEffect(() => {
    if (!highlightedSource || focusedSource.current === highlightedSource || captureMethod || chatOpen || channelOpen) return;
    const card = document.getElementById(`source-${highlightedSource}`);
    if (card) { card.focus({ preventScroll: true }); card.scrollIntoView({ block: 'nearest' }); focusedSource.current = highlightedSource; }
  }, [highlightedSource, sources.length, captureMethod, chatOpen, channelOpen]);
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
          const [prop, currentSource] = await Promise.all([api.getAiProposal(clientId, job.proposalId), activeSourceForProposal ? api.getInteractionSource(clientId, activeSourceForProposal.id) : Promise.resolve(null)]);
          if (currentSource) setActiveSourceForProposal(currentSource);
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
      const [prop, currentSource] = await Promise.all([api.getAiProposal(clientId, source.aiProposalId), api.getInteractionSource(clientId, source.id)]);
      setActiveProposal(prop);
      setActiveSourceForProposal(currentSource);
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to load proposal details.');
    }
  };
  const readyCount = sources.filter(source => source.aiStatus === 'PROPOSAL_READY' || source.aiStatus === 'NONE' && (!!source.rawContent || source.transcriptionStatus === 'COMPLETED')).length;
  const processingCount = sources.filter(source => ['AI_REQUESTED', 'GENERATING'].includes(source.aiStatus) || ['PENDING', 'RUNNING'].includes(source.transcriptionStatus || '')).length;
  const failedCount = sources.filter(source => source.aiStatus === 'FAILED' || source.transcriptionStatus === 'FAILED').length;
  const visibleSources = sources.filter(source => {
    const matchesFilter = sourceFilter === 'all' ||
      (sourceFilter === 'ready' && (source.aiStatus === 'PROPOSAL_READY' || source.aiStatus === 'NONE' && (!!source.rawContent || source.transcriptionStatus === 'COMPLETED'))) ||
      (sourceFilter === 'processing' && (['AI_REQUESTED', 'GENERATING'].includes(source.aiStatus) || ['PENDING', 'RUNNING'].includes(source.transcriptionStatus || ''))) ||
      (sourceFilter === 'failed' && (source.aiStatus === 'FAILED' || source.transcriptionStatus === 'FAILED'));
    return matchesFilter && `${source.title} ${source.channel} ${source.transcribedText || source.rawContent}`.toLowerCase().includes(sourceSearch.toLowerCase());
  });
  const displayDate = (value: string) => new Intl.DateTimeFormat('en-SG', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Singapore' }).format(new Date(value));

  const listedSource = sources.find(source=>source.id===activeSourceForProposal?.id);
  const reviewSource = listedSource && listedSource.version > (activeSourceForProposal?.version || 0) ? listedSource : activeSourceForProposal;
  const reviewing = !!(activeProposal && reviewSource);
  return (
    <div className="space-y-6">
      <div hidden={reviewing}><PageHeader eyebrow="Relationship workspace" title="Interactions & AI" description="Capture conversations, review source-backed drafts and maintain the approved relationship record."  /></div>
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
      {activeProposal && reviewSource && (
          <AiProposalReview key={activeProposal.id}
          proposal={activeProposal}
          source={reviewSource}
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
      <div hidden={reviewing} className="space-y-6">
      {pollingJobId && <div className="interaction-job" role="status">
        <Loader2 size={20} className="animate-spin shrink-0" />
        <div className="min-w-0 flex-1"><strong>Preparing a source-backed draft</strong><p>The saved job is processing. No relationship record or task is approved yet.</p><LoadingState label="Awaiting the saved processing result…" compact background /><details><summary>Job reference</summary><span className="break-all">{pollingJobId}</span></details></div>
        <div className="interaction-job-progress"><progress max={100} value={pollingProgress} aria-label="Draft processing progress" /><span>{pollingProgress}%</span></div>
      </div>}

      <div className="interaction-workflow" aria-label="Interaction review workflow">
        <div><span className="interaction-step">1</span><span><strong>Capture a source</strong><small>Notes, messages or recordings</small></span></div>
        <ArrowRight size={16} aria-hidden="true" />
        <div><span className="interaction-step">2</span><span><strong>Review the draft</strong><small>Check quotes and optional actions</small></span></div>
        <ArrowRight size={16} aria-hidden="true" />
        <div><span className="interaction-step interaction-step-approved"><Check size={15} /></span><span><strong>Approve explicitly</strong><small>Only reviewed records join the timeline</small></span></div>
      </div>

      <div className="capture-methods" aria-label="Record a client interaction">
        <button className="task-button task-button-primary" onClick={() => setCaptureMethod('note')}><FileText size={18} />Write a note</button>
        <button className="task-button task-button-secondary" onClick={() => setCaptureMethod('upload')}><Upload size={18} />Upload audio</button>
        <button className="task-button task-button-secondary" onClick={() => setCaptureMethod('record')}><Mic size={18} />Record audio</button>
      </div>
      <InteractionComposer key={clientId} clientId={clientId} clientName={clientName} method={captureMethod} onMethodChange={setCaptureMethod} onClose={() => setCaptureMethod(null)} onSaved={captured} initialFile={handoffAudio} onTransferBlocked={setAudioTransferBlocked} onInitialFileUsed={() => setHandoffAudio(null)} />
      <details className="interaction-capture-panel"><summary><span><strong>Demo tools</strong><small>Simulate synthetic inbound messages and client attachments</small></span><ChevronRight size={18} aria-hidden="true" /></summary><div className="interaction-capture-grid"><button aria-label="Open client chat simulator" onClick={() => setChatOpen(true)}><MessageSquare size={21} /><span><strong>Client chat simulator</strong><small>Local synthetic messages and voice notes</small></span></button><button aria-label="Simulate inbound message" onClick={() => setChannelOpen(true)}><Mail size={21} /><span><strong>Inbound message</strong><small>Local email or message adapter</small></span></button></div></details>
      <ClientChatSimulator key={`${clientId}-chat`} clientId={clientId} clientName={clientName} open={chatOpen} onClose={() => setChatOpen(false)} onAccepted={id => captured('Synthetic client message accepted. Documents and audio are queued for staff review.', id)} onMoveAudio={openAudio} />
      <ChannelIntake key={`${clientId}-inbound`} clientId={clientId} clientName={clientName} open={channelOpen} onClose={() => setChannelOpen(false)} onAccepted={id => captured('Synthetic inbound message accepted for staff review.', id)} onMoveAudio={openAudio} />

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
        {isLoading && !sources.length ? <div className="space-y-3" role="status" aria-label="Loading interaction sources"><Skeleton className="h-36 w-full" /><Skeleton className="h-36 w-full" /></div> : errorMessage && !sources.length ? <EmptyState title="Sources could not be loaded" description="Check the error above and refresh to retrieve the saved records." action={<button className="task-button task-button-secondary" onClick={fetchData}><RefreshCw size={16} />Try again</button>} /> : !visibleSources.length ? <EmptyState icon={<MessageSquare size={24} />} title={sources.length ? 'No sources match this view' : 'Start with a client conversation'} description={sources.length ? 'Try a different filter or clear your search.' : 'Capture a note, upload a meeting recording or receive a synthetic client message. Review it before approval.'} action={sources.length ? <button className="task-button task-button-secondary" onClick={() => { setSourceFilter('all'); setSourceSearch(''); }}>Clear filters</button> : <button className="task-button task-button-primary" onClick={() => setCaptureMethod('note')}><Plus size={16} />Write first note</button>} /> : <div className="interaction-source-list">{visibleSources.map(src => {
          const hasReadyProposal = src.aiStatus === 'PROPOSAL_READY';
          const isApproved = src.aiStatus === 'APPROVED';
          const processing = ['AI_REQUESTED','GENERATING'].includes(src.aiStatus) || ['PENDING','RUNNING'].includes(src.transcriptionStatus || '');
          return <article key={src.id} id={`source-${src.id}`} tabIndex={-1} className={`interaction-source-card ${highlightedSource === src.id ? 'ring-2 ring-emerald-700' : ''} ${hasReadyProposal ? 'interaction-source-ready' : ''}`}>
            <header className="interaction-source-header">
              <div className="interaction-channel-icon" aria-hidden="true">{src.channel === 'PHONE_AUDIO' ? <Headphones size={19} /> : src.channel === 'EMAIL' ? <Mail size={19} /> : src.channel === 'WHATSAPP_MESSAGE' ? <MessageSquare size={19} /> : <FileText size={19} />}</div>
              <div className="min-w-0 flex-1"><h3>{src.title}</h3><p>{src.channel.replace(/_/g, ' ')} · {displayDate(src.sourceMetadata.timestamp)}</p></div>
              <div className="interaction-source-status"><StatusBadge status={src.aiStatus === 'NONE' ? processing ? 'PROCESSING' : 'AWAITING REVIEW' : src.aiStatus} variant={isApproved ? 'success' : src.aiStatus === 'FAILED' ? 'danger' : hasReadyProposal ? 'warning' : processing ? 'info' : 'neutral'} />{src.transcriptionStatus && <span className="text-xs text-neutral-500">Transcription: {src.transcriptionStatus.toLowerCase()}</span>}</div>
            </header>
            <div className="interaction-source-preview"><span>{src.transcribedText ? 'Transcript excerpt' : 'Source excerpt'}</span><p>{(src.transcribedText || src.rawContent).slice(0, 420)}{(src.transcribedText || src.rawContent).length > 420 ? '…' : ''}</p></div>
            {(src.aiError || src.transcriptionError) && <Alert type="error" title="Processing did not complete">{src.aiError || src.transcriptionError} Review manually, correct the local provider before retrying, or upload replacement audio.</Alert>}
            <details className="interaction-source-details"><summary>Read full source &amp; provenance <ChevronRight size={15} aria-hidden="true" /></summary>
              <div className="interaction-original-content">{src.transcribedText || src.rawContent || 'Text is not available yet. Check transcription status before reviewing.'}</div>
              <dl className="interaction-provenance"><div><dt>Source reference</dt><dd>{src.id} · v{src.version}</dd></div>{src.sourceMetadata.audioFileName && <div><dt>Original recording</dt><dd>{src.sourceMetadata.audioFileName}</dd></div>}{src.provider && <div><dt>Provider</dt><dd>{src.provider}{src.model ? ` · ${src.model}` : ''}{src.language ? ` · ${src.language}` : ''}</dd></div>}{src.sourceSha256 && <div><dt>Original SHA-256</dt><dd>{src.sourceSha256}</dd></div>}</dl>
              {src.transcriptSegments?.length ? <details className="interaction-transcript-segments"><summary>Transcript timestamps</summary><div>{src.transcriptSegments.map((segment,index) => <p key={index}><time>{segment.startSeconds.toFixed(1)}–{segment.endSeconds.toFixed(1)}s</time><span>{segment.text}</span></p>)}</div></details> : null}
              {src.sourceMetadata.audioFileName && <button type="button" className="task-button task-button-secondary" onClick={async () => { try { const result = await api.getEvidenceAccessUrl(src.id); setOriginalUrl(result.accessUrl); } catch (error: any) { setErrorMessage(error.message || 'Original access could not be obtained.'); } }}>Open original recording</button>}
              {!!src.attachmentIds?.length && <div className="capture-context"><p>{src.attachmentNotice || 'Attached originals have separate processing and review outcomes.'}</p><button type="button" className="task-button task-button-quiet" onClick={() => { window.location.hash = `#client/${clientId}/evidence`; }}>Review linked documents</button></div>}
            </details>
            <footer className="interaction-source-actions"><span>{isApproved ? 'Reviewed and approved' : hasReadyProposal ? 'Draft available · your review is required' : processing ? 'Saved processing job · awaiting result' : 'Captured source · not approved'}</span><div>
              {src.sourceMetadata.audioFileName && <button type="button" className="task-button task-button-secondary" onClick={()=>setPreviewSource(src)}>Review transcript</button>}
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
      </div>
      <Modal isOpen={!!originalUrl} onClose={() => setOriginalUrl(null)} title="Original recording" description="Authorized original access expires. Request a fresh link when needed."><a href={originalUrl || undefined} target="_blank" rel="noopener noreferrer" className="task-button task-button-primary">Open original in a new tab</a></Modal>
      <Modal isOpen={!!previewSource} onClose={()=>setPreviewSource(null)} title={previewSource?.title || 'Recording'} description="The original transcript is read-only. Prepare an AI draft or use manual review to record a summary." maxWidth="max-w-4xl">{previewSource && <div className="review-preview"><ReviewTranscript source={previewSource} annotations={[]} onFocus={()=>{}} selection={null} onSelection={()=>{}} /></div>}</Modal>
      <Modal isOpen={!!manualSource} onClose={() => setManualSource(null)} title="Review and approve a manual summary" description="Your explicit approval creates a relationship timeline record. Add follow-up tasks in the Tasks tab." busy={savingManual}><form onSubmit={saveManual} className="space-y-4">{errorMessage && <Alert type="error" title="Summary was not approved">{errorMessage}</Alert>}<details className="interaction-review-original"><summary>Compare with the saved source</summary><p>{manualSource?.transcribedText || manualSource?.rawContent}</p></details><label className="block text-sm font-medium">Approved summary<textarea required rows={6} value={manualSummary} onChange={event => setManualSummary(event.target.value)} className="w-full border border-neutral-300 rounded-lg p-3 mt-2" /></label><button type="submit" disabled={savingManual} className="task-button task-button-primary">{savingManual ? 'Saving…' : 'Approve summary'}</button></form></Modal>
    </div>
  );
};
