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
if (mode.has('literal-markup')) source.rawContent = '<img src=x onerror=alert(1)> Please review the document.';
if (mode.has('audio')) {
  source.channel='PHONE_AUDIO';source.transcribedText=quotes[0]+' [unrecognisable] '+quotes[1];source.durationSeconds=20;
  source.transcriptSegments=mode.has('no-timing')?[]:[{startSeconds:0,endSeconds:4,text:quotes[0]},{startSeconds:12,endSeconds:14,text:'[unrecognisable]'},{startSeconds:14,endSeconds:20,text:quotes[1]}];
}
if (mode.has('stale')) proposal.sourceVersion=2;
if (mode.has('ai-waiting')||mode.has('ai-stale')) {source.aiStatus='AI_REQUESTED';source.aiProposalId=undefined;source.aiStale=mode.has('ai-stale')||undefined;}
if (mode.has('clarified')) proposal.status='CLARIFICATION_REQUESTED';
if (mode.has('fresh-source')) proposal.sourceVersion=2;
if (mode.has('repeated')) {source.transcribedText=quotes[0]+' '+quotes[0];source.transcriptSegments=[];}
if (mode.has('repeated-timed')) {source.transcribedText=quotes[0]+' '+quotes[0];source.transcriptSegments=[{startSeconds:0,endSeconds:4,text:quotes[0]},{startSeconds:8,endSeconds:12,text:quotes[0]}];}
if (mode.has('cluster')) source.transcriptSegments=[{startSeconds:0,endSeconds:.1,text:quotes[0]},{startSeconds:.1,endSeconds:.2,text:'[unrecognisable]'},{startSeconds:.2,endSeconds:.4,text:quotes[1]}];
if (mode.has('long')) {
  source.transcriptSegments=Array.from({length:40},(_,index)=>({startSeconds:index/2,endSeconds:(index+1)/2,text:`Passage ${index+1}. Review the client's documents and confirm the next action. This synthetic passage provides enough context to exercise scrolling in a long transcript.`}));
  source.transcribedText=source.transcriptSegments.map(segment=>segment.text).join(' ');
}
if (mode.has('selected30')) {
  proposal.proposedFollowUpTasks=Array.from({length:30},(_,index)=>({title:`Follow-up action ${index+1}`,description:`Review item ${index+1}`,dueDate:index%2?'2026-12-16':'2026-12-15',priority:'MEDIUM' as const}));
  proposal.proposedUndatedTasks=[];
}
if (mode.has('stress100')) {
  const original=proposal.proposedUndatedTasks!;
  proposal.proposedUndatedTasks=Array.from({length:100},(_,index)=>({...original[index%2],title:`Suggested action ${index+1}`,sourceQuote:`Synthetic stress quote ${index+1}`}));
}
if (mode.has('overlap')) {
  const first=proposal.proposedUndatedTasks![0];
  proposal.proposedUndatedTasks=[first,{...first,title:'Review the progress update',sourceQuote:'progress update'}];
}
if (mode.has('typed-issues')) {
  proposal.reviewIssues=[{id:'coverage-1',kind:'SOURCE_COVERAGE',message:'Check the final part of the recording before approval.',blocking:true},{id:'guidance-1',kind:'TASK_GUIDANCE',message:'Check the responsible person before adding this optional task.',blocking:false,sourceQuote:quotes[0]}];
  proposal.reviewIssueResolutions=[];
}
if (mode.has('typed-task-issue')) {
  proposal.proposedFollowUpTasks=[{title:'Review the progress update',description:`Staff-reviewed source context: ${quotes[0]}`,dueDate:'2026-12-14',priority:'MEDIUM'}];
  proposal.reviewIssues=[{id:'speaker-1',kind:'TASK_UNCERTAINTY',message:'Confirm who owns the selected action.',blocking:true,sourceQuote:quotes[0]}];
  proposal.reviewIssueResolutions=[];
}
if (mode.has('summary-unavailable')) {
  proposal.proposedSummary='';proposal.summaryStatus='UNAVAILABLE';proposal.summaryNotice='Summary unavailable — write one or retry.';
}
if (mode.has('ai-task-draft')) {
  const terse = mode.has('terse-meeting');
  const quote = terse ? 'Next meeting on 10 November' : 'client wants to meetup at 17 December , will bring address proof and proof of income as well';
  source.rawContent = quote;
  source.createdAt = '2026-11-06T08:00:00Z';
  proposal.sourceEvidenceQuotes = [quote];
  proposal.proposedSummary = 'A client meeting was discussed.';
  proposal.proposedUndatedTasks = [{
    title: terse ? 'Prepare for the next client meeting' : 'Arrange meeting about address and income proof',
    description: terse ? 'Prepare for and attend the next meeting noted in the source.' : 'Follow up on the requested client meeting and the planned address and income documents. Confirm the arrangement with the client.',
    sourceQuote: quote, sourceCategory: 'MODEL_TASK', speaker: 'UNKNOWN', draftMethod: 'MODEL',
    extractionMethod: 'MODEL_EXTRACTED', deadlineText: quote, suggestedDueDate: terse ? '2026-11-10' : '2026-12-17',
    clarificationRequired: ['Confirm the action, responsible person and intended date.'],
  }];
}
if (mode.has('task-origin')) {
  const origin = mode.get('task-origin');
  const status = { ready: 'READY', partial: 'PARTIAL', fallback: 'FALLBACK', empty: 'EMPTY', 'rejected-no-tasks': 'FALLBACK' } as const;
  proposal.taskDraftStatus = status[origin as keyof typeof status];
  proposal.proposedUndatedTasks = origin === 'rejected-no-tasks' ? [] : proposal.proposedUndatedTasks!.map((task, index) => ({
    ...task, draftMethod: origin === 'legacy' ? undefined : origin === 'ready' || origin === 'partial' && index === 0 ? 'MODEL' : 'SOURCE',
  }));
}
function Fixture() {
  const [saved, setSaved] = useState(proposal);
  const [decision, setDecision] = useState('none');
  const [decisionCalls, setDecisionCalls] = useState(0);
  const [saveCalls,setSaveCalls] = useState(0);
  const [manualSummary,setManualSummary] = useState('none');
  const [queuedDraft,setQueuedDraft] = useState('none');
  const [sourceReads,setSourceReads] = useState(0);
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
    retryAiSummary:async()=>{
      setSaved({...saved,version:saved.version+2,proposedSummary:'A progress update and a payslip were discussed.',summaryStatus:'READY',summaryNotice:'Check this draft against the source before approving.',summaryRetryable:false,summaryJobId:'fixture-summary-job'});
      return {jobId:'fixture-summary-job'};
    },
    listInteractionSources:async()=>{setSourceReads(count=>count+1);return [source];},
    getInteractionSource:async()=>({...source,version:mode.has('fresh-source')?2:source.version}),
    listApprovedInteractions:async()=>[],
    getEvidenceAccessUrl:async()=>{if(mode.has('audio-error'))throw new Error('Synthetic original unavailable.');return {accessUrl:audioUrl};},
    getClient: async () => ({ version: 1 }),
    queueAiJob: async (clientId: string, sourceId: string, expectedVersion: number, expectedClientVersion: number) => {
      setQueuedDraft(JSON.stringify({clientId,sourceId,expectedVersion,expectedClientVersion}));
      return {jobId:'fixture-new-job'};
    },
    getInteractionJob: async () => mode.has('retry-summary') ? ({jobId:'fixture-summary-job',status:'COMPLETED',progressPercent:100,proposalId:proposal.id}) : ({jobId:'fixture-new-job',status:'RUNNING',progressPercent:10}),
    manualSourceDecision:async (_clientId:string,_sourceId:string,_decision:string,summary:string)=>{setManualSummary(summary);return {status:'APPROVED'};},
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
    {mode.has('ai-task-draft') && <p role="status" aria-label="Fixture saved task fields">{JSON.stringify(saved.proposedFollowUpTasks)}</p>}
    <p role="status" aria-label="Fixture decision">Decision: {decision}; calls: {decisionCalls}</p>
    <p role="status" aria-label="Fixture saves">Saves: {saveCalls}</p>
    <p role="status" aria-label="Fixture manual summary">Manual summary: {manualSummary}</p>
    <p role="status" aria-label="Fixture resolutions">Resolutions: {JSON.stringify(saved.reviewIssueResolutions||[])}</p>
    <p role="status" aria-label="Fixture queued draft">Queued draft: {queuedDraft}</p>
    <p role="status" aria-label="Fixture source reads">{sourceReads}</p>
  </main></ApiContext.Provider>;
}
createRoot(document.getElementById('root')!).render(<Fixture />);
