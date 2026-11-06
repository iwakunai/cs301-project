import { createRoot } from 'react-dom/client';
import { ApiContext } from '../../src/api';
import type { ApiClient } from '../../src/api/types';
import { INITIAL_KYC_REVIEWS } from '../../src/api/mockData';
import { KycTab } from '../../src/features/kyc/KycTab';
import '../../src/index.css';
import '../../src/design-system.css';

// Page-memory API only: no live API, AWS, email or client records are accessed.
const mode = new URLSearchParams(location.search);
let workspace = structuredClone(Object.values(INITIAL_KYC_REVIEWS)[0]);
workspace.riskAssessment = { ...workspace.riskAssessment, policyVersion: 'SYNTHETIC-QA', calculatedScore: 6,
  suggestedBand: 'HIGH', confirmedBand: 'HIGH', isProvisional: false, confirmedByStaffName: 'Synthetic Agent',
  confirmationReason: 'Fictional reviewed factors for component testing only.', confirmedAt: '2026-11-06T02:00:00Z',
  nextReviewDate: '2026-12-06', factors: [
    { factorCode: 'PEP', description: 'Fictional PEP factor', impact: 'HIGH', scoreContribution: 3 },
    { factorCode: 'GEOGRAPHY', description: 'Fictional geography factor', impact: 'HIGH', scoreContribution: 2 },
    { factorCode: 'EVIDENCE', description: 'Missing synthetic evidence', impact: 'LOW', scoreContribution: 1 },
  ] };
workspace.riskInputs = { pepIndicator: true, highRiskGeography: true, complexOwnership: false,
  multipleWealthSources: false, materialUnresolvedDiscrepancy: false, missingImportantEvidence: true,
  notes: 'Fictional factors; no real client screening.', version: 1, confirmedAt: '2026-11-06T02:00:00Z' };
workspace = { ...workspace, clientId: 'synthetic', reviewVersion: 7, completionHistory: [],
  isDeadlineAnchored: false, responseDeadlineDate: undefined, contactAttempts: mode.has('empty') ? [] : [{
    id: 'synthetic-phone', clientId: 'synthetic', channel: 'PHONE', attemptedAt: '2026-11-06T02:00:00Z',
    initiatedByStaffName: 'Synthetic Agent', targetAddressOrNumber: '+6580006002', deliveryStatus: 'DELIVERED',
    deliveryFeedbackNote: 'Synthetic phone contact only.', qualifiesDeadlineAnchor: false, clientResponded: false,
  }] };
let failResponse = mode.has('fail-response');
let failContact = mode.has('fail-contact');
const api = {
  getKycReview: async () => structuredClone(workspace),
  recordContactAttempt: async (_client, channel, target, expectedVersion, contactEvidence) => {
    if (failContact) { failContact = false; throw new Error('Synthetic contact save failed; nothing recorded.'); }
    if (expectedVersion !== workspace.reviewVersion) throw new Error('Synthetic version conflict.');
    workspace.contactAttempts.unshift({ id: `synthetic-${workspace.reviewVersion}`, clientId: 'synthetic', channel,
      targetAddressOrNumber: target, contactEvidence, attemptedAt: '2026-11-06T02:05:00Z',
      initiatedByStaffName: 'Synthetic Agent', deliveryStatus: 'REQUESTED', qualifiesDeadlineAnchor: false,
      clientResponded: false, deliveryFeedbackNote: 'Attempt recorded; no qualifying contact evidence yet.' });
    workspace.reviewVersion++;
    return structuredClone(workspace);
  },
  recordClientResponse: async (_client, evidenceNotes, expectedVersion, contactId) => {
    if (failResponse) { failResponse = false; throw new Error('Synthetic response save failed; nothing recorded.'); }
    if (expectedVersion !== workspace.reviewVersion) throw new Error('Synthetic version conflict.');
    const attempt = workspace.contactAttempts.find(row => row.id === contactId);
    if (!attempt) throw new Error('Synthetic contact is required.');
    attempt.clientResponded = true;
    attempt.clientResponseEvidence = evidenceNotes;
    workspace.reviewVersion++;
    return structuredClone(workspace);
  },
  saveRiskInputs: async (_client, inputs, notes, expectedVersion) => {
    const allowed = new Set(['pepIndicator', 'highRiskGeography', 'complexOwnership', 'multipleWealthSources', 'materialUnresolvedDiscrepancy', 'missingImportantEvidence']);
    for (const k of Object.keys(inputs)) {
      if (!allowed.has(k)) throw new Error(`Extra field ${k} is not permitted.`);
    }
    workspace.riskInputs = { ...inputs, notes, version: (workspace.riskInputs?.version || 1) + 1 };
    workspace.riskAssessment.isProvisional = false;
    workspace.reviewVersion++;
    return structuredClone(workspace);
  },
  confirmRiskAssessment: async (_client, band, reason, nextReviewDate, expectedVersion) => {
    workspace.riskAssessment.confirmedBand = band;
    workspace.riskAssessment.isConfirmedByStaff = true;
    workspace.riskAssessment.confirmationReason = reason;
    workspace.riskAssessment.nextReviewDate = nextReviewDate;
    workspace.reviewVersion++;
    return structuredClone(workspace);
  },
  completeKycReview: async (_client, confirmedBand, nextReviewDate, evidenceNotes, expectedVersion) => {
    if (!workspace.contactAttempts.some(a => a.clientResponded)) throw new Error('Delivery or acceptance is not an actual client response.');
    if (!workspace.riskAssessment.isConfirmedByStaff) throw new Error('Confirm the risk band before completing the review.');
    workspace.reviewStatus = 'COMPLETED';
    workspace.completionHistory.unshift({
      completedAt: new Date().toISOString(),
      completedByStaffName: 'Synthetic Agent',
      confirmedRiskBand: confirmedBand,
      nextReviewDate,
      evidenceNotes
    });
    workspace.reviewVersion++;
    return structuredClone(workspace);
  },
} satisfies Partial<ApiClient>;
createRoot(document.getElementById('root')!).render(<ApiContext.Provider value={api as ApiClient}>
  <main className="workspace-main" style={{ maxWidth: 1200, padding: 16, margin: '0 auto' }}>
    <p className="text-sm mb-4">Synthetic KYC component check · no messages are sent</p>
    <KycTab clientId="synthetic" clientEmail="client@example.invalid" />
  </main>
</ApiContext.Provider>);
