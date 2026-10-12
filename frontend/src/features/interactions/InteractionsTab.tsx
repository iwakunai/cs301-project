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

import { DataTable, StatusBadge, Modal, Alert } from '../../components/UI';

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

  Check

} from 'lucide-react';



interface InteractionsTabProps {

  clientId: string;

}



export const InteractionsTab: React.FC<InteractionsTabProps> = ({ clientId }) => {

  const api = useApi();

  const { role } = useAuth();



  const [sources, setSources] = useState<InteractionSource[]>([]);

  const [approvedInteractions, setApprovedInteractions] = useState<ApprovedInteraction[]>([]);

  const [isLoading, setIsLoading] = useState<boolean>(true);

  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const [successNotice, setSuccessNotice] = useState<string | null>(null);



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



  return (

    <div className="space-y-6">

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

        <AiProposalReview

          proposal={activeProposal}

          source={activeSourceForProposal}

          onDecisionComplete={(decision) => {

            setActiveProposal(null);

            setActiveSourceForProposal(null);

            setSuccessNotice({APPROVE: 'Proposal approved. The summary and selected follow-up tasks are saved.', REJECT: 'Proposal rejected. No approved interaction or follow-up tasks were created.', CLARIFY: 'Clarification requested. The draft remains unapproved and can be edited.'}[decision]);

            fetchData();

          }}

          onClose={() => {

            setActiveProposal(null);

            setActiveSourceForProposal(null);

          }}

        />

      )}



      {/* Active Polling Status Banner */}

      {pollingJobId && (

        <div className="p-4 bg-amber-50 border border-amber-200 rounded-lg flex items-center justify-between text-sm text-amber-900 shadow-xs">

          <div className="flex items-center gap-3">

            <Loader2 className="w-5 h-5 text-amber-600 animate-spin" />

            <div>

              <p className="font-semibold text-neutral-900">

                AI Worker Extraction in Progress (Job: {pollingJobId})

              </p>

              <p className="text-amber-800 mt-0.5">

                The configured local assistant is preparing a draft from the saved source. Review its suggestions before approval.

              </p>

            </div>

          </div>

          <div className="flex items-center gap-2 font-sans font-bold">

            <div className="w-20 bg-amber-200 h-2 rounded-full overflow-hidden">

              <div className="bg-amber-600 h-full transition-all duration-300" style={{ width: `${pollingProgress}%` }} />

            </div>

            <span>{pollingProgress}%</span>

          </div>

        </div>

      )}



      <Alert type="info" title="Local processing">Drafts and audio use the configured local providers, with source details retained. Processing errors are shown rather than inventing completed results. You can also capture and approve a manual summary. Only synthetic recordings belong in this prototype.</Alert>

      {/* Interaction Sources Header & Controls */}

      <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-4">

        <div>

          <h2 className="text-base font-semibold text-neutral-900 tracking-tight">

            Interaction sources

          </h2>

          <p className="text-sm text-neutral-500 mt-0.5">

            Capture a note, attach a recording or review a draft with the original source.

          </p>

        </div>



        <div className="interaction-capture-actions flex flex-wrap items-center gap-2">

          <button aria-label="Open client chat simulator" onClick={() => setChatOpen(true)} className="px-3 py-1.5 border border-neutral-300 rounded-lg text-sm font-medium text-neutral-700 hover:bg-neutral-50 inline-flex items-center gap-2"><MessageSquare size={15} />Client chat</button>

          <button aria-label="Simulate inbound message" onClick={() => { setDemoError(''); setChannelOpen(true); }} className="px-3 py-1.5 border border-neutral-300 rounded-lg text-sm font-medium text-neutral-700 hover:bg-neutral-50 inline-flex items-center gap-2"><Mail size={15} />Inbound message</button>

          <button

            onClick={() => setIsAudioModalOpen(true)}

            className="px-3 py-1.5 border border-neutral-300 rounded-lg text-sm font-medium text-neutral-700 hover:bg-neutral-50 flex items-center gap-1.5 transition-colors"

          >

            <Mic className="w-3.5 h-3.5" />

            <span>Register Audio</span>

          </button>



          <button

            onClick={() => setIsNoteModalOpen(true)}

            className="px-3.5 py-1.5 bg-blue-600 text-white rounded-lg text-sm font-semibold hover:bg-blue-700 flex items-center gap-1.5 transition-colors shadow-xs"

          >

            <Plus className="w-3.5 h-3.5" />

            <span>Capture Note</span>

          </button>

        </div>

      </div>



      {/* Interaction Sources List */}

      <div className="space-y-3">

        {sources.length === 0 ? (

          <div className="p-8 bg-white border border-neutral-200 rounded-lg text-center text-sm text-neutral-500">

            No interaction streams recorded for this client.

          </div>

        ) : (

          sources.map((src) => {

            const hasReadyProposal = src.aiStatus === 'PROPOSAL_READY';

            const isApproved = src.aiStatus === 'APPROVED';



            return (

              <div

                key={src.id}

                className="bg-white border border-neutral-200 rounded-lg p-4 shadow-2xs space-y-3 hover:border-neutral-300 transition-colors"

              >

                <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-2 border-b border-neutral-100 pb-3">

                  <div className="flex min-w-0 items-start gap-3">

                    <div className="w-8 h-8 rounded-lg bg-neutral-100 border border-neutral-200 flex items-center justify-center shrink-0 mt-0.5 text-neutral-700">

                      {src.channel === 'PHONE_AUDIO' && <Headphones className="w-4 h-4" />}

                      {src.channel === 'EMAIL' && <Mail className="w-4 h-4" />}

                      {src.channel === 'WHATSAPP_MESSAGE' && <MessageSquare className="w-4 h-4" />}

                      {src.channel === 'INTERNAL_NOTE' && <FileText className="w-4 h-4" />}

                      {src.channel === 'IN_PERSON' && <CheckCircle2 className="w-4 h-4" />}

                    </div>

                    <div>

                      <h4 className="break-all text-sm font-semibold text-neutral-900">{src.title}</h4>

                      <div className="source-metadata flex flex-wrap items-center gap-2 text-sm text-neutral-500 font-sans mt-0.5">

                        <span>{src.channel.replace(/_/g, ' ')}</span>

                        <span>·</span>

                        <span>{src.sourceMetadata.timestamp.replace('T', ' ').slice(0, 16)}</span>

                        <span>·</span>

                        <span className="source-reference">{src.id}</span>

                      </div>

                    </div>

                  </div>



                  {/* Channel Specific Status Badge */}

                  <div className="flex flex-wrap items-center gap-2 self-start sm:self-auto">

                    {src.transcriptionStatus && (

                      <span className="text-sm font-sans px-2 py-0.5 rounded border bg-neutral-100 text-neutral-700 border-neutral-200">

                        Transcription: {src.transcriptionStatus}

                      </span>

                    )}



                    <StatusBadge

                      status={src.aiStatus}

                      variant={

                        src.aiStatus === 'APPROVED'

                          ? 'success'

                          : src.aiStatus === 'FAILED'

                          ? 'danger'

                          : src.aiStatus === 'PROPOSAL_READY'

                          ? 'warning'

                          : src.aiStatus === 'AI_REQUESTED'

                          ? 'info'

                          : 'neutral'

                      }

                    />

                  </div>

                </div>



                {/* Raw Content Snippet */}

                <div className="bg-neutral-50/70 p-3 rounded border border-neutral-200/80 text-sm font-sans text-neutral-700 leading-relaxed whitespace-pre-wrap max-h-36 overflow-y-auto">

                  {src.transcribedText || src.rawContent}

                </div>

                {src.provider && <p className="text-xs text-neutral-500">Provider: {src.provider}{src.model ? ` · ${src.model}` : ''}{src.language ? ` · ${src.language}` : ''}</p>}

                {(src.aiError || src.transcriptionError) && <Alert type="error" title="Processing did not complete">{src.aiError || src.transcriptionError} Review manually, retry after correcting the provider, or upload replacement audio.</Alert>}

                {src.transcriptSegments?.length ? <details className="text-sm"><summary className="cursor-pointer text-blue-700 font-medium">Transcript timestamps</summary><div className="mt-2 max-h-64 overflow-auto space-y-2">{src.transcriptSegments.map((segment, index) => <p key={index} className="flex gap-3"><span className="text-xs text-neutral-500 whitespace-nowrap">{segment.startSeconds.toFixed(1)}–{segment.endSeconds.toFixed(1)}s</span><span>{segment.text}</span></p>)}</div></details> : null}



                {/* Action Bar */}

                <div className="flex items-center justify-between pt-1">

                  <div className="text-sm text-neutral-400 font-sans">

                    Version: v{src.version}

                  </div>



                  <div className="flex items-center gap-2">

                    {!isApproved && <button className="px-3 py-1.5 border border-neutral-300 rounded-lg text-sm" onClick={() => { setManualSource(src); setManualSummary(src.transcribedText || src.rawContent); }}>Review manually</button>}

                    {['NONE','REJECTED','FAILED'].includes(src.aiStatus) && (

                      <button

                        onClick={() => handleTriggerAiJob(src)}

                        className="px-3 py-1.5 bg-amber-50 text-amber-900 border border-amber-300 rounded-lg text-sm font-semibold hover:bg-amber-100 flex items-center gap-1.5 transition-colors shadow-2xs"

                      >

                        <Sparkles className="w-3.5 h-3.5 text-amber-600" />

                        <span>{src.aiStatus === 'FAILED' ? 'Retry draft processing' : 'Prepare a draft'}</span>

                      </button>

                    )}



                    {hasReadyProposal && (

                      <button

                        onClick={() => handleOpenProposal(src)}

                        className="px-3 py-1.5 bg-amber-500 text-white rounded-lg text-sm font-semibold hover:bg-amber-600 flex items-center gap-1.5 transition-colors shadow-xs"

                      >

                        <Sparkles className="w-3.5 h-3.5" />

                        <span>Review AI Proposal</span>

                      </button>

                    )}



                    {isApproved && (

                      <span className="text-sm text-emerald-700 font-medium flex items-center gap-1">

                        <Check className="w-4 h-4" />

                        Approved in Timeline

                      </span>

                    )}

                  </div>

                </div>

              </div>

            );

          })

        )}

      </div>



      {/* Approved Interaction Timeline */}

      <div className="pt-6 border-t border-neutral-200 space-y-4">

        <div>

          <h2 className="text-base font-semibold text-neutral-900 tracking-tight">

            Approved relationship timeline ({approvedInteractions.length})

          </h2>

          <p className="text-sm text-neutral-500 mt-0.5">

            Authoritative relationship records approved by Relationship Managers

          </p>

        </div>



        <div className="space-y-3">

          {approvedInteractions.length === 0 ? (

            <div className="p-6 bg-white border border-neutral-200 rounded-lg text-center text-sm text-neutral-500">

              No approved interactions in client timeline yet.

            </div>

          ) : (

            approvedInteractions.map((item) => (

              <div

                key={item.id}

                className="bg-white border border-neutral-200 rounded-lg p-4 shadow-2xs space-y-2 border-l-4 border-l-emerald-600"

              >

                <div className="flex items-center justify-between">

                  <h4 className="text-sm font-semibold text-neutral-900">{item.title}</h4>

                  <span className="text-sm font-sans text-neutral-500">

                    {item.timestamp.replace('T', ' ').slice(0, 16)}

                  </span>

                </div>

                <p className="text-sm text-neutral-700 leading-relaxed">{item.summary}</p>

                {item.keyPoints && item.keyPoints.length > 0 && (

                  <div className="space-y-1 pt-1">

                    <span className="text-sm font-semibold text-neutral-500 block">Key Grounded Items:</span>

                    <ul className="list-disc pl-4 text-sm text-neutral-600 space-y-0.5">

                      {item.keyPoints.map((pt, i) => (

                        <li key={i}>{pt}</li>

                      ))}

                    </ul>

                  </div>

                )}

                <div className="text-sm text-neutral-400 font-sans pt-1">

                  Approved by {item.approvedByStaffName} · Ref: {item.id}

                </div>

              </div>

            ))

          )}

        </div>

      </div>



      {/* Capture Note Modal */}

      <Modal

        isOpen={isNoteModalOpen}

        onClose={() => setIsNoteModalOpen(false)}

        title="Capture Client Interaction Note"

        description="Records an unedited relationship interaction for client file."

      >

        <form onSubmit={handleCreateNote} className="space-y-4">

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

            <button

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



      <Modal isOpen={!!manualSource} onClose={() => setManualSource(null)} title="Review and approve a manual summary" description="Your explicit approval creates a relationship timeline record. Add follow-up tasks in the Tasks tab."><form onSubmit={saveManual} className="space-y-4"><label className="block text-sm font-medium">Approved summary<textarea required rows={6} value={manualSummary} onChange={event => setManualSummary(event.target.value)} className="w-full border border-neutral-300 rounded-lg p-3 mt-2" /></label><button type="submit" disabled={savingManual} className="px-4 py-2 rounded-lg bg-blue-600 text-white disabled:opacity-50">{savingManual ? 'Saving…' : 'Approve summary'}</button></form></Modal>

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

            <button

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
