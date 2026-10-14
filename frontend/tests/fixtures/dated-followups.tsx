import React, { useState } from 'react';
import { createRoot } from 'react-dom/client';
import { ApiContext } from '../../src/api';
import type { ApiClient } from '../../src/api/types';
import type { AiProposal, InteractionSource } from '../../src/types';
import { AiProposalReview } from '../../src/features/interactions/AiProposalReview';
import '../../src/index.css';
import '../../src/design-system.css';

// Isolated component fixture: no live API, model, client record or approval.
const quotes = [
  "I'll send you a progress update by Monday, December 14th, 2026.",
  "I'll need to download the payslip from the employee portal. Could I get it to you by Tuesday, December 15th, 2026?",
];
const proposal: AiProposal = {
  id: 'fixture-proposal', clientId: 'fixture-client', sourceId: 'fixture-source', version: 1, status: 'DRAFT',
  createdAt: '2026-10-15T00:00:00Z', provider: 'COMPONENT_FIXTURE',
  proposedSummary: 'Synthetic UI check: review a progress update and payslip delivery separately.',
  sourceEvidenceQuotes: quotes, proposedClientFields: {}, proposedFollowUpTasks: [],
  proposedUndatedTasks: quotes.map((quote, index) => ({
    title: quote, description: quote, sourceQuote: quote, sourceCategory: 'UNATTRIBUTED_COMMITMENT', speaker: 'UNKNOWN',
    extractionMethod: 'SOURCE_DATE_RECOVERY', deadlineText: quote, suggestedDueDate: index ? '2026-12-15' : '2026-12-14',
    dateProvenance: { sourceText: index ? 'December 15th, 2026' : 'December 14th, 2026', yearSource: 'EXPLICIT_IN_QUOTE', needsAgentConfirmation: true },
    clarificationRequired: ['Confirm the responsible person before selecting this suggestion.'],
  })),
};
const source: InteractionSource = {
  id: 'fixture-source', clientId: 'fixture-client', version: 1, title: 'Synthetic meeting', channel: 'IN_PERSON',
  rawContent: quotes.join(' '), sourceMetadata: { timestamp: '2026-10-15T00:00:00Z' },
  aiStatus: 'PROPOSAL_READY', createdAt: '2026-10-15T00:00:00Z',
};
function Fixture() {
  const [saved, setSaved] = useState(proposal);
  const fixtureApi = {
    updateAiProposal: async (_clientId: string, _proposalId: string, changes: Partial<AiProposal>) => {
      const next = { ...saved, ...changes, version: saved.version + 1 };
      setSaved(next); return next;
    },
    getClient: async () => { throw new Error('Live client access is disabled in this fixture.'); },
    reviewAiProposal: async () => { throw new Error('Approval is disabled in this fixture.'); },
  } as unknown as ApiClient;
  return <ApiContext.Provider value={fixtureApi}><main style={{ maxWidth: 1120, margin: '0 auto', padding: 16 }}>
    <p className="mb-4 text-sm font-medium">Synthetic component check — no live API or AI; edits are held only in this page.</p>
    <AiProposalReview proposal={proposal} source={source} onDecisionComplete={() => {}} onClose={() => {}} />
    <p role="status" aria-label="Fixture selected drafts">Selected drafts: {saved.proposedFollowUpTasks.map(task => `${task.dueDate}: ${task.title}`).join('; ') || 'none'}</p>
  </main></ApiContext.Provider>;
}
createRoot(document.getElementById('root')!).render(<Fixture />);
