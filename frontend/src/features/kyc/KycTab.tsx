import React, { useState, useEffect } from 'react';
import { useApi } from '../../api';
import { singaporeDay } from '../../components/singaporeDate';
import '../onboarding/review-workspace.css';
import {
  KycReviewWorkspace,
  RiskBand,
  RiskInputKey,
  RiskInputValues,
  ContactChannel
} from '../../types';
import { DataTable, StatusBadge, Modal, Alert, PageHeader, SectionHeader, EmptyState, Skeleton } from '../../components/UI';
import {
  ShieldAlert,
  CheckCircle2,
  AlertTriangle,
  Mail,
  Phone,
  Send,
  Calendar,
  Clock,
  PauseCircle,
  PlayCircle,
  FileCheck,
  Loader2,
  RefreshCw,
  Info
} from 'lucide-react';

const riskFields: Array<[RiskInputKey, string]> = [
  ['pepIndicator', 'PEP indicator'], ['highRiskGeography', 'High-risk geography'],
  ['complexOwnership', 'Complex ownership structure'], ['multipleWealthSources', 'Multiple / complex wealth sources'],
  ['materialUnresolvedDiscrepancy', 'Material unresolved wealth discrepancy'], ['missingImportantEvidence', 'Missing important evidence']
];
function policyDate(band: RiskBand, intervals?: Record<RiskBand, number>) {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Singapore', year: 'numeric', month: '2-digit', day: '2-digit'
  }).formatToParts(new Date());
  const part = (name: string) => Number(parts.find(item => item.type === name)?.value);
  const days = intervals?.[band] ?? { LOW: 180, MEDIUM: 90, HIGH: 30 }[band];
  return new Date(Date.UTC(part('year'), part('month') - 1, part('day') + days)).toISOString().slice(0, 10);
}
interface KycTabProps {
  clientId: string;
  /** Approved email already loaded by the Client 360 shell; avoids a second client read. */
  clientEmail?: string;
  onClientChanged?: () => void;
}

