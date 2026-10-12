import React, { useState, useEffect } from 'react';
import { useApi } from '../../api';
import { useAuth } from '../../auth/AuthContext';
import {
  KycReviewWorkspace,
  RiskBand,
  RiskInputKey,
  RiskInputValues,
  ContactChannel,
  KycContactAttempt
} from '../../types';
import { DataTable, StatusBadge, Modal, Alert } from '../../components/UI';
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
}

export const KycTab: React.FC<KycTabProps> = ({ clientId }) => {
  const api = useApi();
  const { role } = useAuth();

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
      const [data, client] = await Promise.all([api.getKycReview(clientId), api.getClient(clientId)]);
      setApprovedEmail(client.email); setContactTarget(client.email);
      setWorkspace(data);
      setFactorValues(data.riskInputs || {});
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
      const updated = await api.saveRiskInputs(clientId, factorValues as RiskInputValues, factorNotes, workspace.reviewVersion);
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
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to confirm risk assessment.');
    } finally {
      setIsSubmittingRisk(false);
    }
  };

  const handleRecordContact = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSubmittingContact(true);
    setErrorMessage(null);
    try {
      const updated = await api.recordContactAttempt(clientId, contactChannel, contactTarget, workspace?.reviewVersion || 1, contactEvidence);
      setWorkspace(updated);
      setIsContactOpen(false);
      setSuccessNotice('Contact attempt recorded. Delivery status is tracked separately.');
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to record contact attempt.');
    } finally {
      setIsSubmittingContact(false);
    }
  };

  const handleRecordResponse = async () => {
    if (!workspace) return;
    setIsSubmittingResponse(true);
    setErrorMessage(null);
    try {
      const updated = await api.recordClientResponse(clientId, responseNotes, workspace.reviewVersion, responseAttemptId);
      setWorkspace(updated);
      setIsResponseOpen(false);
      setResponseNotes('');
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
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to complete KYC review.');
    } finally {
      setIsSubmittingCompletion(false);
    }
  };

  if (isLoading && !workspace) {
    return (
      <div className="p-12 text-center text-neutral-500 flex flex-col items-center justify-center gap-2">
        <Loader2 className="w-6 h-6 animate-spin text-neutral-400" />
        <p className="text-sm">Loading KYC workspace...</p>
      </div>
    );
  }

  const risk = workspace?.riskAssessment;
  const isHold = workspace?.isOnHold;
  const modalOpen = isConfirmRiskOpen || isContactOpen || isResponseOpen || isHoldOpen || isResolveHoldOpen || isCompleteOpen;
  const modalError = errorMessage ? <Alert type="error" title="KYC Lifecycle Guard" onDismiss={() => setErrorMessage(null)}>{errorMessage}</Alert> : null;

  return (
    <div className="space-y-6">
      {/* Notifications */}
      {errorMessage && !modalOpen && (
        <Alert type="error" title="KYC Lifecycle Guard" onDismiss={() => setErrorMessage(null)}>
          {errorMessage}
        </Alert>
      )}
      {successNotice && (
        <Alert type="success" title="Success" onDismiss={() => setSuccessNotice(null)}>
          {successNotice}
        </Alert>
      )}

      {/* Contract Policy Callout */}
      <div className="p-3.5 bg-neutral-100/60 border border-neutral-200 rounded-lg text-sm text-neutral-600 flex items-start gap-2.5">
        <Info className="w-4 h-4 text-neutral-500 shrink-0 mt-0.5" />
        <div className="space-y-1">
          <p className="font-semibold text-neutral-800">How this review works</p>
          <p>
            Risk calculations are deterministic and explainable (no non-transparent fraud AI).
            Sending a notification is not a client response. The first qualifying contact anchors the response deadline once;
            retries do not extend it. Review completion requires documented evidence.
          </p>
        </div>
      </div>

      {/* Top Banner: Status, Deadline, Hold Controls */}
      <div className="bg-white border border-neutral-200 rounded-lg p-5 shadow-2xs space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-neutral-100 pb-3">
          <div className="flex items-center gap-3">
            <h2 className="text-base font-semibold text-neutral-900 tracking-tight">
              Periodic KYC Review Workspace
            </h2>
            <StatusBadge
              status={workspace?.reviewStatus || 'IN_REVIEW'}
              variant={
                workspace?.reviewStatus === 'COMPLETED'
                  ? 'success'
                  : workspace?.reviewStatus === 'ON_HOLD'
                  ? 'danger'
                  : 'warning'
              }
            />
          </div>

          <div className="flex items-center gap-2">
            {!isHold ? (
              <button
              onClick={() => { setErrorMessage(null); setIsHoldOpen(true); }}
              disabled={workspace?.reviewStatus === 'COMPLETED'}
                className="px-3 py-1.5 border border-amber-300 bg-amber-50 text-amber-900 rounded-lg text-sm font-medium hover:bg-amber-100 flex items-center gap-1.5 transition-colors"
              >
                <PauseCircle className="w-3.5 h-3.5" />
                <span>Place on HOLD</span>
              </button>
            ) : (
              <button
                onClick={() => { setErrorMessage(null); setIsResolveHoldOpen(true); }}
                className="px-3 py-1.5 border border-emerald-300 bg-emerald-50 text-emerald-900 rounded-lg text-sm font-semibold hover:bg-emerald-100 flex items-center gap-1.5 transition-colors"
              >
                <PlayCircle className="w-3.5 h-3.5" />
                <span>Resolve HOLD</span>
              </button>
            )}

            <button
              onClick={() => { setErrorMessage(null); setIsCompleteOpen(true); }}
              disabled={isHold || workspace?.reviewStatus === 'COMPLETED'}
              className="px-3.5 py-1.5 bg-blue-600 text-white rounded-lg text-sm font-semibold hover:bg-blue-700 disabled:opacity-40 disabled:cursor-not-allowed flex items-center gap-1.5 transition-colors shadow-xs"
            >
              <FileCheck className="w-3.5 h-3.5" />
              <span>Complete Review</span>
            </button>
          </div>
        </div>

        {/* Workspace Metadata Strip */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-sm font-sans">
          <div className="p-3 bg-neutral-50 rounded border border-neutral-200">
            <span className="text-neutral-500 block mb-1">Response Deadline:</span>
            <span className="font-bold text-neutral-900">
              {workspace?.responseDeadlineDate || 'Not Anchored (Awaiting qualifying contact)'}
            </span>
            {workspace?.isDeadlineAnchored && (
              <span className="text-sm text-neutral-500 block mt-0.5">
                Anchored once on first qualifying contact
              </span>
            )}
          </div>

          <div className="p-3 bg-neutral-50 rounded border border-neutral-200">
            <span className="text-neutral-500 block mb-1">Current Review Version:</span>
            <span className="font-bold text-neutral-900">v{workspace?.reviewVersion}</span>
            <span className="text-sm text-neutral-500 block mt-0.5">Refresh after another Agent changes this review</span>
          </div>

          <div className="p-3 bg-neutral-50 rounded border border-neutral-200">
            <span className="text-neutral-500 block mb-1">Hold Status:</span>
            <span className={isHold ? 'font-bold text-rose-700' : 'text-emerald-700 font-semibold'}>
              {isHold ? `ON HOLD: ${workspace?.holdReason}` : 'Active (Normal flow)'}
            </span>
          </div>
        </div>
      </div>

      {/* Deterministic Risk Suggestion Panel */}
      <div className="bg-white border border-neutral-200 rounded-lg p-5 shadow-2xs space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-neutral-100 pb-3">
          <div>
            <h3 className="text-sm font-semibold text-neutral-900 tracking-tight">
              Deterministic Policy Risk Assessment
            </h3>
            <p className="text-sm text-neutral-500 mt-0.5">
              Prototype Policy: <span className="font-sans">{risk?.policyVersion}</span>
            </p>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={handleProposeRisk}
              disabled={workspace?.reviewStatus === 'COMPLETED'}
              className="px-2.5 py-1 text-sm border border-neutral-300 rounded hover:bg-neutral-50 flex items-center gap-1 transition-colors"
            >
              <RefreshCw className="w-3 h-3" />
              <span>Recalculate Factors</span>
            </button>

            <button
              onClick={() => { setErrorMessage(null); setNextReviewDate(policyDate(targetRiskBand, risk?.intervalDays)); setIsConfirmRiskOpen(true); }}
              disabled={risk?.isProvisional || workspace?.reviewStatus === 'COMPLETED'}
              className="px-3 py-1 bg-blue-600 text-white rounded text-sm font-semibold hover:bg-blue-700 transition-colors shadow-xs"
            >
              {risk?.isConfirmedByStaff ? 'Re-confirm / Override' : 'Confirm Risk Classification'}
            </button>
          </div>
        </div>

        {/* Risk Score & Band Callout */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 text-sm font-sans">
          <div className="p-3.5 bg-neutral-50 rounded border border-neutral-200">
            <span className="text-neutral-500 block mb-1">Calculated Score</span>
            <span className="text-xl font-bold tabular-nums text-neutral-900">
              {risk?.calculatedScore} known points
              <span className="block text-sm font-normal mt-1">{risk?.isProvisional ? 'Incomplete inputs — classification pending' : '0–1 Low · 2–4 Medium · 5+ High'}</span>
            </span>
          </div>

          <div className="p-3.5 bg-neutral-50 rounded border border-neutral-200">
            <span className="text-neutral-500 block mb-1">Policy Suggested Band</span>
            <div className="mt-1">
              <StatusBadge
                status={risk?.isProvisional ? 'AWAITING FACTORS' : risk?.suggestedBand || 'AWAITING REVIEW'}
                variant={
                  risk?.isProvisional ? 'neutral' : risk?.suggestedBand === 'LOW'
                    ? 'success'
                    : risk?.suggestedBand === 'MEDIUM'
                    ? 'warning'
                    : 'danger'
                }
              />
            </div>
          </div>

          <div className="p-3.5 bg-neutral-50 rounded border border-neutral-200">
            <span className="text-neutral-500 block mb-1">Staff Confirmed Band</span>
            <div className="mt-1">
              {risk?.isConfirmedByStaff ? (
                <StatusBadge
                  status={risk.confirmedBand || risk.suggestedBand}
                  variant={
                    (risk.confirmedBand || risk.suggestedBand) === 'LOW'
                      ? 'success'
                      : (risk.confirmedBand || risk.suggestedBand) === 'MEDIUM'
                      ? 'warning'
                      : 'danger'
                  }
                />
              ) : (
                <span className="text-neutral-400">Awaiting Agent Confirmation</span>
              )}
            </div>
          </div>

          <div className="p-3.5 bg-neutral-50 rounded border border-neutral-200">
            <span className="text-neutral-500 block mb-1">Next Periodic Review Date</span>
            <span className="font-bold text-neutral-900 text-sm">
              {risk?.isProvisional ? 'Pending current factor review' : risk?.isConfirmedByStaff ? risk.nextReviewDate : 'Pending Agent confirmation'}
            </span>
          </div>
        </div>

        {risk?.confirmationReason && (
          <div className="p-3 bg-neutral-50 rounded border border-neutral-200 text-sm space-y-1">
            <span className="font-semibold text-neutral-700 block">
              Staff Confirmation / Override Justification:
            </span>
            <p className="text-neutral-800 leading-relaxed italic">{risk.confirmationReason}</p>
            <span className="text-sm text-neutral-400 font-sans block">
              Confirmed by {risk.confirmedByStaffName} on {risk.confirmedAt?.slice(0, 10)}
            </span>
          </div>
        )}

        {/* Contributing Risk Factors Breakdown */}
        <div className="space-y-2 pt-2">
          <span className="text-sm font-semibold text-neutral-700 block">
            Contributing Deterministic Factors ({risk?.factors.length})
          </span>
          <div className="divide-y divide-neutral-100 border border-neutral-200 rounded-lg overflow-hidden bg-white text-sm">
            {risk?.factors.map((f, idx) => (
              <div key={idx} className="p-3 flex items-center justify-between gap-4">
                <div>
                  <div className="font-semibold text-neutral-900">{f.description}</div>
                  <div className="text-sm text-neutral-400 font-sans mt-0.5">{f.factorCode}</div>
                </div>
                <div className="flex items-center gap-3 font-sans">
                  <span
                    className={`font-semibold ${
                      f.impact === 'HIGH'
                        ? 'text-rose-700'
                        : f.impact === 'MEDIUM'
                        ? 'text-amber-700'
                        : 'text-neutral-600'
                    }`}
                  >
                    {f.impact} impact
                  </span>
                  <span className="tabular-nums font-bold text-neutral-800">
                    +{f.scoreContribution} pts
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      <section className="bg-white border border-neutral-200 rounded-lg p-5 space-y-4">
        <h3 className="font-semibold">Review risk factors</h3>
        <p className="text-sm text-neutral-600">Use the current approved client information and supporting evidence. Unknown is not No. These are human determinations for a synthetic prototype, not automated screening. Missing mandatory evidence cannot be overridden by selecting No.</p>
        {risk?.missingOrStaleInputs.length ? <Alert type="warning" title="Inputs need review"><ul>{risk.missingOrStaleInputs.map((text, i) => <li key={i}>{text}</li>)}</ul></Alert> : null}
        <div className="grid sm:grid-cols-2 gap-4">{riskFields.map(([key, label]) => (
          <label key={key} className="text-sm font-medium">{label}
            <select aria-label={label} value={factorValues[key] === undefined ? '' : String(factorValues[key])}
              disabled={workspace?.reviewStatus === 'COMPLETED'}
              onChange={e => setFactorValues(current => ({ ...current, [key]: e.target.value === '' ? undefined : e.target.value === 'true' }))}
              className="block w-full border border-neutral-300 rounded-lg p-2 mt-1">
              <option value="">Unknown / not reviewed</option><option value="false">No — reviewed</option><option value="true">Yes — reviewed</option>
            </select>
          </label>
        ))}</div>
        <label className="block text-sm font-medium">Factor evidence notes
          <textarea aria-label="Factor evidence notes" disabled={workspace?.reviewStatus === 'COMPLETED'} value={factorNotes} onChange={e => setFactorNotes(e.target.value)} className="block w-full border border-neutral-300 rounded-lg p-3 mt-1" rows={3} />
        </label>
        <button onClick={handleSaveFactors} disabled={savingFactors || factorNotes.trim().length < 5 || riskFields.some(([key]) => typeof factorValues[key] !== 'boolean') || workspace?.reviewStatus === 'COMPLETED'} className="px-4 py-2 bg-blue-600 text-white rounded-lg disabled:opacity-40">{savingFactors ? 'Saving factors…' : 'Save reviewed factors'}</button>
      </section>

      {/* Explicit Contact Workflow & Response Tracking */}
      <div className="bg-white border border-neutral-200 rounded-lg p-5 shadow-2xs space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-neutral-100 pb-3">
          <div>
            <h3 className="text-sm font-semibold text-neutral-900 tracking-tight">
              Customer Contact Attempts &amp; Response Evidence
            </h3>
            <p className="text-sm text-neutral-500 mt-0.5">
              Tracks local email acceptance and human contact evidence separately from an actual client response. AWS SES feedback is not yet integrated.
            </p>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => { setErrorMessage(null); setIsResponseOpen(true); }}
              disabled={workspace?.reviewStatus === 'COMPLETED'}
              className="px-3 py-1.5 border border-emerald-300 bg-emerald-50 text-emerald-900 rounded-lg text-sm font-semibold hover:bg-emerald-100 flex items-center gap-1.5 transition-colors"
            >
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
              <span>Record Client Response</span>
            </button>

            <button
              onClick={() => { setErrorMessage(null); setIsContactOpen(true); }}
              disabled={workspace?.reviewStatus === 'COMPLETED'}
              className="px-3 py-1.5 bg-blue-600 text-white rounded-lg text-sm font-semibold hover:bg-blue-700 flex items-center gap-1.5 transition-colors shadow-xs"
            >
              <Send className="w-3.5 h-3.5" />
              <span>Record Contact Attempt</span>
            </button>
          </div>
        </div>

        {/* Contact Attempts Table */}
        <DataTable
          columns={[
            { key: 'date', label: 'Attempt Date & Staff' },
            { key: 'channel', label: 'Channel & Target' },
            { key: 'status', label: 'Contact / Email Outcome' },
            { key: 'deadline', label: 'Anchored Deadline' },
            { key: 'response', label: 'Actual Client Response', align: 'right' }
          ]}
          isLoading={false}
          isEmpty={workspace?.contactAttempts.length === 0}
          emptyMessage="No contact attempts recorded yet. Initiate contact to anchor response deadline."
        >
          {workspace?.contactAttempts.map((c) => (
            <tr key={c.id} className="hover:bg-neutral-50/70 transition-colors">
              <td className="py-3 px-4 text-sm font-sans">
                <div className="font-semibold text-neutral-800">{c.attemptedAt.slice(0, 10)}</div>
                <div className="text-neutral-500 mt-0.5">{c.initiatedByStaffName}</div>
              </td>
              <td className="py-3 px-4 text-sm">
                <div className="font-semibold text-neutral-900 font-sans">{c.channel}</div>
                <div className="text-neutral-500 font-sans text-sm mt-0.5">{c.targetAddressOrNumber}</div>
              </td>
              <td className="py-3 px-4 text-sm">
                <StatusBadge
                  status={c.deliveryStatus}
                  variant={
                    c.deliveryStatus === 'DELIVERED'
                      ? 'success'
                      : c.deliveryStatus === 'ACCEPTED'
                      ? 'info'
                      : 'danger'
                  }
                />
                <div className="text-sm text-neutral-500 font-sans mt-0.5">{c.deliveryFeedbackNote}</div>
              </td>
              <td className="py-3 px-4 text-sm font-sans">
                {c.qualifiesDeadlineAnchor ? (
                  <span className="font-semibold text-emerald-800">
                    Anchored: {c.deadlineAnchorDate}
                  </span>
                ) : (
                  <span className="text-neutral-400">Did not anchor deadline</span>
                )}
              </td>
              <td className="py-3 px-4 text-right text-sm">
                {c.clientResponded ? (
                  <div>
                    <span className="inline-flex items-center gap-1 text-emerald-700 font-semibold font-sans text-sm">
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      Response Verified
                    </span>
                    <div className="text-sm text-neutral-500 italic mt-0.5">
                      {c.clientResponseEvidence}
                    </div>
                  </div>
                ) : (
                  <span className="text-neutral-400 font-sans text-sm">Awaiting Response</span>
                )}
              </td>
            </tr>
          ))}
        </DataTable>
      </div>

      {/* Completion History */}
      <div className="bg-white border border-neutral-200 rounded-lg p-5 shadow-2xs space-y-4">
        <div>
          <h3 className="text-sm font-semibold text-neutral-900">Archived Review Completion History</h3>
          <p className="text-sm text-neutral-500 mt-0.5">Historical periodic review cycles completed by staff.</p>
        </div>

        <div className="space-y-2">
          {workspace?.completionHistory.length === 0 ? (
            <p className="text-sm text-neutral-500 p-4 bg-neutral-50 rounded border border-neutral-200 text-center">
              No historical review cycles completed for this client.
            </p>
          ) : (
            workspace?.completionHistory.map((h, i) => (
              <div key={i} className="p-3 bg-neutral-50 rounded border border-neutral-200 text-sm space-y-1">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-neutral-900">
                    Completed by {h.completedByStaffName} on {h.completedAt.slice(0, 10)}
                  </span>
                  <StatusBadge status={`Risk: ${h.confirmedRiskBand}`} variant="success" />
                </div>
                <p className="text-neutral-700">{h.evidenceNotes}</p>
                <div className="text-sm text-neutral-400 font-sans">
                  Scheduled Next Cycle: {h.nextReviewDate}
                </div>
              </div>
            ))
          )}
        </div>
      </div>

      {/* Risk Confirmation / Override Modal */}
      <Modal
        isOpen={isConfirmRiskOpen}
        onClose={() => setIsConfirmRiskOpen(false)}
        title="Confirm / Override Risk Classification"
        description="Preserves expected policy version and requires explicit reason for override."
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
            <button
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
        onClose={() => setIsContactOpen(false)}
        title="Record Customer Contact Attempt"
        description="Email queues a local message. Human contact requires evidence. A qualifying attempt starts the response deadline."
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

          {contactChannel !== 'EMAIL' && <label className="block text-sm font-medium">Contact evidence<textarea required minLength={5} rows={3} value={contactEvidence} onChange={event => setContactEvidence(event.target.value)} className="w-full border border-neutral-300 rounded-lg p-3 mt-1" placeholder="Describe the actual call, visit or delivery evidence." /></label>}
          <div className="flex justify-end gap-2 pt-2 border-t border-neutral-100">
            <button
              type="button"
              onClick={() => setIsContactOpen(false)}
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
              Dispatch &amp; Record Attempt
            </button>
          </div>
        </form>
      </Modal>

      {/* Record Client Response Modal */}
      <Modal
        isOpen={isResponseOpen}
        onClose={() => setIsResponseOpen(false)}
        title="Record Actual Client Response Evidence"
        description="Records evidence received from client. SES delivery alone does not qualify."
      >
        <div className="space-y-4">
          {modalError}
          <label className="block text-sm font-medium">Related contact attempt<select aria-label="Related contact attempt" required value={responseAttemptId} onChange={event => setResponseAttemptId(event.target.value)} className="w-full border border-neutral-300 rounded-lg p-3 mt-1"><option value="">Choose the contact the client responded to</option>{workspace?.contactAttempts.map(attempt => <option key={attempt.id} value={attempt.id}>{attempt.channel} · {attempt.attemptedAt.slice(0,16).replace('T',' ')} · {attempt.id}</option>)}</select></label>
          <div>
            <label className="block text-sm font-semibold text-neutral-700 mb-1">
              Response Evidence Notes (Mandatory)
            </label>
            <textarea aria-label="Response Evidence Notes (Mandatory)"
              rows={3}
              required
              value={responseNotes}
              onChange={(e) => setResponseNotes(e.target.value)}
              placeholder="e.g. Client confirmed receipt of KYC inquiry and submitted signed declaration via WhatsApp."
              className="w-full text-sm border border-neutral-300 rounded-lg p-3 focus:outline-hidden focus:ring-1 focus:ring-neutral-900"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2 border-t border-neutral-100">
            <button
              onClick={() => setIsResponseOpen(false)}
              className="px-4 py-2 text-sm font-medium text-neutral-600 hover:bg-neutral-100 rounded-lg transition-colors"
            >
              Cancel
            </button>
            <button
              disabled={isSubmittingResponse || responseNotes.trim().length < 5}
              onClick={handleRecordResponse}
              className="px-4 py-2 text-sm font-semibold text-white bg-emerald-700 hover:bg-emerald-800 rounded-lg transition-colors flex items-center gap-1.5 shadow-xs disabled:opacity-50"
            >
              {isSubmittingResponse && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              Save Response Evidence
            </button>
          </div>
        </div>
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
            <button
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
            <button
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
        onClose={() => setIsCompleteOpen(false)}
        title="Complete Periodic KYC Review"
        description="Records formal completion and registers next scheduled cycle date."
      >
        <div className="space-y-4">
          {modalError}
          <Alert type="info">
            Completion records the Agent decision under the prototype policy. It is not regulatory certification or bank-account approval.
          </Alert>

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
              onClick={() => setIsCompleteOpen(false)}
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
