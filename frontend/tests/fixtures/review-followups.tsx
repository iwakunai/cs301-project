import { createRoot } from 'react-dom/client';
import { AuthProvider } from '../../src/auth/AuthContext';
import { ApiContext } from '../../src/api';
import type { ApiClient } from '../../src/api/types';
import { RmDashboard } from '../../src/features/dashboard/RmDashboard';
import { EvidenceReviewTab } from '../../src/features/onboarding/EvidenceReviewTab';
import '../../src/index.css';
import '../../src/design-system.css';

// Browser-memory-only fixtures: no application business endpoints are called.
const mode = new URLSearchParams(location.search);
const decided: string[] = [];
const review = {
  clientId: 'synthetic-client', status: 'IN_PROGRESS', reviewCycle: 1, reviewVersion: 3, declarationStatus: 'MISSING',
  declarationNotes: '', evidenceChecklist: [], activeOcrJobs: [], unclassifiedEvidence: [],
  structuredDeclarations: { wealthSources: [] },
};
const api = {
  listClients: async () => {
    if (mode.has('clients-error')) throw new Error('Synthetic client read failure.');
    return { items: [], total: 0, page: 1, pageSize: 10, hasMore: false };
  },
  listFollowUpTasksForClients: async () => [],
  getOnboardingReview: async () => review,
  getClient: async () => ({ version: 1 }),
  decideOnboarding: async (_client: string, decision: string, notes: string) => {
    decided.push(`${decision}:${notes}`);
    document.getElementById('decided')!.textContent = decided.join('|');
    return review;
  },
} as unknown as ApiClient;

createRoot(document.getElementById('root')!).render(<AuthProvider><ApiContext.Provider value={api}>
  <main className="p-4 md:p-8">
    {mode.has('evidence') ? <EvidenceReviewTab clientId="synthetic-client" clientName="Synthetic Client" />
      : <RmDashboard onNavigateToClients={() => {}} onSelectClient={() => {}} />}
    <output id="decided" aria-label="Fixture decisions" />
  </main>
</ApiContext.Provider></AuthProvider>);
