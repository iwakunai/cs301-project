import React, { useState } from 'react';
import { createRoot } from 'react-dom/client';
import { AuthProvider } from '../../src/auth/AuthContext';
import { ApiContext } from '../../src/api';
import type { OnboardingReview } from '../../src/types';
import { EvidenceReviewTab } from '../../src/features/onboarding/EvidenceReviewTab';
import '../../src/index.css';
import '../../src/design-system.css';

const mockReview: OnboardingReview = {
  clientId: 'synthetic-client',
  reviewVersion: 2,
  reviewCycle: 2,
  declarationStatus: 'SUBMITTED',
  declarationNotes: 'Tested with synthetic demo evidence.',
  evidenceChecklist: [
    { type: 'PASSPORT', label: 'Government Photo ID (Passport)', isMandatory: true, isSatisfied: true, evidenceId: 'ev-c2-passport' },
    { type: 'PROOF_OF_ADDRESS', label: 'Proof of Residential Address', isMandatory: true, isSatisfied: false }
  ],
  activeOcrJobs: [
    {
      jobId: 'job-pending-1',
      clientId: 'synthetic-client',
      evidenceId: 'ev-c2-addr',
      fileName: 'utility-bill.pdf',
      status: 'PENDING',
      progressPercent: 0,
      createdAt: '2026-11-06T14:30:00Z',
      extractions: []
    },
    {
      jobId: 'job-failed-1',
      clientId: 'synthetic-client',
      evidenceId: 'ev-c2-corrupt',
      fileName: 'corrupt-document.png',
      status: 'FAILED',
      progressPercent: 0,
      createdAt: '2026-11-06T14:28:00Z',
      errorMessage: 'Document processing did not complete. The original could not be decoded. Reject or reopen this review cycle and upload a fresh original, or inspect the file.',
      extractions: []
    },
    {
      jobId: 'job-completed-1',
      clientId: 'synthetic-client',
      evidenceId: 'ev-c2-passport',
      fileName: 'singapore-passport.png',
      status: 'COMPLETED',
      progressPercent: 100,
      createdAt: '2026-11-06T14:25:00Z',
      completedAt: '2026-11-06T14:26:15Z',
      extractions: [
        {
          candidateId: 'cand-first-name',
          fieldKey: 'firstName',
          fieldLabel: 'First name',
          extractedValue: 'Amelia',
          pageNumber: 1,
          boundingBoxLabel: "OCR source-line pixels: {'Width': 0.1234567, 'Height': 0.0456789, 'Left': 0.5123456, 'Top': 0.6789012}",
          confidencePercent: 96,
          disposition: 'PENDING_REVIEW'
        },
        {
          candidateId: 'cand-last-name',
          fieldKey: 'lastName',
          fieldLabel: 'Last name',
          extractedValue: 'Tan',
          pageNumber: 1,
          boundingBoxLabel: 'Visual Zone 1',
          confidencePercent: 98,
          disposition: 'APPROVED'
        }
      ]
    }
  ],
  previousCycles: [
    {
      cycleNumber: 1,
      decisions: [
        {
          decision: 'APPROVED',
          reviewType: 'ONBOARDING',
          reason: 'Cycle 1 approved all submitted evidence.',
          createdAt: '2026-11-06T14:15:00Z'
        },
        {
          decision: 'REOPENED',
          reviewType: 'EVIDENCE_REOPEN',
          reason: 'Reopened to update client residential proof.',
          createdAt: '2026-11-06T14:20:00Z'
        }
      ],
      evidence: [
        {
          evidenceId: 'ev-c1-pass-original',
          fileName: 'c1-passport-specimen.png',
          documentType: 'PASSPORT',
          sha256: 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
          acceptedVersion: 1,
          extractionsCount: 11,
          uploadedAt: '2026-11-06T14:05:00Z'
        }
      ]
    }
  ],
  status: 'IN_PROGRESS'
};

function Fixture() {
  const [review, setReview] = useState<OnboardingReview>(mockReview);
  const [inspectedId, setInspectedId] = useState<string | null>(null);

  const api: any = {
    getOnboardingReview: async () => review,
    getEvidenceAccessUrl: async (evidenceId: string) => {
      setInspectedId(evidenceId);
      return { accessUrl: `https://example.test/originals/${evidenceId}`, expiresInSeconds: 60 };
    },
    recordOnboardingDecision: async (_clientId: string, body: any) => {
      setReview(current => ({ ...current, status: body.decision }));
      return { ...review, status: body.decision };
    },
    reopenOnboarding: async () => review
  };

  return (
    <ApiContext.Provider value={api}>
      <AuthProvider>
        <main className="p-6 max-w-5xl mx-auto space-y-6">
          <h1 className="text-xl font-bold">Evidence Review Fixes Fixture</h1>
          {inspectedId && <div data-testid="inspected-evidence-id">Inspected: {inspectedId}</div>}
          <EvidenceReviewTab clientId="synthetic-client" />
        </main>
      </AuthProvider>
    </ApiContext.Provider>
  );
}

createRoot(document.getElementById('root')!).render(<Fixture />);
