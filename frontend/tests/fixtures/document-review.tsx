import React from 'react';
import { createRoot } from 'react-dom/client';
import { ApiContext } from '../../src/api';
import type { ApiClient } from '../../src/api/types';
import type { DocumentOcrJob, OnboardingReview, OcrCandidateExtraction } from '../../src/types';
import { EvidenceReviewTab } from '../../src/features/onboarding/EvidenceReviewTab';
import '../../src/index.css';
import '../../src/design-system.css';

const candidate: OcrCandidateExtraction = { candidateId: 'pending-candidate', fieldKey: 'state', fieldLabel: 'State',
  extractedValue: 'Singapore', currentApprovedValue: 'Central Region', confidencePercent: 96, pageNumber: 1,
  boundingBoxLabel: 'OCR source-line pixels: left 100, top 200', sourceQuote: 'State: Singapore',
  isMismatch: true, isLowConfidence: false, disposition: 'PENDING_REVIEW' };
const job: DocumentOcrJob = { jobId: 'current-job', evidenceId: 'current-original', clientId: 'fixture-client',
  fileName: 'current-address.pdf', status: 'COMPLETED', progressPercent: 100, createdAt: '2026-11-01T00:00:00Z',
  extractions: [candidate, { ...candidate, candidateId: 'decided-candidate', fieldLabel: 'Saved address', disposition: 'APPROVED',
    decisionReason: 'Compared the exact original address.' }] };
const review: OnboardingReview = { clientId: 'fixture-client', reviewVersion: 3, reviewCycle: 2,
  declarationStatus: 'SUBMITTED', declarationNotes: 'Declarations recorded.', status: 'IN_PROGRESS', evidenceChecklist: [],
  reconciliation: { flags: [{ code: 'MISMATCH', message: 'Resolve the State mismatch before approval.' }] },
  activeOcrJobs: [job, { ...job, jobId: 'queued', evidenceId: 'queued-original', fileName: 'queued-payslip.pdf',
    status: 'PENDING', processingStage: 'QUEUED', acceptedAt: new Date(Date.now() - 183000).toISOString(), extractions: [] },
  { ...job, jobId: 'provider', evidenceId: 'provider-original', fileName: 'provider-running.pdf', status: 'RUNNING',
    processingStage: 'AWAITING_RESULT', acceptedAt: new Date(Date.now() - 63000).toISOString(), extractions: [] }] };
if (new URLSearchParams(location.search).has('candidate-safety')) {
  const name = { ...candidate, fieldKey: 'fullName', fieldLabel: 'Account holder',
    extractedValue: 'Caleb Tan', currentApprovedValue: 'Caleb Tan', confidencePercent: 95, isMismatch: false };
  review.activeOcrJobs = [{ ...job, extractions: [
    { ...name, candidateId: 'matching-name', reviewReasons: ['CONFLICTING_VALUES'], sourceQuote: 'Account holder: Caleb Tan' },
    { ...name, candidateId: 'conflicting-name', extractedValue: 'Mock utility statement TEST ONLY', isMismatch: true,
      reviewReasons: ['CONFLICTING_VALUES'], sourceQuote: 'Account holder: Mock utility statement TEST ONLY' },
    { ...candidate, candidateId: 'repeated', fieldLabel: 'Postal code', extractedValue: '123456', currentApprovedValue: '123456',
      isMismatch: false, reviewReasons: ['REPEATED_FIELD'], sourceQuote: 'Postal code: 123456' },
    { ...name, candidateId: 'low-recognition', fieldLabel: 'First name', confidencePercent: 74, isLowConfidence: true,
      reviewReasons: ['LOW_OCR_CONFIDENCE'], sourceQuote: 'First name: Caleb' },
    { ...name, candidateId: 'layout', fieldLabel: 'Address', reviewReasons: ['LAYOUT_REVIEW'], sourceQuote: 'Address\n10 Synthetic Street' },
    { ...name, candidateId: 'legacy', fieldLabel: 'Earlier candidate', isLowConfidence: true },
    { ...name, candidateId: 'parse', fieldLabel: 'Expiry date', reviewReasons: ['PARSE_ISSUE'],
      extractedValue: '04/05/2031', parseIssue: 'Unrecognized or ambiguous date; supply an ISO date after original review.' },
  ] }];
  review.reconciliation = { flags: [] };
}
const api = {
  getOnboardingReview: async () => structuredClone(review),
  getOnboardingHistory: async (_id: string, page = 1) => ({ page, pageSize: 10, hasMore: page === 1,
    items: [{ evidenceId: 'old-original', fileName: page === 1 ? 'old-passport.pdf' : 'legacy-passport.pdf',
      documentType: 'PASSPORT', jobId: 'old-job', reviewCycle: page === 1 ? 1 : null }],
    decisions: page === 1 ? [{ reviewCycle: 1, decision: 'APPROVED', reason: 'Originals reviewed in the earlier cycle.', createdAt: '2026-10-01T00:00:00Z' }] : [] }),
  getDocumentJob: async () => ({ ...job, fileName: 'old-passport.pdf', extractions: [{ ...candidate,
    disposition: 'OVERRIDDEN', overrideValue: 'Singapore', decisionReason: 'Corrected from the original.', candidateId: 'old-candidate' }] }),
  getEvidenceAccessUrl: async () => ({ accessUrl: '/synthetic-original', expiresInSeconds: 0 }),
} as unknown as ApiClient;
createRoot(document.getElementById('root')!).render(<ApiContext.Provider value={api}><main className="p-4"><EvidenceReviewTab clientId="fixture-client" clientName="Client" /></main></ApiContext.Provider>);
