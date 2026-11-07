import { useState } from 'react';
import { createRoot } from 'react-dom/client';
import { ApiContext } from '../../src/api';
import type { ApiClient } from '../../src/api/types';
import type { InteractionSource } from '../../src/types';
import { InteractionsTab } from '../../src/features/interactions/InteractionsTab';
import '../../src/index.css';
import '../../src/design-system.css';

const source = (id: string, title: string, extra: Partial<InteractionSource> = {}): InteractionSource => ({
  id, clientId:'client-email', channel:'EMAIL', title, rawContent:'Please review the account statement before our next meeting.',
  sourceMetadata:{timestamp:'2026-11-07T00:00:00Z'}, aiStatus:'NONE', version:1, ...extra,
});
const initial = [source('received','Statement follow-up',{captureOrigin:'RECEIVED_EMAIL',attachmentIds:[],
  attachmentNotice:'Some attachments were not accepted; ask the client to use a supported format or direct upload.',
  attachmentRefusals:[{fileName:'statement.docx',code:'UNSUPPORTED_FORMAT'}]}),
  source('manual','Staff email note',{captureOrigin:'STAFF_ENTERED'}),source('legacy','Older email'),
  source('failed','Statement processing failed',{captureOrigin:'RECEIVED_EMAIL',aiStatus:'FAILED'}),
  source('partial','Documents received',{captureOrigin:'RECEIVED_EMAIL',attachmentIds:['document-1'],attachmentRefusals:[{fileName:'bad.pdf',code:'INVALID_BYTES'}]})];

function Fixture() {
  const [serverSources, setServerSources] = useState(initial);
  const [aiCalls, setAiCalls] = useState(0);
  const [saves, setSaves] = useState(0);
  const api = {
    listInteractionSources:async()=>[...serverSources],listApprovedInteractions:async()=>[],
    getClient:async()=>({version:1}),queueAiJob:async()=>{setAiCalls(count=>count+1);return {jobId:'never-auto'};},
    createInteractionSource:async()=>{setSaves(count=>count+1);return source('saved','New staff note');},
  } as unknown as ApiClient;
  return <ApiContext.Provider value={api}><main style={{maxWidth:1120,margin:'auto',padding:16}}>
    <button type="button" onClick={()=>setServerSources(current=>[...current,source('later','Newly received request',{captureOrigin:'RECEIVED_EMAIL'})])}>Deliver another email</button>
    <p role="status" aria-label="Fixture email actions">AI calls: {aiCalls}; note saves: {saves}</p>
    <InteractionsTab clientId="client-email" clientName="Aisha Rahman" emailIntake={new URLSearchParams(location.search).has('disabled')?{enabled:false}:{enabled:true,address:'crm@inbox.example.test'}} />
  </main></ApiContext.Provider>;
}
createRoot(document.getElementById('root')!).render(<Fixture />);
