import { useState } from 'react';
import { createRoot } from 'react-dom/client';
import { AuthProvider } from '../../src/auth/AuthContext';
import { ApiContext } from '../../src/api';
import type { ApiClient } from '../../src/api/types';
import { Layout } from '../../src/components/Layout';
import { StaffManagement } from '../../src/features/users/StaffManagement';
import { EvidenceReviewTab } from '../../src/features/onboarding/EvidenceReviewTab';
import { InteractionComposer, type CaptureMethod } from '../../src/features/interactions/InteractionComposer';
import { INITIAL_USERS, INITIAL_ONBOARDING_REVIEWS } from '../../src/api/mockData';
import '../../src/index.css';
import '../../src/design-system.css';

const review = structuredClone(Object.values(INITIAL_ONBOARDING_REVIEWS)[0]);
review.activeOcrJobs.forEach((job, documentIndex) => job.extractions.forEach((candidate, index) => {
  candidate.candidateId = `fixture-candidate-${documentIndex}-${index}`;
}));
const api = {
  listUsers: async () => INITIAL_USERS,
  getOnboardingReview: async () => review,
} as unknown as ApiClient;
function Fixture() {
  const mode = new URLSearchParams(location.search);
  const [method, setMethod] = useState<CaptureMethod | null>(mode.has('record') ? 'record' : mode.has('upload') ? 'upload' : null);
  return <AuthProvider><ApiContext.Provider value={api}><Layout currentRoute="staff" onRouteChange={() => {}}>
    {mode.has('evidence') ? <EvidenceReviewTab clientId="synthetic" clientName="Synthetic Client"/> : method ? <InteractionComposer clientId="synthetic" clientName="Synthetic Client" method={method} onMethodChange={setMethod} onClose={() => setMethod(null)} onSaved={() => { throw new Error('Fixture must not submit originals'); }} onTransferBlocked={() => {}}/> : <StaffManagement/>}
  </Layout></ApiContext.Provider></AuthProvider>;
}
createRoot(document.getElementById('root')!).render(<Fixture/>);
