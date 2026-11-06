import React, { useState, useEffect, useRef } from 'react';
import { useApi } from '../../api';
import { LoadingState } from '../../components/Feedback';
import './review-workspace.css';
import { WealthSourceEditor } from './WealthSourceEditor';
import { DocumentUploader } from './DocumentUploader';
import { DOCUMENT_CATEGORIES } from '../../components/files/fileRules';
import { WealthSourceDeclaration, OnboardingReview, EvidenceDocumentType } from '../../types';
import { StatusBadge, Modal, Alert, PageHeader, SectionHeader, EmptyState, Skeleton } from '../../components/UI';
import { FileText, Upload, CheckCircle2, AlertTriangle, ExternalLink, Loader2, RefreshCw, Eye, Shield, FileCheck } from 'lucide-react';

interface EvidenceReviewTabProps {

  clientId: string;
  onClientChanged?: () => void;
  clientName: string;

}

export const EvidenceReviewTab: React.FC<EvidenceReviewTabProps> = ({ clientId, clientName, onClientChanged }) => {

  const api = useApi();
  const fetchSequence = useRef(0);



  const [review, setReview] = useState<OnboardingReview | null>(null);

  const [isLoading, setIsLoading] = useState<boolean>(true);

  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const [successNotice, setSuccessNotice] = useState<string | null>(null);

  // Upload Registration Modal

  const [isUploadModalOpen, setIsUploadModalOpen] = useState<boolean>(false);

  const [uploadDocType, setUploadDocType] = useState<EvidenceDocumentType | undefined>(undefined);
  const [declarationNotes, setDeclarationNotes] = useState('');

  const [sourceOfFunds, setSourceOfFunds] = useState('');

  const [sourceOfWealth, setSourceOfWealth] = useState('');

  const [declaredAddress, setDeclaredAddress] = useState('');
  const [wealthSources, setWealthSources] = useState<WealthSourceDeclaration[]>([]);

  const [reopenReason, setReopenReason] = useState('');

  const [categoryChoices, setCategoryChoices] = useState<Record<string, EvidenceDocumentType>>({});

  const [classifyingId, setClassifyingId] = useState<string | null>(null);

  async function classifyDocument(evidenceId: string, expectedVersion: number) {
    const documentType = categoryChoices[evidenceId];
    if (!documentType) return;
    setClassifyingId(evidenceId); setErrorMessage(null);
    try {
      await api.classifyEvidence(clientId, evidenceId, documentType, expectedVersion);
      setCategoryChoices(({ [evidenceId]: _done, ...rest }) => rest);
      setSuccessNotice('Category saved. The document now goes through the usual extraction and review.');
      await fetchReview();
    } catch (error: any) { setErrorMessage(error.message || 'The category could not be saved.'); }
    finally { setClassifyingId(null); }
  }

  const [reopening, setReopening] = useState(false);

  const [candidateDecisions, setCandidateDecisions] = useState<Record<string, { candidateId: string; disposition: 'APPROVED' | 'REJECTED' | 'OVERRIDDEN'; reason: string; value?: string }>>({});

  async function reopenReview(event: React.FormEvent) {

    event.preventDefault(); if (!review) return; setReopening(true);

    try { const result = await api.reopenOnboarding(clientId, reopenReason, review.reviewVersion); setReview(result); setCandidateDecisions({}); setReopenReason(''); setDeclarationNotes(''); setSourceOfFunds(''); setSourceOfWealth(''); setDeclaredAddress(''); setWealthSources([]); setDecisionNotes(''); setSuccessNotice('A new evidence review cycle is open. Historical originals remain separate.'); }

    catch (error: any) { setErrorMessage(error.message || 'The review could not be reopened.'); }

    finally { setReopening(false); }

  }

  const [savingDeclarations, setSavingDeclarations] = useState(false);

  const saveDeclarations = async (event: React.FormEvent) => {

    event.preventDefault(); if (!review) return; setSavingDeclarations(true);

    try { const updated = await api.setDeclarations(clientId, declarationNotes, review.reviewVersion, { sourceOfFunds, sourceOfWealth, declaredFields: declaredAddress ? { address: declaredAddress } : {}, wealthSources }); setReview(updated); setSuccessNotice('Declarations and category-specific checklist recorded for review.'); }

    catch (error: any) { setErrorMessage(error.message || 'Declarations could not be saved.'); }

    finally { setSavingDeclarations(false); }

  };

  const [decisionNotes, setDecisionNotes] = useState<string>('');
  const [decisionError, setDecisionError] = useState<string | null>(null);
  const decisionNotesField = useRef<HTMLTextAreaElement>(null);
  const decisionErrorMessage = useRef<HTMLParagraphElement>(null);

  const [isSubmittingDecision, setIsSubmittingDecision] = useState<boolean>(false);

  // Selected Evidence Preview URL modal

  const [selectedPreviewUrl, setSelectedPreviewUrl] = useState<string | null>(null);
  const [previewExpirySeconds, setPreviewExpirySeconds] = useState(0);

  const [isLoadingPreview, setIsLoadingPreview] = useState<boolean>(false);

  const fetchReview = async (preserveDrafts = true) => {

    const sequence = ++fetchSequence.current;

    setIsLoading(true);

    setErrorMessage(null);

    try {

      const data = await api.getOnboardingReview(clientId);

      if (sequence !== fetchSequence.current) return;

      setReview(data);

      if (!preserveDrafts) {

      setDeclarationNotes(data.declarationNotes || '');

      setSourceOfFunds(data.structuredDeclarations?.sourceOfFunds || '');

      setSourceOfWealth(data.structuredDeclarations?.sourceOfWealth || '');

      setDeclaredAddress(data.structuredDeclarations?.declaredFields?.address || '');
      setWealthSources(data.structuredDeclarations?.wealthSources || []);

      setCandidateDecisions({});

      setDecisionNotes('');
      }

    } catch (err: any) {

      if (sequence === fetchSequence.current) setErrorMessage(err.message || 'Failed to load onboarding evidence review.');

    } finally {

      if (sequence === fetchSequence.current) setIsLoading(false);

    }

  };

  useEffect(() => {

    setReview(null);
    setCandidateDecisions({});
    fetchReview(false);
    return () => { fetchSequence.current += 1; };

  }, [clientId]);

  useEffect(() => {

    if (!review?.activeOcrJobs.some(job => ['PENDING', 'RUNNING'].includes(job.status))) return;

    let cancelled = false;
    const timer = window.setInterval(() => { api.getOnboardingReview(clientId).then(data => {
      if (!cancelled) setReview(current => !current || data.reviewVersion >= current.reviewVersion ? data : current);
    }).catch((err) => { if (!cancelled) setErrorMessage(err.message); }); }, 2000);

    return () => { cancelled = true; window.clearInterval(timer); };

  }, [clientId, review?.activeOcrJobs.map(job => `${job.jobId}:${job.status}`).join(',')]);

  const handleInspectOriginal = async (evidenceId?: string) => {

    if (!evidenceId) return;

    setIsLoadingPreview(true);

    try {

      const res = await api.getEvidenceAccessUrl(evidenceId);

      setSelectedPreviewUrl(res.accessUrl);
      setPreviewExpirySeconds(res.expiresInSeconds);

    } catch (err: any) {

      setErrorMessage(err.message || 'Failed to issue original evidence access URL.');

    } finally {

      setIsLoadingPreview(false);

    }

  };

  const handleRecordFinalDecision = async (

    decision: 'APPROVED' | 'REJECTED' | 'ADDITIONAL_EVIDENCE_REQUESTED'

  ) => {

    if (!review) return;

    const decisions = Object.values(candidateDecisions).map(({ candidateId, disposition, reason, value }) => ({ candidateId, disposition, reason, ...(disposition === 'OVERRIDDEN' ? { value } : {}) }));

    // Shown beside the decision buttons: the page-top alert is out of view from here.
    const refuse = (message: string, focus: () => void) => { setDecisionError(message); window.setTimeout(focus); };
    setDecisionError(null);
    if (decisions.some(item => item.reason.trim().length < 5 || (item.disposition === 'OVERRIDDEN' && !item.value?.trim()))) { refuse('Every selected candidate decision needs a reason of at least five characters and an override value when applicable.', () => decisionErrorMessage.current?.focus()); return; }

    if (decision === 'APPROVED' && review.activeOcrJobs.flatMap(job => job.extractions).some(candidate => candidate.disposition === 'PENDING_REVIEW' && (!candidate.candidateId || !candidateDecisions[candidate.candidateId]))) { refuse('Explicitly resolve every pending candidate before approving onboarding.', () => decisionErrorMessage.current?.focus()); return; }

    if (decisionNotes.trim().length < 5) { refuse('Record decision notes of at least five characters before choosing an outcome.', () => decisionNotesField.current?.focus()); return; }

    setIsSubmittingDecision(true);

    setErrorMessage(null);

    try {

      const client = await api.getClient(clientId);

      await api.decideOnboarding(clientId, decision, decisionNotes, {}, review.reviewVersion, client.version, decisions);

      setSuccessNotice(`Onboarding evidence disposition recorded as: ${decision}`);
      onClientChanged?.();

      fetchReview(false);

    } catch (err: any) {

      setErrorMessage(err.message || 'Failed to record onboarding decision.');

    } finally {

      setIsSubmittingDecision(false);

    }

  };

  if (isLoading && !review) {
    return <div className="review-workspace" aria-busy="true" aria-label="Loading evidence review">
      <LoadingState label="Retrieving the current evidence review…" compact />
      <Skeleton className="h-24 w-full" />
      <div className="grid lg:grid-cols-3 gap-5"><Skeleton className="h-64" /><Skeleton className="h-64 lg:col-span-2" /></div>
      <Skeleton className="h-80 w-full" />
    </div>;
  }

  if (!review) return <div className="review-workspace">
    {errorMessage && <Alert type="error" title="Evidence review unavailable">{errorMessage}</Alert>}
    <EmptyState title="Evidence review could not be loaded" description="Try again to retrieve the current review and its saved documents." action={<button className="review-button review-button-primary" onClick={() => fetchReview(false)}>Try again</button>} />
  </div>;

  const closed = ['APPROVED', 'REJECTED'].includes(review.status);
  const allExtractions = review.activeOcrJobs.flatMap(job => job.extractions);
  const pendingCount = allExtractions.filter(candidate => candidate.disposition === 'PENDING_REVIEW').length;
  const draftCount = Object.keys(candidateDecisions).length;
  const missingCount = review.evidenceChecklist.filter(item => item.isMandatory && !item.isSatisfied).length;
  const processingCount = review.activeOcrJobs.filter(job => ['PENDING', 'RUNNING'].includes(job.status)).length;

  return <div className="review-workspace">
    <PageHeader eyebrow="Client due diligence" title="Evidence & onboarding" description="Collect declarations, inspect original documents and make an explicit review decision."
      actions={<div className="flex flex-wrap gap-2"><button className="review-button review-button-primary" disabled={closed} onClick={() => { setUploadDocType(undefined); setIsUploadModalOpen(true); }}><Upload size={16} />Upload documents</button><button className="review-button" onClick={() => fetchReview()} disabled={isLoading}><RefreshCw className={isLoading ? 'w-4 h-4 animate-spin' : 'w-4 h-4'} />Refresh review</button></div>}>
      <div className="flex flex-wrap items-center gap-3 text-sm"><StatusBadge status={review.status} variant={review.status === 'APPROVED' ? 'success' : review.status === 'REJECTED' ? 'danger' : 'warning'} /><span className="text-neutral-500">Cycle {review.reviewCycle || 1}</span></div>
    </PageHeader>

    {errorMessage && !isUploadModalOpen && <Alert type="error" title="Evidence review needs attention" onDismiss={() => setErrorMessage(null)}>{errorMessage}</Alert>}
    {successNotice && <Alert type="success" title="Review updated" onDismiss={() => setSuccessNotice(null)}>{successNotice}</Alert>}

    <div className="review-metrics" aria-label="Evidence review summary">
      <div><span>Required evidence missing</span><strong>{missingCount}</strong><small>Based on this cycle's checklist</small></div>
      <div><span>Pending candidate decisions</span><strong>{pendingCount}</strong><small>{draftCount ? `${draftCount} draft choices · not yet saved` : 'Each needs explicit human review'}</small></div>
      <div><span>Documents processing</span><strong>{processingCount}</strong><small>Processing does not approve evidence</small></div>
      <div><span>Client declarations</span><StatusBadge status={review.declarationStatus} variant={review.declarationStatus === 'VERIFIED' ? 'success' : review.declarationStatus === 'MISSING' ? 'neutral' : 'warning'} /><small>Saved separately from approved facts</small></div>
    </div>

    <div className="review-policy-note"><Shield className="w-5 h-5 shrink-0" /><p><strong>Your review controls the outcome.</strong> Extracted values are proposals. Inspect the exact original, resolve discrepancies and record every candidate decision. Evidence approval and client Manual Verification in Overview are separate actions.</p></div>

    <div className="grid xl:grid-cols-[minmax(0,1fr)_minmax(0,1.45fr)] gap-5 items-start">
      <section className="review-panel">
        <SectionHeader title="1. Client declarations" description="Compare the client's stated source of funds and wealth with their supporting originals." />
        {closed ? <div className="space-y-4">
          <div className="review-definition"><span>Source of funds</span><p>{review.structuredDeclarations?.sourceOfFunds || 'Not recorded'}</p></div>
          <div className="review-definition"><span>Source of wealth</span><p>{review.structuredDeclarations?.sourceOfWealth || 'Not recorded'}</p></div>
          {review.structuredDeclarations?.declaredFields?.address && <div className="review-definition"><span>Declared address</span><p>{review.structuredDeclarations.declaredFields.address}</p></div>}
          <div className="review-definition"><span>Declaration notes</span><p>{review.declarationNotes || 'No notes on file.'}</p></div>
          {!!review.structuredDeclarations?.wealthSources?.length && <div className="review-definition"><span>Declared wealth categories</span><ul className="space-y-1 mt-2">{review.structuredDeclarations.wealthSources.map(source => <li key={source.category} className="text-sm capitalize">{source.category.replaceAll('_', ' ').toLowerCase()}{source.declaredAmount ? ` · ${source.currency || 'SGD'} ${source.declaredAmount}` : ''}{source.ownerName ? ` · ${source.ownerName}` : ''}</li>)}</ul></div>}
        </div> : <form onSubmit={saveDeclarations} className="space-y-4">
          <label className="review-label">Source of funds <span className="review-required">Required</span><textarea required minLength={5} maxLength={1000} rows={3} value={sourceOfFunds} onChange={event => setSourceOfFunds(event.target.value)} placeholder="Describe the origin of funds used for this relationship." /></label>
          <label className="review-label">Source of wealth <span className="review-required">Required</span><textarea required minLength={5} maxLength={1000} rows={3} value={sourceOfWealth} onChange={event => setSourceOfWealth(event.target.value)} placeholder="Describe how the client accumulated their wealth." /></label>
          <label className="review-label">Declared residential address <span className="review-optional">Optional</span><input maxLength={400} value={declaredAddress} onChange={event => setDeclaredAddress(event.target.value)} /></label>
          <WealthSourceEditor value={wealthSources} onChange={setWealthSources} />
          <label className="review-label">Declaration review notes <span className="review-required">Required</span><textarea id="declaration-notes" required minLength={5} rows={3} value={declarationNotes} onChange={event => setDeclarationNotes(event.target.value)} placeholder="Document what the client declared and what you reviewed." /></label>
          <button type="submit" disabled={savingDeclarations} className="review-button review-button-primary">{savingDeclarations && <Loader2 className="w-4 h-4 animate-spin" />}{savingDeclarations ? 'Saving declarations…' : 'Save declarations'}</button>
          <p className="review-help">Saving declarations updates the checklist. Extracted values still need review.</p>
        </form>}
      </section>

      <section className="review-panel">
        <SectionHeader title="2. Supporting evidence" description="Checklist requirements reflect the current declarations and evidence rules."
          actions={<button className="review-button review-button-primary" onClick={() => { setErrorMessage(null); setUploadDocType(undefined); setIsUploadModalOpen(true); }} disabled={closed} title={closed ? 'Open a new review cycle to add documents.' : undefined}><Upload className="w-4 h-4" />Upload document</button>} />
        {!!review.unclassifiedEvidence?.length && <div className="review-unclassified" aria-label="Emailed documents awaiting a category">
          <h4 className="text-sm font-semibold">Emailed documents need a category</h4>
          <p className="review-help">The client sent these by email without saying what they are. Choose a category so they count towards the checklist and go through extraction.</p>
          <ul className="space-y-3 mt-3">{review.unclassifiedEvidence.map(item => <li key={item.evidenceId} className="review-checklist-item">
            <div className="review-check-icon"><AlertTriangle className="w-5 h-5" /></div>
            <div className="min-w-0 flex-1"><h4>{item.fileName}</h4>{item.uploadedAt && <p>Received {new Date(item.uploadedAt).toLocaleString()}</p>}</div>
            <label className="review-label sr-only" htmlFor={`category-${item.evidenceId}`}>Category for {item.fileName}</label>
            <select id={`category-${item.evidenceId}`} value={categoryChoices[item.evidenceId] || ''} disabled={closed || classifyingId === item.evidenceId}
              onChange={event => setCategoryChoices(choices => ({ ...choices, [item.evidenceId]: event.target.value as EvidenceDocumentType }))}>
              <option value="" disabled>Choose a category</option>
              {DOCUMENT_CATEGORIES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
            <button className="review-button review-button-primary" disabled={closed || !categoryChoices[item.evidenceId] || classifyingId === item.evidenceId}
              onClick={() => classifyDocument(item.evidenceId, item.version)}>{classifyingId === item.evidenceId && <Loader2 className="w-4 h-4 animate-spin" />}Save category</button>
            <button className="review-button" onClick={() => handleInspectOriginal(item.evidenceId)} disabled={isLoadingPreview}><Eye className="w-4 h-4" /><span>Original</span></button>
          </li>)}</ul>
          {closed && <p className="review-help mt-2">This cycle is closed. Open a new review cycle to classify these documents.</p>}
        </div>}
        <div className="review-checklist">
          {review.evidenceChecklist.map((item, index) => <div key={`${item.type}-${index}`} className="review-checklist-item">
            <div className={item.isSatisfied ? 'review-check-icon is-complete' : 'review-check-icon'}>{item.isSatisfied ? <CheckCircle2 className="w-5 h-5" /> : <FileText className="w-5 h-5" />}</div>
            <div className="min-w-0 flex-1"><h4>{item.label}</h4><p>{item.isMandatory ? 'Required' : 'Supporting evidence'} · {item.isSatisfied ? 'Evidence present — inspect the original' : 'Awaiting evidence'}</p>{item.acceptedTypes?.length ? <span className="review-help">Accepted: {item.acceptedTypes.map(type => type.replaceAll('_', ' ').toLowerCase()).join(', ')}</span> : null}</div>
            {!item.isSatisfied && !closed && <button className="review-button" onClick={() => { setUploadDocType(item.acceptedTypes?.length === 1 ? item.acceptedTypes[0] : undefined); setIsUploadModalOpen(true); }}><Upload size={14} />Add evidence</button>}
            {item.evidenceId && <button className="review-button" onClick={() => handleInspectOriginal(item.evidenceId)} disabled={isLoadingPreview}><Eye className="w-4 h-4" /><span>Original</span></button>}
          </div>)}
        </div>
        {closed && <p className="review-help mt-4">This cycle is closed. Open a new review cycle below to register additional evidence.</p>}
        {!!review.activeOcrJobs.length && <div className="mt-5 pt-5 border-t border-neutral-200">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <h4 className="text-sm font-semibold">Document processing</h4>
            <span className="text-xs text-neutral-500">Max 2 concurrent provider jobs · Additional files queue automatically</span>
          </div>
          <div className="space-y-3">{review.activeOcrJobs.map(job => <div key={job.jobId} className="review-job">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="min-w-0">
                <span className="text-sm font-medium">{job.fileName || 'Document extraction'}</span>
                {job.createdAt && (
                  <span className="block text-xs text-neutral-500 mt-0.5">
                    {job.status === 'COMPLETED' && job.completedAt
                      ? `Completed at ${new Date(job.completedAt).toLocaleTimeString()}`
                      : `Queued at ${new Date(job.createdAt).toLocaleTimeString()}`}
                  </span>
                )}
              </div>
              <StatusBadge
                status={job.status === 'PENDING' ? 'QUEUED' : job.status}
                variant={job.status === 'FAILED' ? 'danger' : job.status === 'COMPLETED' ? 'success' : job.status === 'RUNNING' ? 'info' : 'warning'}
              />
            </div>
            {job.status === 'PENDING' && (
              <div className="mt-3 space-y-1">
                <progress className="review-progress" value={0} max={100} aria-label="Document extraction progress" />
                <LoadingState label="Queued — waiting for worker capacity (cap of 2 concurrent Textract jobs)…" compact background />
              </div>
            )}
            {job.status === 'RUNNING' && (
              <div className="mt-3 space-y-1">
                <progress className="review-progress" value={job.progressPercent || 40} max={100} aria-label="Document extraction progress" />
                <LoadingState label="Awaiting document extraction (running with provider)…" compact background />
              </div>
            )}
            {job.status === 'FAILED' ? (
              <div className="p-3 bg-rose-50 border border-rose-200 rounded-lg text-sm text-rose-800 mt-2 space-y-1">
                <p className="font-medium">Document processing failed</p>
                <p>{job.errorMessage || 'The original could not be decoded or processed.'}</p>
                <p className="text-xs text-rose-600">
                  In-place reprocessing of corrupted or unsupported files is not supported. To recover, reject this cycle or request additional evidence below, then upload a fresh original in a new cycle.
                </p>
                <div className="pt-1 flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      const el = document.querySelector('.review-final-decision') || document.querySelector('.review-panel:last-of-type');
                      if (el) el.scrollIntoView({ behavior: 'smooth' });
                    }}
                    className="text-xs font-semibold underline text-rose-700 hover:text-rose-900 cursor-pointer"
                  >
                    Go to review decision &darr;
                  </button>
                </div>
              </div>
            ) : job.errorMessage ? (
              <p className="text-sm text-rose-700 mt-2">{job.errorMessage}</p>
            ) : null}
            {job.notice && <p className="review-help mt-2">{job.notice}</p>}
            <div className="flex flex-wrap items-center justify-between gap-2 mt-3"><span className="review-help">{job.extractions.length} extracted candidates</span><button className="review-text-button" onClick={() => handleInspectOriginal(job.evidenceId)} disabled={isLoadingPreview}><ExternalLink className="w-3.5 h-3.5" />Inspect exact original</button></div>
            {job.rawText && <details className="review-disclosure mt-3"><summary>Recognized text</summary><pre className="review-raw-text">{job.rawText}</pre><p className="review-help mt-2">Recognized text is evidence for review, not an approved client profile.</p></details>}
          </div>)}</div>
        </div>}
      </section>
    </div>

    <section className="review-panel">
      <SectionHeader title="3. Review extracted candidates" description="Compare the candidate with the current approved value, its source and any findings. Draft choices are saved only with the final review decision."
        actions={<span className="review-count">{pendingCount} pending · {draftCount} draft</span>} />
      {allExtractions.length === 0 ? <EmptyState title="No extracted candidates yet" description={processingCount ? 'Documents are processing. Keep reviewing originals; saved candidates will appear when extraction finishes.' : 'Upload supporting documents to begin. Unsupported layouts may produce recognized text without mapped fields.'} /> :
        <div className="space-y-4">{review.activeOcrJobs.filter(job => job.extractions.length > 0).map((job, documentIndex) => <div key={job.jobId} className="review-document-group">
          <div className="review-document-heading"><div><h4 className="text-sm font-semibold">{job.fileName || `Candidates from document ${documentIndex + 1}`}</h4></div><button className="review-button" onClick={() => handleInspectOriginal(job.evidenceId)} disabled={isLoadingPreview}><Eye className="w-4 h-4" />Inspect original</button></div>
          {(() => {
            const attentionList: typeof job.extractions = [];
            const completedList: typeof job.extractions = [];
            for (const ext of job.extractions) {
              const candidateId = ext.candidateId;
              const draft = candidateId ? candidateDecisions[candidateId] : undefined;
              const isDecided = Boolean(draft?.disposition || (ext.disposition && ext.disposition !== 'PENDING_REVIEW'));
              const hasFinding = Boolean(ext.isLowConfidence || ext.isMismatch || ext.parseIssue);
              if (isDecided && !hasFinding) {
                completedList.push(ext);
              } else {
                attentionList.push(ext);
              }
            }

            const renderCard = (ext: typeof job.extractions[0], index: number) => {
              const candidateId = ext.candidateId;
              const draft = candidateId ? candidateDecisions[candidateId] : undefined;
              const updateDraft = (patch: Partial<NonNullable<typeof draft>>) => {
                if (!candidateId) return;
                setCandidateDecisions(previous => ({
                  ...previous,
                  [candidateId]: { candidateId, disposition: 'APPROVED', reason: '', ...previous[candidateId], ...patch }
                }));
              };
              const fieldIdentifier = candidateId ? `${ext.fieldLabel} ${candidateId}` : `${ext.fieldLabel}, document ${documentIndex + 1}, field ${index + 1}`;
              const isRawBox = Boolean(ext.boundingBoxLabel && (ext.boundingBoxLabel.includes('{') || ext.boundingBoxLabel.includes('pixels:')));
              const displaySource = isRawBox ? `Page ${ext.pageNumber}` : `Page ${ext.pageNumber}${ext.boundingBoxLabel ? ` · ${ext.boundingBoxLabel}` : ''}`;

              return (
                <article key={candidateId || index} className="review-candidate">
                  <div className="review-candidate-main">
                    <div className="flex flex-wrap justify-between items-start gap-3">
                      <div>
                        <h4>{ext.fieldLabel}</h4>
                        <p className="review-help">{displaySource}</p>
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <StatusBadge status={ext.disposition} variant={ext.disposition === 'APPROVED' ? 'success' : ext.disposition === 'REJECTED' ? 'danger' : ext.disposition === 'PENDING_REVIEW' ? 'warning' : 'info'} />
                        <span className="review-confidence">{Math.round(ext.confidencePercent)}% confidence</span>
                      </div>
                    </div>
                    <div className="review-value-comparison">
                      <div>
                        <span>Extracted candidate</span>
                        <p>{ext.extractedValue || 'No value extracted'}</p>
                        {ext.valueType && <small>{ext.valueType} · {ext.normalizedValue || 'Needs correction'} {ext.currency || ''} {ext.incomePeriod || ''}</small>}
                      </div>
                      <div>
                        <span>Current approved profile</span>
                        <p>{ext.currentApprovedValue || 'No approved value'}</p>
                      </div>
                    </div>
                    {ext.disposition === 'OVERRIDDEN' && ext.overrideValue && (
                      <p className="review-help mt-3"><strong>Saved corrected value:</strong> {ext.overrideValue}</p>
                    )}
                    {(ext.isLowConfidence || ext.isMismatch || ext.parseIssue) ? (
                      <div className="review-findings">
                        {ext.isLowConfidence && <span><AlertTriangle className="w-3.5 h-3.5" />Low confidence</span>}
                        {ext.isMismatch && <span><AlertTriangle className="w-3.5 h-3.5" />Profile mismatch</span>}
                        {ext.parseIssue && <p>{ext.parseIssue}</p>}
                      </div>
                    ) : (
                      <p className="review-help mt-3">No confidence or profile mismatch flag. Human review is still required.</p>
                    )}
                    {ext.sourceQuote && <blockquote className="review-source-quote">“{ext.sourceQuote}”</blockquote>}
                    {isRawBox && ext.boundingBoxLabel && (
                      <details className="mt-2 text-xs text-neutral-500">
                        <summary className="cursor-pointer font-medium hover:text-neutral-700 select-none">Source geometry &amp; coordinates</summary>
                        <pre className="mt-1 p-1.5 bg-neutral-50 rounded border border-neutral-200 overflow-x-auto text-[11px] font-mono whitespace-pre-wrap">{ext.boundingBoxLabel}</pre>
                      </details>
                    )}
                  </div>
                  <div className="review-candidate-decision">
                    <label className="review-label">Your decision
                      <select
                        aria-label={`Disposition for ${fieldIdentifier}`}
                        disabled={!candidateId || closed}
                        value={draft?.disposition || ''}
                        onChange={event => {
                          if (event.target.value) updateDraft({ disposition: event.target.value as 'APPROVED' | 'REJECTED' | 'OVERRIDDEN' });
                          else if (candidateId) setCandidateDecisions(previous => { const next = { ...previous }; delete next[candidateId]; return next; });
                        }}
                      >
                        <option value="">{ext.disposition === 'PENDING_REVIEW' ? 'Choose a decision' : `Saved: ${ext.disposition.toLowerCase()}`}</option>
                        <option value="APPROVED">Approve extracted value</option>
                        <option value="REJECTED">Reject candidate</option>
                        <option value="OVERRIDDEN">Use a corrected value</option>
                      </select>
                    </label>
                    {draft?.disposition === 'OVERRIDDEN' && (
                      <label className="review-label">Corrected value
                        <input
                          aria-label={`Corrected value for ${fieldIdentifier}`}
                          value={draft.value || ''}
                          onChange={event => updateDraft({ value: event.target.value })}
                          maxLength={400}
                          placeholder="Enter the reviewed value"
                        />
                      </label>
                    )}
                    {draft && (
                      <label className="review-label">Decision reason
                        <textarea
                          aria-label={`Decision reason for ${fieldIdentifier}`}
                          rows={2}
                          value={draft.reason}
                          onChange={event => updateDraft({ reason: event.target.value })}
                          minLength={5}
                          maxLength={1000}
                          placeholder="Explain your decision (at least 5 characters)."
                        />
                      </label>
                    )}
                    {!candidateId && <p className="text-xs text-rose-700">This extracted value cannot be reviewed. Upload and process the original again.</p>}
                    <p className="review-help">{draft ? 'Unsaved draft · included in your final review decision.' : closed ? 'Saved decision in this closed cycle.' : 'Selecting a choice does not save or approve it.'}</p>
                  </div>
                </article>
              );
            };

            return (
              <>
                {attentionList.map((ext, idx) => renderCard(ext, idx))}
                {completedList.length > 0 && (
                  <details className="review-disclosure mt-3 bg-neutral-50/70 rounded-lg border border-neutral-200 p-3" open={attentionList.length === 0}>
                    <summary className="cursor-pointer font-medium text-sm text-neutral-700 hover:text-neutral-900 select-none flex items-center justify-between">
                      <span>Completed candidate decisions ({completedList.length})</span>
                      <span className="text-xs text-neutral-500 font-normal">Click to toggle list</span>
                    </summary>
                    <div className="space-y-4 mt-3">
                      {completedList.map((ext, idx) => renderCard(ext, attentionList.length + idx))}
                    </div>
                  </details>
                )}
              </>
            );
          })()}
        </div>)}</div>}
    </section>

    {!!review.reconciliation?.flags.length && <Alert type="warning" title="Reconciliation findings to address"><ul className="list-disc pl-4 space-y-1">{review.reconciliation.flags.map((flag, index) => <li key={`${flag.code}-${index}`}>{flag.message}{flag.fieldKey ? ` (${flag.fieldKey})` : ''}</li>)}</ul></Alert>}

    {closed ? <section className="review-panel">
      <SectionHeader title={`Review cycle ${review.reviewCycle || 1} is closed`} description="Earlier originals and decisions remain historical. Open a new cycle explicitly to collect new declarations and evidence." />
      {review.agentDecisionNotes && <div className="review-definition mb-4"><span>Saved review decision notes</span><p>{review.agentDecisionNotes}</p></div>}
      <form onSubmit={reopenReview} className="space-y-4"><label className="review-label">Reason for reopening<textarea required minLength={5} maxLength={1000} rows={2} value={reopenReason} onChange={event => setReopenReason(event.target.value)} /></label><button disabled={reopening} className="review-button review-button-primary">{reopening ? 'Opening review…' : 'Open a new review cycle'}</button></form>
    </section> : <section className="review-panel review-final-decision">
      <SectionHeader title="4. Complete your evidence review" description="Review your choices and record the outcome. Refresh if another staff member changes the record." />
      <div className="review-decision-context"><span><FileCheck className="w-4 h-4" />{draftCount} candidate draft choices</span><span><FileText className="w-4 h-4" />{pendingCount} saved candidates awaiting review</span></div>
      <label className="review-label">Decision notes (required)<textarea ref={decisionNotesField} aria-label="Decision notes" aria-required="true" aria-invalid={!!decisionError && decisionNotes.trim().length < 5} aria-describedby={decisionError ? 'evidence-decision-error' : undefined} rows={3} value={decisionNotes} onChange={event => { setDecisionNotes(event.target.value); setDecisionError(null); }} placeholder="Document the originals inspected, discrepancies resolved and the basis for your decision." /></label>
      <p className="review-help mt-3">Approval requires explicit resolution of all pending candidates and the current evidence checks. This action does not verify or activate the client.</p>
      {decisionError && <p ref={decisionErrorMessage} id="evidence-decision-error" role="alert" tabIndex={-1} className="mt-3 text-sm font-medium text-rose-700">{decisionError}</p>}
      <div className="evidence-decision-actions flex flex-wrap items-center justify-end gap-2 pt-4 mt-4 border-t border-neutral-200">
        <button disabled={isSubmittingDecision} onClick={() => handleRecordFinalDecision('ADDITIONAL_EVIDENCE_REQUESTED')} className="review-button">Request additional evidence</button>
        <button disabled={isSubmittingDecision} onClick={() => handleRecordFinalDecision('REJECTED')} className="review-button review-button-danger">Reject onboarding</button>
        <button disabled={isSubmittingDecision} onClick={() => handleRecordFinalDecision('APPROVED')} className="review-button review-button-primary">{isSubmittingDecision ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle2 className="w-4 h-4" />}Approve evidence review</button>
      </div>
    </section>}

    {!!review.previousCycles?.length && (
      <section className="review-panel mt-6">
        <SectionHeader
          title="Previous Review Cycles (History)"
          description="Authorized read-only archive of prior cycle evidence originals, cryptographic lineage, and recorded review decisions."
        />
        <div className="space-y-4">
          {review.previousCycles.map(cycle => (
            <details key={cycle.cycleNumber} className="review-disclosure bg-neutral-50/70 border border-neutral-200 rounded-lg p-4">
              <summary className="cursor-pointer font-semibold text-neutral-800 flex flex-wrap items-center justify-between gap-2 select-none">
                <span>Cycle {cycle.cycleNumber} History</span>
                <span className="text-xs font-normal text-neutral-500">
                  {cycle.decisions.length} {cycle.decisions.length === 1 ? 'decision' : 'decisions'} · {cycle.evidence.length} {cycle.evidence.length === 1 ? 'original' : 'originals'}
                </span>
              </summary>
              <div className="mt-4 space-y-4">
                {cycle.decisions.length > 0 && (
                  <div>
                    <h5 className="text-xs font-semibold uppercase text-neutral-500 mb-2">Cycle Decisions</h5>
                    <div className="space-y-2">
                      {cycle.decisions.map((dec, idx) => (
                        <div key={idx} className="p-3 bg-white rounded border border-neutral-200 text-sm">
                          <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
                            <span className="font-semibold text-neutral-800">{dec.reviewType === 'EVIDENCE_REOPEN' ? 'Reopened' : dec.decision}</span>
                            <span className="text-xs text-neutral-500">{dec.createdAt ? new Date(dec.createdAt).toLocaleString() : 'Recorded'}</span>
                          </div>
                          {dec.reason && <p className="text-neutral-600 mt-1">{dec.reason}</p>}
                        </div>
                      ))}
                    </div>
                  </div>
                )}
                {cycle.evidence.length > 0 && (
                  <div>
                    <h5 className="text-xs font-semibold uppercase text-neutral-500 mb-2">Historical Originals &amp; Lineage</h5>
                    <div className="space-y-2">
                      {cycle.evidence.map(ev => (
                        <div key={ev.evidenceId} className="p-3 bg-white rounded border border-neutral-200 text-sm flex flex-wrap items-center justify-between gap-3">
                          <div className="min-w-0">
                            <div className="font-medium text-neutral-900">{ev.fileName}</div>
                            <div className="text-xs text-neutral-500 mt-0.5 space-x-2">
                              <span>Type: {ev.documentType ? ev.documentType.replaceAll('_', ' ').toLowerCase() : 'document'}</span>
                              <span>·</span>
                              <span>Version: {ev.acceptedVersion || 1}</span>
                              {ev.extractionsCount !== undefined && ev.extractionsCount > 0 && (
                                <>
                                  <span>·</span>
                                  <span>{ev.extractionsCount} extractions</span>
                                </>
                              )}
                              {ev.sha256 && (
                                <>
                                  <span>·</span>
                                  <span className="font-mono" title={ev.sha256}>SHA: {ev.sha256.slice(0, 12)}…</span>
                                </>
                              )}
                            </div>
                          </div>
                          <button
                            type="button"
                            className="review-button text-xs"
                            onClick={() => handleInspectOriginal(ev.evidenceId)}
                            disabled={isLoadingPreview}
                          >
                            <Eye className="w-3.5 h-3.5" />
                            Inspect original
                          </button>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </details>
          ))}
        </div>
      </section>
    )}

    <DocumentUploader key={clientId} clientId={clientId} clientName={clientName} open={isUploadModalOpen} onClose={() => setIsUploadModalOpen(false)} onRequestOpen={() => setIsUploadModalOpen(true)} closed={closed} suggestedCategory={uploadDocType} onSaved={(saved, failed) => { if (!saved) { setSuccessNotice(null); void fetchReview(); return; } setSuccessNotice(`${saved} original${saved === 1 ? '' : 's'} saved${failed ? `; ${failed} need attention` : ''}. Extraction remains queued for human review.`); void fetchReview(); }} />

    <Modal isOpen={!!selectedPreviewUrl} onClose={() => setSelectedPreviewUrl(null)} title="Inspect the original document" description="Compare the saved original with the candidate and its source location." maxWidth="max-w-2xl">
      <div className="review-workspace space-y-4">
        <div className="review-original-link"><FileText className="w-8 h-8" /><div><h3>Protected original document</h3><p>{previewExpirySeconds > 0 ? `This link expires after ${previewExpirySeconds} seconds. Request fresh access when needed.` : "Original access requires your active staff session."}</p></div></div>
        <a href={selectedPreviewUrl || undefined} target="_blank" rel="noopener noreferrer" className="review-button review-button-primary inline-flex"><ExternalLink className="w-4 h-4" />Open original in a new tab</a>
        <p className="review-help">Review original text, amounts, currencies and ownership. Recognition confidence alone does not establish authenticity or approve a value.</p>
        <div className="flex justify-end border-t border-neutral-200 pt-4"><button onClick={() => setSelectedPreviewUrl(null)} className="review-button">Close</button></div>
      </div>
    </Modal>
  </div>;
};