export const KycTab: React.FC<KycTabProps> = ({ clientId, clientEmail, onClientChanged }) => {
  const api = useApi();


  const [workspace, setWorkspace] = useState<KycReviewWorkspace | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [factorValues, setFactorValues] = useState<Partial<Record<RiskInputKey, boolean>>>({});
  const [factorNotes, setFactorNotes] = useState('');
  const [savingFactors, setSavingFactors] = useState(false);
  const [successNotice, setSuccessNotice] = useState<string | null>(null);

  // Risk Confirmation / Override Modal
  const [isConfirmRiskOpen, setIsConfirmRiskOpen] = useState<boolean>(false);
  const [targetRiskBand, setTargetRiskBand] = useState<RiskBand>('MEDIUM');
  const [riskReason, setRiskReason] = useState<string>('');
  const [nextReviewDate, setNextReviewDate] = useState<string>('');
  const [isSubmittingRisk, setIsSubmittingRisk] = useState<boolean>(false);

  // Contact Attempt Modal
  const [isContactOpen, setIsContactOpen] = useState<boolean>(false);
  const [contactChannel, setContactChannel] = useState<ContactChannel>('EMAIL');
  const [contactTarget, setContactTarget] = useState<string>('');
  const [approvedEmail, setApprovedEmail] = useState('');
  const [contactEvidence, setContactEvidence] = useState('');
  const [isSubmittingContact, setIsSubmittingContact] = useState<boolean>(false);

  // Record Client Response Modal
  const [isResponseOpen, setIsResponseOpen] = useState<boolean>(false);
  const [responseAttemptId, setResponseAttemptId] = useState('');
  const [responseNotes, setResponseNotes] = useState<string>('');
  const [isSubmittingResponse, setIsSubmittingResponse] = useState<boolean>(false);

  // Hold / Resolve Hold Modals
  const [isHoldOpen, setIsHoldOpen] = useState<boolean>(false);
  const [holdReason, setHoldReason] = useState<string>('');
  const [isSubmittingHold, setIsSubmittingHold] = useState<boolean>(false);

  const [isResolveHoldOpen, setIsResolveHoldOpen] = useState<boolean>(false);
  const [resolveHoldReason, setResolveHoldReason] = useState<string>('');
  const [isSubmittingResolveHold, setIsSubmittingResolveHold] = useState<boolean>(false);

  // Completion Modal
  const [isCompleteOpen, setIsCompleteOpen] = useState<boolean>(false);
  const [completionNotes, setCompletionNotes] = useState<string>('');
  const [isSubmittingCompletion, setIsSubmittingCompletion] = useState<boolean>(false);

  const fetchWorkspace = async () => {
    setIsLoading(true);
    setErrorMessage(null);
    try {
      const [data, email] = await Promise.all([
        api.getKycReview(clientId),
        clientEmail !== undefined ? Promise.resolve(clientEmail) : api.getClient(clientId).then(client => client.email)
      ]);
      setApprovedEmail(email); setContactTarget(email);
      setWorkspace(data);
      const initialFactors: Partial<Record<RiskInputKey, boolean>> = {};
      if (data.riskInputs) {
        for (const [key] of riskFields) {
          if (typeof data.riskInputs[key] === 'boolean') {
            initialFactors[key] = data.riskInputs[key];
          }
        }
      }
      setFactorValues(initialFactors);
      setFactorNotes(data.riskInputs?.notes || "");
      setTargetRiskBand(data.riskAssessment.suggestedBand);
      setNextReviewDate(data.riskAssessment.nextReviewDate);
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to load KYC workspace.');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchWorkspace();
  }, [clientId]);

  const handleSaveFactors = async () => {
    if (!workspace || riskFields.some(([key]) => typeof factorValues[key] !== 'boolean')) return;
    setSavingFactors(true); setErrorMessage(null);
    try {
      const cleanInputs = Object.fromEntries(
        riskFields.map(([key]) => [key, Boolean(factorValues[key])])
      ) as unknown as RiskInputValues;
      const updated = await api.saveRiskInputs(clientId, cleanInputs, factorNotes, workspace.reviewVersion);
      setWorkspace(updated); setTargetRiskBand(updated.riskAssessment.suggestedBand);
      setNextReviewDate(policyDate(updated.riskAssessment.suggestedBand, updated.riskAssessment.intervalDays));
      setSuccessNotice('Agent factor determinations saved; risk remains a proposal until confirmed.');
    } catch (err: any) { setErrorMessage(err.message || 'Could not save factor determinations.'); }
    finally { setSavingFactors(false); }
  };

  const handleProposeRisk = async () => {
    try {
      const updated = await api.proposeRiskAssessment(clientId, workspace?.reviewVersion || 1);
      setWorkspace(updated);
      setSuccessNotice('Recalculated deterministic risk score based on latest profile factors.');
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to calculate risk suggestion.');
    }
  };

  const handleConfirmRisk = async () => {
    if (!workspace) return;
    setIsSubmittingRisk(true);
    setErrorMessage(null);
    try {
      const updated = await api.confirmRiskAssessment(
        clientId,
        targetRiskBand,
        riskReason,
        nextReviewDate,
        workspace.reviewVersion
      );
      setWorkspace(updated);
      setIsConfirmRiskOpen(false);
      setRiskReason('');
      setSuccessNotice(`Risk classification confirmed as ${targetRiskBand}.`);
      onClientChanged?.();
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to confirm risk assessment.');
    } finally {
      setIsSubmittingRisk(false);
    }
  };

  const closeContact = () => {
    setIsContactOpen(false);
    setContactChannel('EMAIL');
    setContactTarget(approvedEmail);
    setContactEvidence('');
    setErrorMessage(null);
  };

  const closeResponse = () => {
    setIsResponseOpen(false);
    setResponseAttemptId('');
    setResponseNotes('');
    setErrorMessage(null);
  };

  const handleRecordContact = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!workspace || isSubmittingContact) return;
    setIsSubmittingContact(true);
    setErrorMessage(null);
    try {
      const updated = await api.recordContactAttempt(clientId, contactChannel, contactTarget, workspace.reviewVersion, contactEvidence);
      setWorkspace(updated);
      closeContact();
      setSuccessNotice('Contact attempt recorded. Delivery status is tracked separately.');
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to record contact attempt.');
    } finally {
      setIsSubmittingContact(false);
    }
  };

  const handleRecordResponse = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!workspace || isSubmittingResponse) return;
    if (!workspace.contactAttempts.some(attempt => attempt.id === responseAttemptId)) {
      setErrorMessage('Choose the recorded contact the client responded to. Record a contact attempt first if none exists.');
      return;
    }
    setIsSubmittingResponse(true);
    setErrorMessage(null);
    try {
      const updated = await api.recordClientResponse(clientId, responseNotes, workspace.reviewVersion, responseAttemptId);
      setWorkspace(updated);
      closeResponse();
      setSuccessNotice('Client response evidence recorded.');
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to record client response.');
    } finally {
      setIsSubmittingResponse(false);
    }
  };

  const handleSetHold = async () => {
    if (!workspace) return;
    setIsSubmittingHold(true);
    setErrorMessage(null);
    try {
      const updated = await api.setKycHold(clientId, holdReason, workspace.reviewVersion);
      setWorkspace(updated);
      setIsHoldOpen(false);
      setHoldReason('');
      setSuccessNotice('Review placed on HOLD status.');
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to place on hold.');
    } finally {
      setIsSubmittingHold(false);
    }
  };

  const handleResolveHold = async () => {
    if (!workspace) return;
    setIsSubmittingResolveHold(true);
    setErrorMessage(null);
    try {
      const updated = await api.resolveKycHold(clientId, resolveHoldReason, workspace.reviewVersion);
      setWorkspace(updated);
      setIsResolveHoldOpen(false);
      setResolveHoldReason('');
      setSuccessNotice('HOLD status resolved. Review returned to active workflow.');
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to resolve hold.');
    } finally {
      setIsSubmittingResolveHold(false);
    }
  };

  const handleCompleteReview = async () => {
    if (!workspace) return;
    setIsSubmittingCompletion(true);
    setErrorMessage(null);
    try {
      const updated = await api.completeKycReview(
        clientId,
        workspace.riskAssessment.confirmedBand || workspace.riskAssessment.suggestedBand,
        workspace.riskAssessment.nextReviewDate,
        completionNotes,
        workspace.reviewVersion
      );
      setWorkspace(updated);
      setIsCompleteOpen(false);
      setCompletionNotes('');
      setSuccessNotice('Periodic KYC Review cycle completed and archived to history.');
      onClientChanged?.();
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to complete KYC review.');
    } finally {
      setIsSubmittingCompletion(false);
    }
  };

  if (isLoading && !workspace) {
    return <div className="review-workspace" aria-busy="true" aria-label="Loading KYC review"><Skeleton className="h-24" /><div className="grid sm:grid-cols-4 gap-4">{[1,2,3,4].map(item => <Skeleton key={item} className="h-24" />)}</div><Skeleton className="h-96" /></div>;
  }
  if (!workspace) return <div className="review-workspace">
    {errorMessage && <Alert type="error" title="KYC review unavailable">{errorMessage}</Alert>}
    <EmptyState title="KYC workspace could not be loaded" description="Try again to retrieve current review, risk and contact records." action={<button className="review-button review-button-primary" onClick={fetchWorkspace}>Try again</button>} />
  </div>;

  const risk = workspace.riskAssessment;
  const isHold = workspace.isOnHold;
  const completed = workspace.reviewStatus === 'COMPLETED';
  const reviewedFactorCount = riskFields.filter(([key]) => typeof factorValues[key] === 'boolean').length;
  const responseRecorded = workspace.contactAttempts.some(attempt => attempt.clientResponded);
  const responseContactSelected = workspace.contactAttempts.some(attempt => attempt.id === responseAttemptId);
  const modalOpen = isConfirmRiskOpen || isContactOpen || isResponseOpen || isHoldOpen || isResolveHoldOpen || isCompleteOpen;
  const modalError = errorMessage ? <Alert type="error" title="KYC review needs attention" onDismiss={() => setErrorMessage(null)}>{errorMessage}</Alert> : null;
  const factorPoints: Record<RiskInputKey, number> = { pepIndicator: 3, highRiskGeography: 2, complexOwnership: 2, multipleWealthSources: 1, materialUnresolvedDiscrepancy: 2, missingImportantEvidence: 1 };
  const factorHints: Record<RiskInputKey, string> = {
    pepIndicator: 'Record your determination from reviewed information.',
    highRiskGeography: 'Do not infer risk merely from nationality or residence.',
    complexOwnership: 'Review the ownership structure and supporting evidence.',
    multipleWealthSources: 'Consider the reviewed source categories and complexity.',
    materialUnresolvedDiscrepancy: 'Judge materiality; an OCR mismatch alone is insufficient.',
    missingImportantEvidence: 'Missing mandatory checklist evidence remains a risk input.'
  };

  return (
    <div className="review-workspace">
      <PageHeader eyebrow="Ongoing client due diligence" title="Risk & KYC review" description="Review six explicit factors, confirm risk and document contact separately from a client response."
        actions={<button className="review-button" onClick={fetchWorkspace} disabled={isLoading}><RefreshCw className={isLoading ? 'w-4 h-4 animate-spin' : 'w-4 h-4'} />Refresh review</button>}>
        <div className="flex flex-wrap items-center gap-3 text-sm"><StatusBadge status={workspace.reviewStatus} variant={completed ? 'success' : isHold || workspace.reviewStatus === 'EXPIRED' ? 'danger' : 'warning'} /><span className="text-neutral-500">Version {workspace.reviewVersion} · current review</span></div>
      </PageHeader>
      {errorMessage && !modalOpen && <Alert type="error" title="KYC review needs attention" onDismiss={() => setErrorMessage(null)}>{errorMessage}</Alert>}
      {successNotice && <Alert type="success" title="Review updated" onDismiss={() => setSuccessNotice(null)}>{successNotice}</Alert>}

      <div className="review-milestones" aria-label="Saved review milestones">
        <div className={`review-milestone ${!risk.isProvisional ? 'is-complete' : ''}`}><ShieldAlert className="review-milestone-icon w-5 h-5" /><div><h3>Factor determinations</h3><p>{risk.isProvisional ? 'Current inputs need review' : 'Saved inputs assessed by policy'}</p></div></div>
        <div className={`review-milestone ${risk.isConfirmedByStaff ? 'is-complete' : ''}`}><CheckCircle2 className="review-milestone-icon w-5 h-5" /><div><h3>Risk confirmation</h3><p>{risk.isConfirmedByStaff ? `Confirmed: ${risk.confirmedBand || risk.suggestedBand}` : 'Awaiting explicit staff decision'}</p></div></div>
        <div className={`review-milestone ${responseRecorded ? 'is-complete' : ''}`}><Mail className="review-milestone-icon w-5 h-5" /><div><h3>Actual client response</h3><p>{responseRecorded ? 'Response evidence recorded' : 'A sent message is not a response'}</p></div></div>
        <div className={`review-milestone ${completed ? 'is-complete' : ''}`}><FileCheck className="review-milestone-icon w-5 h-5" /><div><h3>Formal completion</h3><p>{completed ? 'Saved completion in history' : isHold ? 'On HOLD · reasoned release required' : 'Explicit completion still required'}</p></div></div>
      </div>

      <section className="review-panel">
        <SectionHeader title="Current review" description="The first qualifying contact anchors the response deadline once. Retries and HOLD do not extend it."
          actions={<div className="flex flex-wrap gap-2">{!isHold ? <button onClick={() => { setErrorMessage(null); setIsHoldOpen(true); }} disabled={completed} className="review-button"><PauseCircle className="w-4 h-4" />Place on HOLD</button> : <button onClick={() => { setErrorMessage(null); setIsResolveHoldOpen(true); }} className="review-button"><PlayCircle className="w-4 h-4" />Resolve HOLD</button>}<button onClick={() => { setErrorMessage(null); setIsCompleteOpen(true); }} disabled={isHold || completed} className="review-button review-button-primary"><FileCheck className="w-4 h-4" />Complete review</button></div>} />
        <div className="grid sm:grid-cols-3 gap-5">
          <div className="review-definition"><span>Response deadline</span><p>{workspace.responseDeadlineDate || 'Awaiting qualifying contact'}</p><small className="review-help">{workspace.isDeadlineAnchored ? 'Anchored once · original deadline preserved' : 'No response deadline anchored yet'}</small></div>
          <div className="review-definition"><span>Next periodic review</span><p>{risk.isProvisional ? 'Pending current factor review' : risk.isConfirmedByStaff ? risk.nextReviewDate : 'Pending Agent confirmation'}</p><small className="review-help">Calculated from the confirmed band and policy interval</small></div>
          <div className="review-definition"><span>Review state</span><p>{isHold ? 'On HOLD' : workspace.reviewStatus.replaceAll('_', ' ')}</p><small className="review-help">{isHold ? workspace.holdReason : completed ? 'This review cycle has been completed' : 'Completion requires current evidence and risk checks'}</small></div>
        </div>
      </section>

      <section className="review-panel">
        <SectionHeader title="1. Review the six risk factors" description="Use current approved client information and evidence. Unknown is not No; these human determinations are not automated screening."
          actions={<span className="review-count">{reviewedFactorCount} of 6 selected · form values</span>} />
        {risk.missingOrStaleInputs.length > 0 && <Alert type="warning" title="Saved inputs need review"><ul className="list-disc pl-4 space-y-1">{risk.missingOrStaleInputs.map((text, index) => <li key={index}>{text}</li>)}</ul></Alert>}
        <div className="review-factor-grid mt-4">{riskFields.map(([key, label]) => <div key={key} className="review-factor">
          <div className="review-factor-head"><label htmlFor={`risk-factor-${key}`} className="review-label">{label}</label><span>+{factorPoints[key]} pts if Yes</span></div>
          <p className="review-help" id={`risk-factor-hint-${key}`}>{factorHints[key]}</p>
          <label className="review-label"><select id={`risk-factor-${key}`} aria-label={label} aria-describedby={`risk-factor-hint-${key}`} value={factorValues[key] === undefined ? '' : String(factorValues[key])} disabled={completed} onChange={event => setFactorValues(current => ({ ...current, [key]: event.target.value === '' ? undefined : event.target.value === 'true' }))}>
            <option value="">Unknown / not reviewed</option><option value="false">No — reviewed</option><option value="true">Yes — reviewed</option>
          </select></label>
        </div>)}</div>
        <div className="mt-4"><label className="review-label">Factor evidence notes<textarea aria-label="Factor evidence notes" disabled={completed} value={factorNotes} onChange={event => setFactorNotes(event.target.value)} rows={3} placeholder="Record the approved information and evidence used for these determinations." /></label></div>
        <div className="flex flex-wrap items-center gap-3 mt-4"><button onClick={handleSaveFactors} disabled={savingFactors || factorNotes.trim().length < 5 || riskFields.some(([key]) => typeof factorValues[key] !== 'boolean') || completed} className="review-button review-button-primary">{savingFactors && <Loader2 className="w-4 h-4 animate-spin" />}{savingFactors ? 'Saving factors…' : 'Save reviewed factors'}</button><p className="review-help">Choose all six values and add at least 5 characters of evidence notes. Saving does not confirm risk.</p></div>
      </section>

      <section className="review-panel">
        <SectionHeader title="2. Review the policy suggestion" description={`Review policy · ${risk.policyVersion}. The suggestion remains separate from your confirmed classification.`}
          actions={<div className="flex flex-wrap gap-2"><button onClick={handleProposeRisk} disabled={completed} className="review-button"><RefreshCw className="w-4 h-4" />Recalculate suggestion</button><button onClick={() => { setErrorMessage(null); setNextReviewDate(policyDate(targetRiskBand, risk.intervalDays)); setIsConfirmRiskOpen(true); }} disabled={risk.isProvisional || completed} className="review-button review-button-primary">{risk.isConfirmedByStaff ? 'Re-confirm / override' : 'Confirm risk classification'}</button></div>} />
        <div className="review-metrics">
          <div><span>Known factor score</span><strong>{risk.calculatedScore}<span className="text-sm font-normal text-neutral-500"> / {risk.scoreMaximum ?? 11}</span></strong><small>{risk.isProvisional ? 'Incomplete · unknown factors remain' : '0–1 Low · 2–4 Medium · 5+ High'}</small></div>
          <div><span>Policy suggestion</span><StatusBadge status={risk.isProvisional ? 'AWAITING FACTORS' : risk.suggestedBand} variant={risk.isProvisional ? 'neutral' : risk.suggestedBand === 'LOW' ? 'success' : risk.suggestedBand === 'MEDIUM' ? 'warning' : 'danger'} /><small>{risk.isProvisional ? 'Provisional · confirmation unavailable' : 'Requires an explicit staff decision'}</small></div>
          <div><span>Staff-confirmed band</span>{risk.isConfirmedByStaff ? <StatusBadge status={risk.confirmedBand || risk.suggestedBand} variant={(risk.confirmedBand || risk.suggestedBand) === 'LOW' ? 'success' : (risk.confirmedBand || risk.suggestedBand) === 'MEDIUM' ? 'warning' : 'danger'} /> : <p className="text-sm text-neutral-500">Awaiting confirmation</p>}<small>Human confirmation or reasoned override</small></div>
          <div><span>Next review date</span><p className="text-sm font-semibold">{risk.isProvisional ? 'Awaiting current factors' : risk.isConfirmedByStaff ? risk.nextReviewDate : 'Awaiting confirmation'}</p><small>Policy calendar: Singapore</small></div>
        </div>
        {risk.confirmationReason && <div className="review-history mt-4"><span className="text-xs font-semibold text-neutral-500">Saved staff confirmation / override</span><p className="text-sm leading-relaxed mt-2">{risk.confirmationReason}</p><p className="review-help mt-2">{risk.confirmedByStaffName} · {risk.confirmedAt && singaporeDay(risk.confirmedAt)}</p></div>}
        <details className="review-disclosure mt-5"><summary>Contributing factors ({risk.factors.length})</summary><div className="divide-y divide-neutral-200 mt-3">{risk.factors.map((factor, index) => <div key={index} className="py-3 flex items-start justify-between gap-4"><div><p className="text-sm font-medium">{factor.description}</p><p className="review-help">{factor.factorCode} · {factor.impact.toLowerCase()} impact</p></div><span className="text-sm font-semibold tabular-nums whitespace-nowrap">+{factor.scoreContribution} pts</span></div>)}</div></details>
      </section>

      <section className="review-panel">
        <SectionHeader title="3. Contact & response evidence" description="Contact attempts, message delivery and an actual client response are separate records. Local email acceptance is not evidence of reading or responding."
          actions={<div className="flex flex-wrap gap-2"><button onClick={() => { setErrorMessage(null); setIsResponseOpen(true); }} disabled={completed} className="review-button"><CheckCircle2 className="w-4 h-4" />Record client response</button><button onClick={() => { setErrorMessage(null); setIsContactOpen(true); }} disabled={completed} className="review-button review-button-primary"><Send className="w-4 h-4" />Record contact attempt</button></div>} />
        <DataTable columns={[{ key: 'date', label: 'Attempt & staff' }, { key: 'channel', label: 'Channel & target' }, { key: 'status', label: 'Contact / email outcome' }, { key: 'deadline', label: 'Deadline anchor' }, { key: 'response', label: 'Actual client response' }]} isLoading={false} isEmpty={workspace.contactAttempts.length === 0} emptyMessage="No contact attempts recorded. Record actual contact to begin the response workflow.">
          {workspace.contactAttempts.map(attempt => <tr key={attempt.id}>
            <td className="py-3 px-4 text-sm"><p className="font-medium">{singaporeDay(attempt.attemptedAt)}</p><p className="review-help">{attempt.initiatedByStaffName}</p></td>
            <td className="py-3 px-4 text-sm"><p className="font-medium">{attempt.channel.replaceAll('_', ' ')}</p><p className="review-help break-all">{attempt.targetAddressOrNumber}</p></td>
            <td className="py-3 px-4 text-sm"><StatusBadge status={attempt.deliveryStatus} variant={attempt.deliveryStatus === 'DELIVERED' ? 'success' : attempt.deliveryStatus === 'ACCEPTED' ? 'info' : ['FAILED', 'BOUNCED'].includes(attempt.deliveryStatus) ? 'danger' : 'neutral'} /><p className="review-help mt-1">{attempt.deliveryFeedbackNote}</p>{attempt.contactEvidence && attempt.contactEvidence !== attempt.deliveryFeedbackNote && <p className="review-help mt-2 whitespace-pre-wrap break-words"><strong>Staff contact notes: </strong>{attempt.contactEvidence}</p>}</td>
            <td className="py-3 px-4 text-sm">{attempt.qualifiesDeadlineAnchor ? <><p className="font-medium text-emerald-800">{attempt.deadlineAnchorDate}</p><p className="review-help">Qualifying contact</p></> : <p className="review-help">Did not anchor deadline</p>}</td>
            <td className="py-3 px-4 text-sm">{attempt.clientResponded ? <><span className="inline-flex items-center gap-1 text-emerald-700 font-medium"><CheckCircle2 className="w-4 h-4" />Response recorded</span><p className="review-help mt-1">{attempt.clientResponseEvidence}</p></> : <p className="review-help">Awaiting actual response</p>}</td>
          </tr>)}
        </DataTable>
      </section>

      <div className="review-policy-note"><Info className="w-5 h-5 shrink-0" /><p><strong>Evidence and completion stay explicit.</strong> Existing approved onboarding evidence can support periodic review. Completion checks current client verification, approved evidence, confirmed risk, an actual response and resolution of HOLD.</p></div>

      <section className="review-panel">
        <SectionHeader title="Completed review history" description="Saved staff decisions from earlier completed cycles." />
        {workspace.completionHistory.length === 0 ? <EmptyState title="No completed review cycles" description="Formal completion appears here after the current review passes its evidence and lifecycle checks." /> : <div className="space-y-3">{workspace.completionHistory.map((history, index) => <div key={index} className="review-history"><div className="flex flex-wrap items-center justify-between gap-2"><p className="text-sm font-semibold">{history.completedByStaffName} · {singaporeDay(history.completedAt)}</p><StatusBadge status={`Confirmed: ${history.confirmedRiskBand}`} variant="neutral" /></div><p className="text-sm leading-relaxed mt-2">{history.evidenceNotes}</p><p className="review-help mt-2">Next scheduled cycle · {history.nextReviewDate}</p></div>)}</div>}
      </section>
      {/* Risk Confirmation / Override Modal */}
      <Modal
        isOpen={isConfirmRiskOpen}
        onClose={() => setIsConfirmRiskOpen(false)}
        title="Confirm / Override Risk Classification"
        description="Review the risk band and explain any change."
      >
        <div className="space-y-4">
          {modalError}
          <div>
            <label className="block text-sm font-semibold text-neutral-700 mb-1">Confirmed Risk Band</label>
            <select aria-label="Confirmed Risk Band"
              value={targetRiskBand}
              onChange={(e) => { const band = e.target.value as RiskBand; setTargetRiskBand(band); setNextReviewDate(policyDate(band, risk?.intervalDays)); }}
              className="w-full text-sm border border-neutral-300 rounded-lg px-3 py-2 bg-white focus:outline-hidden focus:ring-1 focus:ring-neutral-900"
            >
              <option value="LOW">LOW Risk</option>
              <option value="MEDIUM">MEDIUM Risk</option>
              <option value="HIGH">HIGH Risk</option>
            </select>
          </div>

          <div>
            <label className="block text-sm font-semibold text-neutral-700 mb-1">
              Mandatory Confirmation / Override Justification
            </label>
            <textarea aria-label="Mandatory Confirmation / Override Justification"
              rows={3}
              required
              value={riskReason}
              onChange={(e) => setRiskReason(e.target.value)}
              placeholder="e.g. Sighted legitimate shipping business dividends; low money laundering exposure."
              className="w-full text-sm border border-neutral-300 rounded-lg p-3 focus:outline-hidden focus:ring-1 focus:ring-neutral-900"
            />
          </div>

          <div>
            <label className="block text-sm font-semibold text-neutral-700 mb-1">Next Review Date</label>
            <input aria-label="Next Review Date"
              type="date"
              required
              value={nextReviewDate}
              readOnly
              className="w-full text-sm border border-neutral-300 rounded-lg px-3 py-2 font-sans focus:outline-hidden focus:ring-1 focus:ring-neutral-900"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2 border-t border-neutral-100">
            <button data-dialog-cancel
              onClick={() => setIsConfirmRiskOpen(false)}
              className="px-4 py-2 text-sm font-medium text-neutral-600 hover:bg-neutral-100 rounded-lg transition-colors"
            >
              Cancel
            </button>
            <button
              disabled={isSubmittingRisk || riskReason.trim().length < 5}
              onClick={handleConfirmRisk}
              className="px-4 py-2 text-sm font-semibold text-white bg-blue-600 hover:bg-blue-700 rounded-lg transition-colors flex items-center gap-1.5 shadow-xs disabled:opacity-50"
            >
              {isSubmittingRisk && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              Confirm Risk Band
            </button>
          </div>
        </div>
      </Modal>

      {/* Record Contact Attempt Modal */}
      <Modal
        isOpen={isContactOpen}
        onClose={closeContact}
        busy={isSubmittingContact}
        title="Record Customer Contact Attempt"
        description="Record the contact method and evidence. A qualifying contact attempt starts the response deadline."
      >
        <form onSubmit={handleRecordContact} className="space-y-4">
          {modalError}
          <div>
            <label className="block text-sm font-semibold text-neutral-700 mb-1">Channel</label>
            <select aria-label="Channel"
              value={contactChannel}
              onChange={(e) => { const channel = e.target.value as ContactChannel; setContactChannel(channel); setContactTarget(channel === 'EMAIL' ? approvedEmail : ''); }}
              className="w-full text-sm border border-neutral-300 rounded-lg px-3 py-2 bg-white focus:outline-hidden focus:ring-1 focus:ring-neutral-900"
            >
              <option value="EMAIL">Email</option>
              <option value="PHONE">Phone Call</option>
              <option value="REGISTERED_MAIL">Registered Post</option>
              <option value="IN_PERSON">In-Person Branch Contact</option>
            </select>
          </div>

          <div>
            <label className="block text-sm font-semibold text-neutral-700 mb-1">
              Target Email / Phone / Address
            </label>
            <input aria-label="Target Email / Phone / Address"
              type="text"
              required
              value={contactTarget}
              readOnly={contactChannel === 'EMAIL'}
              onChange={(e) => setContactTarget(e.target.value)}
              className="w-full text-sm border border-neutral-300 rounded-lg px-3 py-2 font-sans focus:outline-hidden focus:ring-1 focus:ring-neutral-900"
            />
          </div>

          {contactChannel !== 'EMAIL' && <label className="block text-sm font-medium">Contact evidence<textarea required minLength={5} maxLength={4000} rows={3} value={contactEvidence} onChange={event => setContactEvidence(event.target.value)} className="w-full border border-neutral-300 rounded-lg p-3 mt-1" placeholder="Describe the actual call, visit or delivery evidence." /></label>}
          <p className="review-help">{contactChannel === 'EMAIL' ? 'Queues an email to the approved address. Delivery and a client response are tracked separately.' : 'Records staff activity only. This does not place a call or send a letter.'}</p>
          <div className="flex flex-col-reverse sm:flex-row sm:justify-end gap-2 pt-2 border-t border-neutral-100">
            <button data-dialog-cancel
              type="button"
              onClick={closeContact}
              disabled={isSubmittingContact}
              className="px-4 py-2 text-sm font-medium text-neutral-600 hover:bg-neutral-100 rounded-lg transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmittingContact}
              className="px-4 py-2 text-sm font-semibold text-white bg-blue-600 hover:bg-blue-700 rounded-lg transition-colors flex items-center gap-1.5 shadow-xs disabled:opacity-50"
            >
              {isSubmittingContact && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              {contactChannel === 'EMAIL' ? 'Send email request' : 'Record attempt'}
            </button>
          </div>
        </form>
      </Modal>

      {/* Record Client Response Modal */}
      <Modal
        isOpen={isResponseOpen}
        onClose={closeResponse}
        busy={isSubmittingResponse}
        title="Record Actual Client Response Evidence"
        description="Records evidence received from client. SES delivery alone does not qualify."
      >
        <form onSubmit={handleRecordResponse} className="space-y-4">
          {modalError}
          <label className="block text-sm font-medium">Related contact attempt (required)<select aria-label="Related contact attempt" aria-describedby="response-contact-help" required disabled={workspace.contactAttempts.length === 0 || isSubmittingResponse} value={responseAttemptId} onChange={event => setResponseAttemptId(event.target.value)} className="w-full border border-neutral-300 rounded-lg p-3 mt-1"><option value="">Choose the contact the client responded to</option>{workspace.contactAttempts.map(attempt => <option key={attempt.id} value={attempt.id}>{attempt.channel} · {attempt.attemptedAt.slice(0,16).replace('T',' ')} · {attempt.id}</option>)}</select></label>
          <p id="response-contact-help" className="review-help">{workspace.contactAttempts.length === 0 ? 'Record a contact attempt first, then link the client response here.' : 'Choose the specific contact this response relates to. Delivery alone is not a client response.'}</p>
          <div>
            <label className="block text-sm font-semibold text-neutral-700 mb-1">
              Response Evidence Notes (Mandatory)
            </label>
            <textarea aria-label="Response Evidence Notes (Mandatory)"
              rows={3}
              required
              minLength={5}
              maxLength={8000}
              value={responseNotes}
              onChange={(e) => setResponseNotes(e.target.value)}
              placeholder="e.g. Client confirmed receipt of KYC inquiry and submitted signed declaration via WhatsApp."
              className="w-full text-sm border border-neutral-300 rounded-lg p-3 focus:outline-hidden focus:ring-1 focus:ring-neutral-900"
            />
          </div>

          <div className="flex flex-col-reverse sm:flex-row sm:justify-end gap-2 pt-2 border-t border-neutral-100">
            <button data-dialog-cancel
              type="button"
              onClick={closeResponse}
              disabled={isSubmittingResponse}
              className="px-4 py-2 text-sm font-medium text-neutral-600 hover:bg-neutral-100 rounded-lg transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmittingResponse || responseNotes.trim().length < 5 || !responseContactSelected}
              className="px-4 py-2 text-sm font-semibold text-white bg-emerald-700 hover:bg-emerald-800 rounded-lg transition-colors flex items-center gap-1.5 shadow-xs disabled:opacity-50"
            >
              {isSubmittingResponse && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              Save Response Evidence
            </button>
          </div>
        </form>
      </Modal>

      {/* Set Hold Modal */}
      <Modal
        isOpen={isHoldOpen}
        onClose={() => setIsHoldOpen(false)}
        title="Place Review on HOLD"
        description="Sets HOLD state with mandatory audit reason. Expiry deadline is preserved."
      >
        <div className="space-y-4">
          {modalError}
          <div>
            <label className="block text-sm font-semibold text-neutral-700 mb-1">
              Hold Reason (Mandatory)
            </label>
            <textarea aria-label="Hold Reason (Mandatory)"
              rows={3}
              required
              value={holdReason}
              onChange={(e) => setHoldReason(e.target.value)}
              placeholder="e.g. Awaiting clarification from client regarding corporate beneficial ownership structure."
              className="w-full text-sm border border-neutral-300 rounded-lg p-3 focus:outline-hidden focus:ring-1 focus:ring-neutral-900"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2 border-t border-neutral-100">
            <button data-dialog-cancel
              onClick={() => setIsHoldOpen(false)}
              className="px-4 py-2 text-sm font-medium text-neutral-600 hover:bg-neutral-100 rounded-lg transition-colors"
            >
              Cancel
            </button>
            <button
              disabled={isSubmittingHold || holdReason.trim().length < 5}
              onClick={handleSetHold}
              className="px-4 py-2 text-sm font-semibold text-white bg-amber-600 hover:bg-amber-700 rounded-lg transition-colors flex items-center gap-1.5 shadow-xs disabled:opacity-50"
            >
              {isSubmittingHold && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              Confirm Hold
            </button>
          </div>
        </div>
      </Modal>

      {/* Resolve Hold Modal */}
      <Modal
        isOpen={isResolveHoldOpen}
        onClose={() => setIsResolveHoldOpen(false)}
        title="Resolve KYC HOLD Status"
        description="A reasoned determination is required to release the review from HOLD."
      >
        <div className="space-y-4">
          {modalError}
          <div>
            <label className="block text-sm font-semibold text-neutral-700 mb-1">
              Reasoned Determination for Clearing HOLD (Mandatory)
            </label>
            <textarea aria-label="Reasoned Determination for Clearing HOLD (Mandatory)"
              rows={3}
              required
              value={resolveHoldReason}
              onChange={(e) => setResolveHoldReason(e.target.value)}
              placeholder="e.g. Received updated ACRA extract clarifying overseas corporate shareholder."
              className="w-full text-sm border border-neutral-300 rounded-lg p-3 focus:outline-hidden focus:ring-1 focus:ring-neutral-900"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2 border-t border-neutral-100">
            <button data-dialog-cancel
              onClick={() => setIsResolveHoldOpen(false)}
              className="px-4 py-2 text-sm font-medium text-neutral-600 hover:bg-neutral-100 rounded-lg transition-colors"
            >
              Cancel
            </button>
            <button
              disabled={isSubmittingResolveHold || resolveHoldReason.trim().length < 5}
              onClick={handleResolveHold}
              className="px-4 py-2 text-sm font-semibold text-white bg-emerald-700 hover:bg-emerald-800 rounded-lg transition-colors flex items-center gap-1.5 shadow-xs disabled:opacity-50"
            >
              {isSubmittingResolveHold && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              Resolve &amp; Reopen Review
            </button>
          </div>
        </div>
      </Modal>

      {/* Complete Review Modal */}
      <Modal
        isOpen={isCompleteOpen}
        onClose={() => { setErrorMessage(null); setIsCompleteOpen(false); }}
        title="Complete Periodic KYC Review"
        description="Records formal completion and registers next scheduled cycle date."
        unsavedChanges={false}
      >
        <div className="space-y-4">
          {modalError}
          <Alert type="info">
            Completion records your review decision. It does not approve a bank account.
          </Alert>

          <div className="rounded-lg border border-neutral-200 bg-neutral-50 p-3 space-y-2 text-xs">
            <p className="font-semibold text-neutral-700">Pre-completion review status:</p>
            <div className="flex items-center gap-2">
              {!risk.isProvisional ? <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" /> : <AlertTriangle className="w-4 h-4 text-amber-500 shrink-0" />}
              <span className={!risk.isProvisional ? 'text-neutral-700' : 'text-amber-700 font-medium'}>
                {!risk.isProvisional ? 'Factor determinations saved and up to date' : 'Factor determinations pending review (Save Section 1)'}
              </span>
            </div>
            <div className="flex items-center gap-2">
              {risk.isConfirmedByStaff ? <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" /> : <AlertTriangle className="w-4 h-4 text-amber-500 shrink-0" />}
              <span className={risk.isConfirmedByStaff ? 'text-neutral-700' : 'text-amber-700 font-medium'}>
                {risk.isConfirmedByStaff ? `Risk classification confirmed (${risk.confirmedBand || risk.suggestedBand})` : 'Risk classification awaiting staff confirmation (Confirm Section 2)'}
              </span>
            </div>
            <div className="flex items-center gap-2">
              {responseRecorded ? <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" /> : <AlertTriangle className="w-4 h-4 text-amber-500 shrink-0" />}
              <span className={responseRecorded ? 'text-neutral-700' : 'text-amber-700 font-medium'}>
                {responseRecorded ? 'Actual client response recorded' : 'Actual client response required (A sent message is not a response)'}
              </span>
            </div>
          </div>

          <div>
            <label className="block text-sm font-semibold text-neutral-700 mb-1">
              Final Review &amp; Evidence Documentation Notes (Mandatory)
            </label>
            <textarea aria-label="Final Review &amp; Evidence Documentation Notes (Mandatory)"
              rows={3}
              required
              value={completionNotes}
              onChange={(e) => setCompletionNotes(e.target.value)}
              placeholder="e.g. All identity documents inspected and verified. Low risk classification reconfirmed."
              className="w-full text-sm border border-neutral-300 rounded-lg p-3 focus:outline-hidden focus:ring-1 focus:ring-neutral-900"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2 border-t border-neutral-100">
            <button
              type="button"
              onClick={() => { setErrorMessage(null); setIsCompleteOpen(false); }}
              className="px-4 py-2 text-sm font-medium text-neutral-600 hover:bg-neutral-100 rounded-lg transition-colors"
            >
              Cancel
            </button>
            <button
              disabled={isSubmittingCompletion || completionNotes.trim().length < 5}
              onClick={handleCompleteReview}
              className="px-4 py-2 text-sm font-semibold text-white bg-blue-600 hover:bg-blue-700 rounded-lg transition-colors flex items-center gap-1.5 shadow-xs disabled:opacity-50"
            >
              {isSubmittingCompletion && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              Formalize Completion
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
};
