import React, { useState, useEffect } from 'react';

import { useApi } from '../../api';

import { useAuth } from '../../auth/AuthContext';
import { WealthSourceEditor } from './WealthSourceEditor';
import { WealthSourceDeclaration } from '../../types';

import {

  OnboardingReview,

  EvidenceObject,

  EvidenceDocumentType,

  DocumentOcrJob,

  OcrCandidateExtraction

} from '../../types';

import { DataTable, StatusBadge, Modal, Alert } from '../../components/UI';

import {

  FileText,

  Upload,

  CheckCircle2,

  AlertTriangle,

  XCircle,

  ExternalLink,

  Loader2,

  RefreshCw,

  Eye,

  Check,

  Shield,

  HelpCircle,

  FileCheck,

  Info

} from 'lucide-react';



interface EvidenceReviewTabProps {

  clientId: string;

}



export const EvidenceReviewTab: React.FC<EvidenceReviewTabProps> = ({ clientId }) => {

  const api = useApi();

  const { role } = useAuth();



  const [review, setReview] = useState<OnboardingReview | null>(null);

  const [isLoading, setIsLoading] = useState<boolean>(true);

  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const [successNotice, setSuccessNotice] = useState<string | null>(null);



  // Upload Registration Modal

  const [isUploadModalOpen, setIsUploadModalOpen] = useState<boolean>(false);

  const [uploadDocType, setUploadDocType] = useState<EvidenceDocumentType>('PASSPORT');

  const [uploadFile, setUploadFile] = useState<File | null>(null);

  const [isUploading, setIsUploading] = useState<boolean>(false);

  const [documentJobId, setDocumentJobId] = useState<string | null>(null);

  const [uploadProgress, setUploadProgress] = useState<number>(0);



  const [declarationNotes, setDeclarationNotes] = useState('');

  const [sourceOfFunds, setSourceOfFunds] = useState('');

  const [sourceOfWealth, setSourceOfWealth] = useState('');

  const [declaredAddress, setDeclaredAddress] = useState('');
  const [wealthSources, setWealthSources] = useState<WealthSourceDeclaration[]>([]);

  const [reopenReason, setReopenReason] = useState('');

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

  const [isSubmittingDecision, setIsSubmittingDecision] = useState<boolean>(false);



  // Selected Evidence Preview URL modal

  const [selectedPreviewUrl, setSelectedPreviewUrl] = useState<string | null>(null);

  const [isLoadingPreview, setIsLoadingPreview] = useState<boolean>(false);



  const fetchReview = async () => {

    setIsLoading(true);

    setErrorMessage(null);

    try {

      const data = await api.getOnboardingReview(clientId);

      setReview(data);

      setDeclarationNotes(data.declarationNotes || '');

      setSourceOfFunds(data.structuredDeclarations?.sourceOfFunds || '');

      setSourceOfWealth(data.structuredDeclarations?.sourceOfWealth || '');

      setDeclaredAddress(data.structuredDeclarations?.declaredFields?.address || '');
      setWealthSources(data.structuredDeclarations?.wealthSources || []);

      setCandidateDecisions({});

    } catch (err: any) {

      setErrorMessage(err.message || 'Failed to load onboarding evidence review.');

    } finally {

      setIsLoading(false);

    }

  };



  useEffect(() => {

    fetchReview();

  }, [clientId]);



  useEffect(() => {

    if (!review?.activeOcrJobs.some(job => ['PENDING', 'RUNNING'].includes(job.status))) return;

    const timer = window.setInterval(() => { api.getOnboardingReview(clientId).then(setReview).catch((err) => setErrorMessage(err.message)); }, 2000);

    return () => window.clearInterval(timer);

  }, [clientId, review?.activeOcrJobs.map(job => `${job.jobId}:${job.status}`).join(',')]);



  useEffect(() => {

    if (!documentJobId) return;

    let checks = 0;

    const timer = window.setInterval(async () => {

      if (++checks > 150) { window.clearInterval(timer); setDocumentJobId(null); setErrorMessage('Extraction is still processing. Refresh later to check its saved result.'); return; }

      try {

        const job = await api.getDocumentJob(clientId, documentJobId);

        if (['COMPLETED','PARTIAL'].includes(job.status)) { window.clearInterval(timer); setDocumentJobId(null); await fetchReview(); }

        if (job.status === 'FAILED') { window.clearInterval(timer); setDocumentJobId(null); setErrorMessage(job.errorMessage || 'Extraction failed. Inspect the original and request replacement evidence.'); }

      } catch (error: any) { window.clearInterval(timer); setDocumentJobId(null); setErrorMessage(error.message || 'Extraction status could not be retrieved.'); }

    }, 2000);

    return () => window.clearInterval(timer);

  }, [clientId, documentJobId]);



  const handleRegisterAndUpload = async (e: React.FormEvent) => {

    e.preventDefault();

    if (['APPROVED', 'REJECTED'].includes(review?.status || '')) {
      setErrorMessage('Open a new evidence review cycle before registering another document.');
      return;
    }

    setIsUploading(true);

    setErrorMessage(null);

    setUploadProgress(10);

    try {

      if (!uploadFile) throw new Error('Choose a document first.');

      // Step 1: Register evidence metadata and obtain scoped S3 capabilities

      const registration = await api.registerEvidenceUpload(

        clientId,

        uploadDocType,

        uploadFile.name,

        uploadFile.size,

        uploadFile.type || 'application/octet-stream'

      );



      // Step 2: Direct upload to storage with real progress tracking

      await api.uploadFile(registration, uploadFile, (p) => setUploadProgress(p));



      setDocumentJobId(registration.jobId);

      setIsUploadModalOpen(false);

      setSuccessNotice(`Document ${uploadFile.name} uploaded. Extraction is queued for human review.`);

      fetchReview();

    } catch (err: any) {

      setErrorMessage(err.message || 'Evidence upload failed.');

    } finally {

      setIsUploading(false);

      setUploadProgress(0);

    }

  };



  const handleInspectOriginal = async (evidenceId?: string) => {

    if (!evidenceId) return;

    setIsLoadingPreview(true);

    try {

      const res = await api.getEvidenceAccessUrl(evidenceId);

      setSelectedPreviewUrl(res.accessUrl);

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

    if (decisions.some(item => item.reason.trim().length < 5 || (item.disposition === 'OVERRIDDEN' && !item.value?.trim()))) { setErrorMessage('Every selected candidate decision needs a reason of at least five characters and an override value when applicable.'); return; }

    if (decision === 'APPROVED' && review.activeOcrJobs.flatMap(job => job.extractions).some(candidate => candidate.disposition === 'PENDING_REVIEW' && (!candidate.candidateId || !candidateDecisions[candidate.candidateId]))) { setErrorMessage('Explicitly resolve every pending candidate before approving onboarding.'); return; }

    setIsSubmittingDecision(true);

    setErrorMessage(null);

    try {

      const client = await api.getClient(clientId);

      await api.decideOnboarding(clientId, decision, decisionNotes, {}, review.reviewVersion, client.version, decisions);

      setSuccessNotice(`Onboarding evidence disposition recorded as: ${decision}`);

      fetchReview();

    } catch (err: any) {

      setErrorMessage(err.message || 'Failed to record onboarding decision.');

    } finally {

      setIsSubmittingDecision(false);

    }

  };



  if (isLoading && !review) {

    return (

      <div className="p-12 text-center text-neutral-500 flex flex-col items-center justify-center gap-2">

        <Loader2 className="w-6 h-6 animate-spin text-neutral-400" />

        <p className="text-sm">Loading onboarding evidence records...</p>

      </div>

    );

  }



  const allExtractions = review?.activeOcrJobs.flatMap((j) => j.extractions) || [];



  return (

    <div className="space-y-6">

      {documentJobId && <Alert type="info" title="Extraction queued">The document is saved. Processing continues in the background; keep reviewing the original while the result is prepared.</Alert>}

      {/* Notifications */}

      {errorMessage && (

        <Alert type="error" title="Evidence Review Guard" onDismiss={() => setErrorMessage(null)}>

          {errorMessage}

        </Alert>

      )}

      {successNotice && (

        <Alert type="success" title="Success" onDismiss={() => setSuccessNotice(null)}>

          {successNotice}

        </Alert>

      )}



      <Alert type="warning" title="Human review required">The configured local OCR engine reads uploaded originals. Field mapping uses explicit labels, so a document may contain recognized text without mapped candidates. OCR can misread values; inspect the exact original and explicitly review every candidate. Dates, monetary values and ownership remain typed candidates; unsupported layouts require manual clarification. No extracted value is automatically approved.</Alert>
      <Alert type="info" title="Separate client verification">Approving evidence does not verify or activate the client. Complete Manual Verification separately in Overview.</Alert>

      {/* Contract Policy Callout */}

      <div className="p-3.5 bg-neutral-100/60 border border-neutral-200 rounded-lg text-sm text-neutral-600 flex items-start gap-2.5">

        <Info className="w-4 h-4 text-neutral-500 shrink-0 mt-0.5" />

        <div className="space-y-1">

          <p className="font-semibold text-neutral-800">Review before accepting</p>

          <p>

            AI/OCR extracted candidates DO NOT silently overwrite approved profile fields. Relationship Managers must

            inspect exact original previews beside declarations, verify confidence scores and mismatches, and explicitly approve dispositions.

          </p>

        </div>

      </div>



      {/* Section 1: Checklist & Declarations Header */}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">

        {/* Declarations & Review Version */}

        <div className="lg:col-span-1 bg-white border border-neutral-200 rounded-lg p-5 shadow-2xs space-y-4">

          <div className="flex items-center justify-between">

            <h3 className="text-sm font-semibold text-neutral-900">Client Declarations</h3>

            <span className="font-sans text-sm font-semibold text-neutral-500">

              Review v{review?.reviewVersion}

            </span>

          </div>



          <div>

            <span className="text-sm text-neutral-500 font-semibold block mb-1">Declaration State</span>

            <StatusBadge

              status={review?.declarationStatus || 'MISSING'}

              variant={

                review?.declarationStatus === 'VERIFIED'

                  ? 'success'

                  : review?.declarationStatus === 'SUBMITTED'

                  ? 'warning'

                  : 'danger'

              }

            />

          </div>



          <div>

            <span className="text-sm text-neutral-500 font-semibold block mb-1">Declaration Notes</span>

            <p className="text-sm text-neutral-700 bg-neutral-50 p-2.5 rounded border border-neutral-200 leading-relaxed">

              {review?.declarationNotes || 'No notes on file.'}

            </p>

          </div>



          <div>

            <span className="text-sm text-neutral-500 font-semibold block mb-1">Review Disposition</span>

            <StatusBadge

              status={review?.status || 'IN_PROGRESS'}

              variant={

                review?.status === 'APPROVED'

                  ? 'success'

                  : review?.status === 'PENDING_AGENT_DECISION'

                  ? 'warning'

                  : 'neutral'

              }

            />

          </div>

        </div>



        {/* Mandatory Evidence Checklist */}

        <div className="lg:col-span-2 bg-white border border-neutral-200 rounded-lg p-5 shadow-2xs space-y-4">

          <div className="flex items-center justify-between border-b border-neutral-100 pb-3">

            <div>

              <h3 className="text-sm font-semibold text-neutral-900">Versioned Evidence Checklist</h3>

              <p className="text-sm text-neutral-500">

                Project identity and address evidence checklist

              </p>

            </div>



            <button

              onClick={() => setIsUploadModalOpen(true)}

              disabled={isUploading || ['APPROVED', 'REJECTED'].includes(review?.status || '')}
              title={['APPROVED', 'REJECTED'].includes(review?.status || '') ? 'Open a new review cycle to register more evidence.' : undefined}

              className="px-3 py-1.5 bg-blue-600 text-white rounded-lg text-sm font-semibold hover:bg-blue-700 flex items-center gap-1.5 transition-colors shadow-xs disabled:opacity-50 disabled:cursor-not-allowed"

            >

              <Upload className="w-3.5 h-3.5" />

              <span>Register Document</span>

            </button>

          </div>



          <div className="divide-y divide-neutral-100">

            {review?.evidenceChecklist.map((item, idx) => (

              <div key={idx} className="py-3 flex items-center justify-between gap-4">

                <div className="flex items-center gap-2.5">

                  {item.isSatisfied ? (

                    <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />

                  ) : (

                    <XCircle className="w-4 h-4 text-neutral-300 shrink-0" />

                  )}

                  <div>

                    <span className="text-sm font-semibold text-neutral-800">{item.label}</span>

                    <div className="flex items-center gap-2 text-sm text-neutral-400 font-sans">

                      <span>{item.type}</span>

                      {item.isMandatory && <span className="text-rose-600">· Mandatory</span>}

                    </div>

                  </div>

                </div>



                <div className="flex items-center gap-2">

                  {item.evidenceId ? (

                    <button

                      onClick={() => handleInspectOriginal(item.evidenceId)}

                      className="px-2.5 py-1 text-sm text-neutral-700 hover:text-neutral-900 border border-neutral-200 rounded hover:bg-neutral-50 flex items-center gap-1 transition-colors"

                    >

                      <Eye className="w-3.5 h-3.5" />

                      <span>Inspect Scan</span>

                    </button>

                  ) : (

                    <span className="text-sm font-sans text-neutral-400">Awaiting Upload</span>

                  )}

                </div>

              </div>

            ))}

          </div>

        </div>

      </div>



      {review.activeOcrJobs.some(job => job.rawText || job.status === 'FAILED') && <section className="bg-white border border-neutral-200 rounded-xl p-5 space-y-4"><h3 className="text-sm font-semibold">Recognized document text</h3>{review.activeOcrJobs.filter(job => job.rawText || job.status === 'FAILED').map(job => <details key={job.jobId} className="border border-neutral-200 rounded-lg p-3"><summary className="text-sm font-medium cursor-pointer">{job.provider || 'Local document processing'} · {job.status} · {job.evidenceId.slice(0, 12)}</summary>{job.errorMessage && <p className="text-sm text-rose-700 mt-3">{job.errorMessage}</p>}{job.notice && <p className="text-xs text-neutral-500 mt-3">{job.notice}</p>}{job.rawText && <pre className="mt-3 text-sm font-sans whitespace-pre-wrap break-words max-h-96 overflow-auto bg-neutral-50 rounded-lg p-3">{job.rawText}</pre>}<p className="text-xs text-neutral-500 mt-3">Recognized text is evidence for review, not an approved client profile.</p></details>)}</section>}

      {/* Section 2: Side-by-Side OCR Extraction Candidates Review */}

      <div className="bg-white border border-neutral-200 rounded-lg p-5 shadow-2xs space-y-4">

        <div>

          <h3 className="text-sm font-semibold text-neutral-900 tracking-tight">

            Extracted Field Candidates &amp; Human Approval Disposition

          </h3>

          <p className="text-sm text-neutral-500 mt-0.5">

            Saved extraction candidates. Compare each value against the uploaded original and approved profile.

          </p>

        </div>



        <DataTable

          columns={[

            { key: 'field', label: 'Field Name & Document Region' },

            { key: 'extracted', label: 'Extracted Candidate Value' },

            { key: 'current', label: 'Current Approved Profile Value' },

            { key: 'confidence', label: 'Confidence Score' },

            { key: 'finding', label: 'Findings' },

            { key: 'disposition', label: 'Agent Disposition', align: 'right' }

          ]}

          isLoading={false}

          isEmpty={allExtractions.length === 0}

          emptyMessage="No OCR candidates extracted yet. Register and upload proof documents above."

        >

          {allExtractions.map((ext, idx) => {

            const candidateId = ext.candidateId;

            const draft = candidateId ? candidateDecisions[candidateId] : undefined;

            const updateDraft = (patch: Partial<NonNullable<typeof draft>>) => { if (!candidateId) return; setCandidateDecisions(previous => ({ ...previous, [candidateId]: { candidateId, disposition: 'APPROVED', reason: '', ...previous[candidateId], ...patch } })); };



            return (

              <tr key={candidateId || idx} className="hover:bg-neutral-50/70 transition-colors">

                <td className="py-3 px-4 text-sm">

                  <div className="font-semibold text-neutral-900">{ext.fieldLabel}</div>

                  <div className="text-sm text-neutral-400 font-sans mt-0.5">

                    p.{ext.pageNumber} · {ext.boundingBoxLabel}

                  </div>

                </td>

                <td className="py-3 px-4 text-sm font-sans font-medium text-neutral-900">

                  {ext.extractedValue}
                  {ext.valueType && <p className="text-xs text-neutral-600 mt-1">{ext.valueType} · {ext.normalizedValue || 'Needs correction'} {ext.currency || ''} {ext.incomePeriod || ''}</p>}
                  {ext.parseIssue && <p className="text-xs text-amber-800 mt-1">{ext.parseIssue}</p>}

                  {ext.sourceQuote && <p className="text-xs text-neutral-500 mt-2 font-normal">Source: “{ext.sourceQuote}”</p>}

                </td>

                <td className="py-3 px-4 text-sm font-sans text-neutral-600">

                  {ext.currentApprovedValue || 'None'}

                </td>

                <td className="py-3 px-4 text-sm font-sans">

                  <span

                    className={`font-semibold tabular-nums ${

                      ext.confidencePercent >= 95

                        ? 'text-emerald-700'

                        : ext.confidencePercent >= 80

                        ? 'text-amber-700'

                        : 'text-rose-700'

                    }`}

                  >

                    {Math.round(ext.confidencePercent)}%

                  </span>

                </td>

                <td className="py-3 px-4 text-sm">

                  {ext.isLowConfidence && (

                    <span className="inline-flex items-center gap-1 text-sm font-sans text-amber-800 bg-amber-50 border border-amber-200 px-1.5 py-0.2 rounded">

                      Low Confidence

                    </span>

                  )}

                  {ext.isMismatch && (

                    <span className="inline-flex items-center gap-1 text-sm font-sans text-rose-800 bg-rose-50 border border-rose-200 px-1.5 py-0.2 rounded ml-1">

                      Mismatch

                    </span>

                  )}

                  {!ext.isLowConfidence && !ext.isMismatch && (

                    <span className="text-sm font-sans text-emerald-700">Concordant</span>

                  )}

                </td>

                <td className="py-3 px-4 text-right">

                  <div className="space-y-2 text-left min-w-60">

                    <select aria-label={`Disposition for ${ext.fieldLabel} ${candidateId || idx}`} disabled={!candidateId || ['APPROVED','REJECTED'].includes(review?.status || '')} value={draft?.disposition || ''} onChange={event => { if (event.target.value) updateDraft({ disposition: event.target.value as 'APPROVED' | 'REJECTED' | 'OVERRIDDEN' }); else if (candidateId) setCandidateDecisions(previous => { const next = { ...previous }; delete next[candidateId]; return next; }); }} className="border border-neutral-300 rounded-lg w-full p-2 text-sm"><option value="">{ext.disposition === 'PENDING_REVIEW' ? 'Choose a decision' : ext.disposition}</option><option value="APPROVED">Approve extracted value</option><option value="REJECTED">Reject candidate</option><option value="OVERRIDDEN">Use a corrected value</option></select>

                    {draft?.disposition === 'OVERRIDDEN' && <input aria-label={`Corrected value for ${ext.fieldLabel} ${candidateId}`} value={draft.value || ''} onChange={event => updateDraft({ value: event.target.value })} className="border border-neutral-300 rounded-lg p-2 w-full text-sm" placeholder="Corrected value" maxLength={400} />}

                    {draft && <input aria-label={`Decision reason for ${ext.fieldLabel} ${candidateId}`} value={draft.reason} onChange={event => updateDraft({ reason: event.target.value })} className="border border-neutral-300 rounded-lg p-2 w-full text-sm" placeholder="Reason for this decision (min. 5 characters)" minLength={5} maxLength={1000} />}

                    {!candidateId && <p className="text-xs text-rose-700">No bound candidate identity. Upload and process the original again.</p>}

                    {draft && <p className="text-xs text-neutral-500">Draft choice; saved with your final review decision.</p>}

                  </div>

                </td>

              </tr>

            );

          })}

        </DataTable>

      </div>



      {review?.reconciliation?.flags.length ? <Alert type="warning" title="Reconciliation findings"><ul className="list-disc pl-4 space-y-1">{review.reconciliation.flags.map((flag, index) => <li key={`${flag.code}-${index}`}>{flag.message}{flag.fieldKey ? ` (${flag.fieldKey})` : ''}</li>)}</ul></Alert> : null}

      {['APPROVED','REJECTED'].includes(review?.status || '') ? <form onSubmit={reopenReview} className="bg-white border border-neutral-200 rounded-xl p-5 space-y-3"><h3 className="font-semibold">Review cycle {review?.reviewCycle || 1} is closed</h3><p className="text-sm text-neutral-500">Reopen explicitly to collect new declarations and evidence. Earlier originals and decisions remain historical.</p><label className="block text-sm font-medium">Reason for reopening<input required minLength={5} maxLength={1000} value={reopenReason} onChange={event => setReopenReason(event.target.value)} className="w-full border border-neutral-300 rounded-lg p-3 mt-2" /></label><button disabled={reopening} className="bg-blue-600 rounded-lg text-white px-4 py-2 text-sm disabled:opacity-50">{reopening ? 'Opening…' : 'Open a new review cycle'}</button></form> : <form onSubmit={saveDeclarations} className="bg-white border border-neutral-200 rounded-xl p-5 space-y-3"><h3 className="font-semibold">Record client declarations</h3><p className="text-sm text-neutral-500">Record what the client declared and compare it with the original evidence. Source of funds and source of wealth are both required before approval.</p><div className="grid sm:grid-cols-2 gap-4"><label className="block text-sm font-medium">Source of funds<textarea required minLength={5} maxLength={1000} rows={3} value={sourceOfFunds} onChange={event => setSourceOfFunds(event.target.value)} className="w-full rounded-lg border border-neutral-300 p-3 mt-2" placeholder="e.g. Synthetic salary savings" /></label><label className="block text-sm font-medium">Source of wealth<textarea required minLength={5} maxLength={1000} rows={3} value={sourceOfWealth} onChange={event => setSourceOfWealth(event.target.value)} className="w-full rounded-lg border border-neutral-300 p-3 mt-2" placeholder="e.g. Synthetic employment income" /></label></div><label className="block text-sm font-medium">Declared residential address (optional)<input maxLength={400} value={declaredAddress} onChange={event => setDeclaredAddress(event.target.value)} className="w-full rounded-lg border border-neutral-300 p-3 mt-2" /></label><WealthSourceEditor value={wealthSources} onChange={setWealthSources} /><label htmlFor="declaration-notes" className="block text-sm font-medium">Review notes</label><textarea id="declaration-notes" className="w-full rounded-lg border border-neutral-300 p-3 text-sm" required minLength={5} rows={3} value={declarationNotes} onChange={event => setDeclarationNotes(event.target.value)} placeholder="Describe the synthetic declarations you have reviewed." /><button type="submit" disabled={savingDeclarations} className="bg-blue-600 rounded-lg text-white px-4 py-2 text-sm disabled:opacity-50">{savingDeclarations ? 'Saving…' : 'Save declarations'}</button></form>}



      {/* Section 3: Final Onboarding Disposition Decision */}

      <div className="bg-white border border-neutral-200 rounded-lg p-5 shadow-2xs space-y-4">

        <div>

          <h3 className="text-sm font-semibold text-neutral-900">

            Complete your onboarding review

          </h3>

          <p className="text-sm text-neutral-500 mt-0.5">

            Your decision uses review version {review?.reviewVersion}. Refresh if another staff member changes the record.

          </p>

        </div>



        <div>

          <label className="block text-sm font-semibold text-neutral-700 mb-1">

            Decision notes

          </label>

          <textarea aria-label="Decision notes"

            rows={2}

            value={decisionNotes}

            onChange={(e) => setDecisionNotes(e.target.value)}

            placeholder="e.g. Sighted high-confidence passport and SP utility bill. Extracted values concordant with declared profile."

            className="w-full text-sm border border-neutral-300 rounded p-2.5 focus:outline-hidden focus:ring-1 focus:ring-neutral-900"

          />

        </div>



        <div className="evidence-decision-actions flex flex-wrap items-center justify-end gap-2 pt-4 border-t border-neutral-100">

          <button

            disabled={isSubmittingDecision || ['APPROVED','REJECTED'].includes(review?.status || '')}

            onClick={() => handleRecordFinalDecision('ADDITIONAL_EVIDENCE_REQUESTED')}

            className="px-3 py-1.5 text-sm font-medium text-amber-800 hover:bg-amber-50 border border-amber-300 rounded-lg transition-colors"

          >

            Request Additional Evidence

          </button>

          <button

            disabled={isSubmittingDecision || ['APPROVED','REJECTED'].includes(review?.status || '')}

            onClick={() => handleRecordFinalDecision('REJECTED')}

            className="px-3 py-1.5 text-sm font-medium text-rose-700 hover:bg-rose-50 border border-rose-200 rounded-lg transition-colors"

          >

            Reject Onboarding

          </button>

          <button

            disabled={isSubmittingDecision || ['APPROVED','REJECTED'].includes(review?.status || '')}

            onClick={() => handleRecordFinalDecision('APPROVED')}

            className="px-4 py-1.5 text-sm font-semibold text-white bg-blue-600 hover:bg-blue-700 rounded-lg transition-colors flex items-center gap-1.5 shadow-xs"

          >

            {isSubmittingDecision && <Loader2 className="w-3.5 h-3.5 animate-spin" />}

            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />

            <span>Approve evidence review</span>

          </button>

        </div>

      </div>



      {/* Register Upload Modal */}

      <Modal

        isOpen={isUploadModalOpen}

        onClose={() => setIsUploadModalOpen(false)}

        title="Register &amp; Upload Proof Document"

        description="Upload a synthetic document. Extracted information remains a candidate until you review it."

      >

        <form onSubmit={handleRegisterAndUpload} className="space-y-4">

          <Alert type="info">

            Permitted formats: PDF, TIFF, JPEG, PNG. Word documents (.doc, .docx) are strictly rejected by security policy.

          </Alert>



          <div>

            <label className="block text-sm font-semibold text-neutral-700 mb-1">Document Category</label>

            <select aria-label="Document Category"

              value={uploadDocType}

              onChange={(e) => setUploadDocType(e.target.value as EvidenceDocumentType)}

              className="w-full text-sm border border-neutral-300 rounded-lg px-3 py-2 bg-white focus:outline-hidden focus:ring-1 focus:ring-neutral-900"

            >

              <option value="PASSPORT">Government Photo ID (Passport)</option>

              <option value="IDENTITY_CARD">National Identity Card</option>

              <option value="PROOF_OF_ADDRESS">Proof of Residential Address (Utility/Bank)</option>

              <option value="INCORPORATION_DOC">ACRA Incorporation / Registry Certificate</option>

              <option value="BANK_STATEMENT">External Bank Statement</option>

              <option value="PAYSLIP">Payslip</option>

              <option value="SOURCE_OF_WEALTH_DECLARATION">Source of Wealth Declaration</option>
              <option value="BROKERAGE_STATEMENT">Brokerage Statement</option>
              <option value="PROPERTY_SALE_DOC">Property Sale Document</option>
              <option value="BUSINESS_OWNERSHIP_DOC">Business Ownership Document</option>
              <option value="COMPANY_FINANCIAL_STATEMENT">Company Financial Statement</option>
              <option value="INHERITANCE_GIFT_DOC">Inheritance Gift Document</option>
              <option value="EMPLOYER_LETTER">Employer Letter</option>







            </select>

          </div>



          <div>

            <label className="block text-sm font-semibold text-neutral-700 mb-1">Select document</label>

            <input aria-label="Select document"

              type="file"

              required

              accept="application/pdf,image/tiff,image/jpeg,image/png"

              onChange={(e) => setUploadFile(e.target.files?.[0] || null)}

              placeholder="e.g. singapore_passport_scan.pdf"

              className="w-full text-sm border border-neutral-300 rounded-lg px-3 py-2 font-sans focus:outline-hidden focus:ring-1 focus:ring-neutral-900"

            />

          </div>



          {isUploading && (

            <div className="space-y-1.5 pt-2">

              <div className="flex justify-between text-sm text-neutral-600 font-sans">

                <span>Uploading document…</span>

                <span>{uploadProgress}%</span>

              </div>

              <div className="w-full bg-neutral-200 h-2 rounded-full overflow-hidden">

                <div className="bg-neutral-900 h-full transition-all duration-200" style={{ width: `${uploadProgress}%` }} />

              </div>

            </div>

          )}



          <div className="flex justify-end gap-2 pt-2 border-t border-neutral-100">

            <button

              type="button"

              onClick={() => setIsUploadModalOpen(false)}

              className="px-4 py-2 text-sm font-medium text-neutral-600 hover:bg-neutral-100 rounded-lg transition-colors"

            >

              Cancel

            </button>

            <button

              type="submit"

              disabled={isUploading || ['APPROVED', 'REJECTED'].includes(review?.status || '')}

              className="px-4 py-2 text-sm font-semibold text-white bg-blue-600 hover:bg-blue-700 rounded-lg transition-colors flex items-center gap-1.5 shadow-xs disabled:opacity-50"

            >

              {isUploading && <Loader2 className="w-3.5 h-3.5 animate-spin" />}

              Upload document

            </button>

          </div>

        </form>

      </Modal>



      {/* Original Document Preview Modal */}

      <Modal

        isOpen={!!selectedPreviewUrl}

        onClose={() => setSelectedPreviewUrl(null)}

        title="View the original document"

        description="Short-lived scoped GET capability issued by Core API."

        maxWidth="max-w-2xl"

      >

        <div className="space-y-4">

          <Alert type="info">

            Issued short-lived read URL has an expiry of 900 seconds. For data privacy, the signed URL itself is never recorded in audit payloads.

          </Alert>



          <div className="p-4 bg-neutral-900 text-neutral-100 rounded-lg font-mono text-sm break-all leading-relaxed">

            <a href={selectedPreviewUrl || undefined} target="_blank" rel="noopener noreferrer" className="underline">Open original document in a new tab</a>

          </div>



          <div className="flex items-center justify-between text-sm text-neutral-500 font-sans">

            <span>Protected original · access expires automatically</span>

            <span>Expires in: 15 min</span>

          </div>



          <div className="flex justify-end pt-2 border-t border-neutral-100">

            <button

              onClick={() => setSelectedPreviewUrl(null)}

              className="px-4 py-2 text-sm font-medium text-neutral-700 hover:bg-neutral-100 rounded-lg transition-colors"

            >

              Close

            </button>

          </div>

        </div>

      </Modal>

    </div>

  );

};
