import React, { useState } from 'react';
import { createRoot } from 'react-dom/client';
import { ApiContext } from '../../src/api';
import type { ApiClient } from '../../src/api/types';
import type { AiProposal, InteractionSource } from '../../src/types';
import { AiProposalReview } from '../../src/features/interactions/AiProposalReview';
import { InteractionsTab } from '../../src/features/interactions/InteractionsTab';
import '../../src/index.css';
import '../../src/design-system.css';

// Isolated component fixture: all edits and decisions stay in page memory.
const mode = new URLSearchParams(location.search);
// A browser-generated silent WAV verifies actual media playback without provider/data access.
const wav = new ArrayBuffer(44 + 20 * 8000 * 2);
const wave = new DataView(wav);
for (const [offset,value] of [[0,'RIFF'],[8,'WAVE'],[12,'fmt '],[36,'data']] as const) [...value].forEach((char,index)=>wave.setUint8(offset+index,char.charCodeAt(0)));
wave.setUint32(4,wav.byteLength-8,true);wave.setUint32(16,16,true);wave.setUint16(20,1,true);wave.setUint16(22,1,true);wave.setUint32(24,8000,true);wave.setUint32(28,16000,true);wave.setUint16(32,2,true);wave.setUint16(34,16,true);wave.setUint32(40,wav.byteLength-44,true);
const audioUrl = URL.createObjectURL(new Blob([wav],{type:'audio/wav'}));
const quotes = [
  "I'll send you a progress update by Monday, December 14th, 2026.",
  "I'll need to download the payslip from the employee portal. Could I get it to you by Tuesday, December 15th, 2026?",
];
const proposal: AiProposal = {
  id: 'fixture-proposal', clientId: 'fixture-client', sourceId: 'fixture-source', version: 1, status: 'DRAFT',
  createdAt: '2026-10-15T00:00:00Z', provider: 'COMPONENT_FIXTURE',
  proposedSummary: 'Synthetic UI check: review a progress update and payslip delivery separately.',
  sourceEvidenceQuotes: quotes, proposedClientFields: { phone: '+6500000000' }, proposedFollowUpTasks: [],
  ambiguities: mode.has('warnings') ? ['Confirm the responsible person.', 'Unsupported model quotes were omitted.'] : [],
  proposedUndatedTasks: mode.has('no-tasks') ? [] : quotes.map((quote, index) => ({
    title: quote, description: quote, sourceQuote: quote, sourceCategory: 'UNATTRIBUTED_COMMITMENT', speaker: 'UNKNOWN',
    extractionMethod: 'SOURCE_DATE_RECOVERY', deadlineText: quote, suggestedDueDate: index ? '2026-12-15' : '2026-12-14',
    dateProvenance: { sourceText: index ? 'December 15th, 2026' : 'December 14th, 2026', yearSource: 'EXPLICIT_IN_QUOTE', needsAgentConfirmation: true },
    clarificationRequired: ['Confirm the responsible person before selecting this suggestion.'],
  })),
};
const source: InteractionSource = {
  id: 'fixture-source', clientId: 'fixture-client', version: 1, title: 'Synthetic meeting', channel: 'IN_PERSON',
  rawContent: quotes.join(' '), sourceMetadata: { timestamp: '2026-10-15T00:00:00Z', audioFileName: mode.has('no-file') ? undefined : 'synthetic-meeting.webm' },
  aiStatus: mode.has('failed')?'FAILED':'PROPOSAL_READY', aiProposalId:proposal.id, createdAt: '2026-10-15T00:00:00Z',
};
if (mode.has('audio')) {
  source.channel='PHONE_AUDIO';source.transcribedText=quotes[0]+' [unrecognisable] '+quotes[1];source.durationSeconds=20;
  source.transcriptSegments=mode.has('no-timing')?[]:[{startSeconds:0,endSeconds:4,text:quotes[0]},{startSeconds:12,endSeconds:14,text:'[unrecognisable]'},{startSeconds:14,endSeconds:20,text:quotes[1]}];
}
if (mode.has('stale')) proposal.sourceVersion=2;
if (mode.has('fresh-source')) proposal.sourceVersion=2;
if (mode.has('repeated')) {source.transcribedText=quotes[0]+' '+quotes[0];source.transcriptSegments=[];}
if (mode.has('repeated-timed')) {source.transcribedText=quotes[0]+' '+quotes[0];source.transcriptSegments=[{startSeconds:0,endSeconds:4,text:quotes[0]},{startSeconds:8,endSeconds:12,text:quotes[0]}];}
if (mode.has('cluster')) source.transcriptSegments=[{startSeconds:0,endSeconds:.1,text:quotes[0]},{startSeconds:.1,endSeconds:.2,text:'[unrecognisable]'},{startSeconds:.2,endSeconds:.4,text:quotes[1]}];
if (mode.has('long')) {
  source.transcriptSegments=Array.from({length:40},(_,index)=>({startSeconds:index/2,endSeconds:(index+1)/2,text:`Passage ${index+1}. Review the client's documents and confirm the next action. This synthetic passage provides enough context to exercise scrolling in a long transcript.`}));
  source.transcribedText=source.transcriptSegments.map(segment=>segment.text).join(' ');
}
function Fixture() {
  const [saved, setSaved] = useState(proposal);
  const [decision, setDecision] = useState('none');
  const [decisionCalls, setDecisionCalls] = useState(0);
  const [saveCalls,setSaveCalls] = useState(0);
  const fixtureApi = {
    updateAiProposal: async (_clientId: string, _proposalId: string, changes: Partial<AiProposal>) => {
      setSaveCalls(count=>count+1);
      if (mode.has('update-error')) throw new Error('Synthetic save failure. Your draft was kept.');
      const next = { ...saved, ...changes, version: saved.version + 1 };
      setSaved(next);
      if(mode.has('lost-save'))throw {outcomeUnknown:true,message:'Synthetic lost save acknowledgement.'};
      return next;
    },
    getAiProposal:async()=>saved,
    listInteractionSources:async()=>[source],
    getInteractionSource:async()=>({...source,version:mode.has('fresh-source')?2:source.version}),
    listApprovedInteractions:async()=>[],
    getEvidenceAccessUrl:async()=>{if(mode.has('audio-error'))throw new Error('Synthetic original unavailable.');return {accessUrl:audioUrl};},
    getClient: async () => ({ version: 1 }),
    reviewAiProposal: async (_clientId: string, _proposalId: string, value: string) => {
      setDecisionCalls(count => count + 1);
      if (mode.has('decision-conflict')) throw new Error('Synthetic version conflict. Refresh and review the current draft.');
      setDecision(value);
    },
  } as unknown as ApiClient;
  return <ApiContext.Provider value={fixtureApi}><main style={{ maxWidth: 1120, margin: '0 auto', padding: 16 }}>
    <p className="mb-4 text-sm font-medium">Synthetic component check — no live API or AI; edits are held only in this page.</p>
    {mode.has('workspace')?<InteractionsTab clientId="fixture-client" clientName="Synthetic client"/>:<AiProposalReview proposal={proposal} source={source} onDecisionComplete={() => {}} onClose={() => {}} />}
    <p role="status" aria-label="Fixture selected drafts">Selected drafts: {saved.proposedFollowUpTasks.map(task => `${task.dueDate}: ${task.title}`).join('; ') || 'none'}</p>
    <p role="status" aria-label="Fixture decision">Decision: {decision}; calls: {decisionCalls}</p>
    <p role="status" aria-label="Fixture saves">Saves: {saveCalls}</p>
  </main></ApiContext.Provider>;
}
createRoot(document.getElementById('root')!).render(<Fixture />);
