import { useEffect, useId, useMemo, useRef, useState } from 'react';
import { Check, Plus, X } from 'lucide-react';
import { useApi } from '../../api';
import type { ApiError } from '../../api/types';
import type { AiProposal, InteractionSource } from '../../types';
import { Alert } from '../../components/UI';
import { useDraftGuard } from '../../components/draftGuard';
import { ReviewTranscript, type ReviewAnnotation, type ReviewSelection } from './ReviewTranscript';
import { anchorQuote, clock, selectionAnchor, taskExcerpt, transcriptDocument, type TranscriptAnchor } from './transcriptModel';
import './review-workspace.css';

type Task = AiProposal['proposedFollowUpTasks'][number];
type Editor = Task & {quote:string; confirmed:boolean; index?:number; anchor?:TranscriptAnchor};
type Props = {proposal:AiProposal; source:InteractionSource; onDecisionComplete:(decision:'APPROVE'|'REJECT'|'CLARIFY')=>void; onClose:()=>void};
const signature = (summary:string,tasks:Task[],dismissed:string[]) => JSON.stringify([summary,tasks.map(task=>[task.title,task.description,task.dueDate,task.priority]),[...dismissed].sort()]);
const taskKey = (task:Task) => JSON.stringify([task.title,task.description,task.dueDate,task.priority]);

export function AiProposalReview({proposal,source,onDecisionComplete,onClose}:Props) {
  const api = useApi();
  const [saved,setSaved] = useState(proposal);
  const [summary,setSummary] = useState(proposal.proposedSummary);
  const [tasks,setTasks] = useState(proposal.proposedFollowUpTasks);
  const [dismissed,setDismissed] = useState(proposal.dismissedUndatedTaskQuotes || []);
  const [lastDismissed,setLastDismissed] = useState<string>();
  const [showDismissed,setShowDismissed] = useState(false);
  const [feedback,setFeedback] = useState('');
  const [feedbackError,setFeedbackError] = useState('');
  const feedbackId = useId();
  const [error,setError] = useState('');
  const [busy,setBusy] = useState(false);
  const [uncertain,setUncertain] = useState(false);
  const [editor,setEditor] = useState<Editor|null>(null);
  const [editorError,setEditorError] = useState('');
  const [selection,setSelection] = useState<ReviewSelection|null>(null);
  const [focus,setFocus] = useState<{key:string;serial:number}>();
  const [mobileView,setMobileView] = useState<'transcript'|'tasks'>('transcript');
  const [showFindings,setShowFindings] = useState(false);
  const [editSummary,setEditSummary] = useState(false);
  const [manualAnchors,setManualAnchors] = useState<Record<string,TranscriptAnchor>>({});
  const panel = useRef<HTMLElement>(null);
  const editorRef = useRef<HTMLInputElement>(null);
  const commentsRef = useRef<HTMLTextAreaElement>(null);
  const taskRefs = useRef(new Map<string,HTMLElement>());
  const document = useMemo(()=>transcriptDocument(source),[source]);
  const candidates = saved.proposedUndatedTasks || [];
  const checks = [...new Set(saved.ambiguities || [])];
  const dirty = signature(summary,tasks,dismissed) !== signature(saved.proposedSummary,saved.proposedFollowUpTasks,saved.dismissedUndatedTaskQuotes||[]);
  const stale = saved.sourceVersion !== undefined && saved.sourceVersion !== source.version;
  const decided = !['DRAFT','CLARIFICATION_REQUESTED'].includes(saved.status);
  const locked = busy || uncertain || stale || decided;
  useDraftGuard(dirty || !!editor || !!feedback.trim(),busy);
  useEffect(()=>{
    const previous = window.document.activeElement as HTMLElement|null;
    panel.current?.focus({preventScroll:true});panel.current?.scrollIntoView({block:'start'});
    return ()=>{if(previous?.isConnected)previous.focus({preventScroll:true});};
  },[]);
  useEffect(()=>{if(editor)editorRef.current?.focus();},[!!editor]);
  const selectedQuotes = tasks.map(task=>taskExcerpt(task.description));
  const annotations = useMemo<ReviewAnnotation[]>(()=>[
    ...tasks.flatMap((task,index)=>{const quote=taskExcerpt(task.description);return quote?[{key:`task-${index}`,title:task.title,kind:'selected' as const,anchor:manualAnchors[taskKey(task)]||anchorQuote(document.text,document.blocks,quote)}]:[];}),
    ...candidates.flatMap((draft,index)=>dismissed.includes(draft.sourceQuote)||selectedQuotes.includes(draft.sourceQuote)?[]:[{key:`suggestion-${index}`,title:draft.title,kind:'suggested' as const,anchor:anchorQuote(document.text,document.blocks,draft.sourceQuote)}]),
    ...(showFindings ? (saved.structuredFacts||[]).flatMap((fact,index)=>candidates.some(task=>task.sourceQuote===fact.quote)?[]:[{key:`finding-${index}`,title:fact.category.replaceAll('_',' ').toLowerCase(),kind:'finding' as const,anchor:anchorQuote(document.text,document.blocks,fact.quote)}]) : []),
  ],[tasks,candidates,dismissed,document,showFindings,saved.structuredFacts,manualAnchors]);
  function selectPassage(key:string) {
    setFocus(current=>({key,serial:(current?.serial||0)+1}));
    window.requestAnimationFrame(()=>taskRefs.current.get(key)?.scrollIntoView({block:'nearest'}));
  }
  function beginTask(value?:Partial<Editor>) {
    if(locked)return;
    if(editor&&!window.confirm('Replace the unfinished task draft?'))return;
    const quote=value?.quote??selection?.text??'';
    if(quote.length>3000){setError('Select a shorter passage (up to 3,000 characters).');return;}
    setEditor({title:quote.trim().slice(0,200),description:'',dueDate:'',priority:'MEDIUM',confirmed:false,quote,anchor:value?.quote===undefined&&selection?selectionAnchor(document.blocks,selection.from,selection.to):undefined,...value});
    setEditorError('');setSelection(null);setMobileView('tasks');
  }
  function addTask() {
    if(!editor||locked)return;
    const description=editor.description.trim()+(editor.quote?`\nSource excerpt: ${editor.quote}`:'');
    if(!editor.title.trim()||!/^\d{4}-\d{2}-\d{2}$/.test(editor.dueDate)||!editor.confirmed){setEditorError('Enter a task, choose its due date and confirm your review.');return;}
    if(description.length>4000){setEditorError('Shorten the description or selected excerpt to fit 4,000 characters.');return;}
    if(editor.index===undefined&&tasks.length>=30){setEditorError('A draft supports up to 30 selected tasks.');return;}
    const task:Task={title:editor.title.trim(),description,dueDate:editor.dueDate,priority:editor.priority};
    if(editor.anchor)setManualAnchors(current=>({...current,[taskKey(task)]:editor.anchor!}));
    setTasks(current=>editor.index===undefined?[...current,task]:current.map((value,index)=>index===editor.index?task:value));
    setEditor(null);setEditorError('');setError('');
  }
  function editTask(index:number) {
    const task=tasks[index],quote=taskExcerpt(task.description);
    beginTask({...task,index,quote,anchor:manualAnchors[taskKey(task)],description:quote?task.description.split('\nSource excerpt: ')[0].split('\nAgent reviewed source and confirmed')[0]:task.description,confirmed:false});
  }
  function dismiss(quote:string){setDismissed(current=>[...new Set([...current,quote])]);setLastDismissed(quote);}
  function restore(quote:string){setDismissed(current=>current.filter(value=>value!==quote));setLastDismissed(undefined);}
  async function saveDraft() {
    if(locked||editor||!dirty)return;
    setBusy(true);setError('');
    try {
      const next=await api.updateAiProposal(proposal.clientId,proposal.id,{proposedSummary:summary,proposedFollowUpTasks:tasks,dismissedUndatedTaskQuotes:dismissed},saved.version);
      setSaved(next);setSummary(next.proposedSummary);setTasks(next.proposedFollowUpTasks);setDismissed(next.dismissedUndatedTaskQuotes||[]);
    }catch(failure){const value=failure as Partial<ApiError>;setUncertain(!!value.outcomeUnknown||value.status===409);setError(value.message||'The draft could not be saved. Your changes are still here.');}
    finally{setBusy(false);}
  }
  async function checkSaved(replace=false) {
    if(busy)return;
    if(replace&&!window.confirm('Discard local edits and load the saved draft?'))return;
    setBusy(true);
    try {
      const next=await api.getAiProposal(proposal.clientId,proposal.id);
      if(replace||signature(summary,tasks,dismissed)===signature(next.proposedSummary,next.proposedFollowUpTasks,next.dismissedUndatedTaskQuotes||[])){
        setSaved(next);setSummary(next.proposedSummary);setTasks(next.proposedFollowUpTasks);setDismissed(next.dismissedUndatedTaskQuotes||[]);setUncertain(false);setError('');setEditor(null);
      }else setError('The saved draft differs from your local edits. Your edits are kept; reload the saved draft when ready.');
    }catch(failure){setError((failure as Partial<ApiError>).message||'The saved draft could not be checked.');}
    finally{setBusy(false);}
  }
  async function decide(decision:'APPROVE'|'REJECT'|'CLARIFY') {
    if(locked||dirty||editor)return;
    if((decision==='CLARIFY'||(decision==='APPROVE'&&checks.length>0))&&feedback.trim().length<5){setFeedbackError('Add review comments (at least 5 characters).');setMobileView('tasks');window.requestAnimationFrame(()=>commentsRef.current?.focus());return;}
    setFeedbackError('');
    setBusy(true);setError('');
    try {
      const client=await api.getClient(proposal.clientId);
      await api.reviewAiProposal(proposal.clientId,proposal.id,decision,feedback||undefined,saved.version,client.version);
      onDecisionComplete(decision);
    }catch(failure){const value=failure as Partial<ApiError>;setError(value.message||'The decision was not confirmed.');if(value.outcomeUnknown||value.status===409)setUncertain(true);}
    finally{setBusy(false);}
  }
  function close(){if(!busy&&(!(dirty||editor||feedback.trim())||window.confirm('Discard unsaved review work and close?')))onClose();}
  function sourceLabel(anchor:TranscriptAnchor){return anchor.start!==undefined?`~${clock(anchor.start)}`:anchor.status==='ambiguous'?'Repeated passage':anchor.status==='unmatched'?'Source match unavailable':'Timing unavailable';}
  return <section ref={panel} tabIndex={-1} className="interaction-review-workspace" aria-label="AI proposal review">
    <header className="review-workspace-header"><div><p className="review-eyebrow">Interaction review</p><h3>{source.sourceMetadata.audioFileName||source.title||'Interaction draft'}</h3></div><div className="review-header-actions"><span role="status">{busy?'Saving…':uncertain?'Check saved state':dirty?'Unsaved changes':decided?saved.status.toLowerCase():'Draft saved'}</span><button type="button" className="task-button task-button-primary" disabled={locked||!dirty||!!editor||!summary.trim()} onClick={saveDraft}>Save draft</button><button type="button" className="review-close" aria-label="Close proposal review" disabled={busy} onClick={close}><X size={18}/></button></div></header>
    {error&&<Alert type="error" title="Review needs attention" onDismiss={()=>setError('')}>{error}</Alert>}
    {uncertain&&<div className="review-recovery"><button type="button" disabled={busy} onClick={()=>checkSaved()}>Check saved draft</button><button type="button" disabled={busy} onClick={()=>checkSaved(true)}>Reload saved draft</button></div>}
    {stale&&<p role="alert">This source changed after the draft was prepared. Refresh the source and prepare a current draft before reviewing.</p>}
    <nav className="review-mobile-tabs" aria-label="Review panes"><button type="button" aria-pressed={mobileView==='transcript'} onClick={()=>setMobileView('transcript')}>Transcript</button><button type="button" aria-pressed={mobileView==='tasks'} onClick={()=>setMobileView('tasks')}>Tasks · {tasks.length} selected</button></nav>
    <div className={`review-document review-view-${mobileView}`}>
      <ReviewTranscript source={source} annotations={annotations} focus={focus} onFocus={key=>{selectPassage(key);setMobileView('tasks');}} selection={selection} onSelection={setSelection} onAdd={()=>beginTask()} locked={locked}/>
      <aside className="review-task-pane" aria-label="Task review">
        <header className="review-pane-heading"><h4>Tasks <span>{tasks.length} selected</span></h4><button type="button" aria-label="Add task manually from task pane" disabled={locked} onClick={()=>beginTask({quote:''})}><Plus size={17}/></button></header>
        {editor&&<div className="review-task-editor" aria-label="Task editor">
          <div className="review-pane-heading"><h4>{editor.index===undefined?'Add task':'Edit task'}</h4><button type="button" aria-label="Cancel task editor" disabled={busy} onClick={()=>{setEditor(null);setEditorError('');}}><X size={17}/></button></div>
          {editor.quote&&<blockquote>{editor.quote}</blockquote>}
          <label>Task title<input ref={editorRef} aria-label="Task title" maxLength={200} disabled={locked} value={editor.title} onChange={event=>setEditor({...editor,title:event.target.value})}/></label>
          <label>Description<textarea aria-label="Task description" rows={2} maxLength={4000} disabled={locked} value={editor.description} onChange={event=>setEditor({...editor,description:event.target.value})}/></label>
          <div className="review-task-fields"><label>Due date<input aria-label="Task due date" type="date" required disabled={locked} value={editor.dueDate} onChange={event=>setEditor({...editor,dueDate:event.target.value})}/></label><label>Priority<select aria-label="Task priority" disabled={locked} value={editor.priority} onChange={event=>setEditor({...editor,priority:event.target.value as Task['priority']})}>{['LOW','MEDIUM','HIGH'].map(value=><option key={value} value={value}>{value.toLowerCase()}</option>)}</select></label></div>
          <label className="review-confirmation"><input type="checkbox" disabled={locked} checked={editor.confirmed} onChange={event=>setEditor({...editor,confirmed:event.target.checked})}/>I checked the action, responsible person and date.</label>
          {editorError&&<p role="alert">{editorError}</p>}
          <button type="button" className="task-button task-button-primary" disabled={locked||!editor.title.trim()||!editor.dueDate||!editor.confirmed} onClick={addTask}>{editor.index===undefined?'Add to draft':'Update task'}</button>
        </div>}
        {tasks.map((task,index)=>{
          const annotation=annotations.find(value=>value.key===`task-${index}`);
          return <article key={index} ref={element=>{if(element)taskRefs.current.set(`task-${index}`,element);else taskRefs.current.delete(`task-${index}`);}} className={`review-task-card is-selected ${focus?.key===`task-${index}`?'is-focused':''}`} aria-label={`Selected task ${index+1}`}>
            <div className="review-task-meta"><span><Check size={13}/>Selected</span>{annotation&&<button type="button" onClick={()=>{selectPassage(annotation.key);setMobileView('transcript');}}>{sourceLabel(annotation.anchor)}</button>}</div><strong>{task.title}</strong><p>Due {task.dueDate} · {task.priority.toLowerCase()}</p>
            <div className="review-card-actions"><button type="button" disabled={locked} onClick={()=>editTask(index)}>Edit</button><button type="button" disabled={locked||!!editor} onClick={()=>setTasks(current=>current.filter((_,at)=>at!==index))}>Remove</button></div>
          </article>;
        })}
        {candidates.map((draft,index)=>{
          if(selectedQuotes.includes(draft.sourceQuote))return null;
          const hidden=dismissed.includes(draft.sourceQuote);if(hidden&&!showDismissed)return null;
          const annotation=annotations.find(value=>value.key===`suggestion-${index}`);
          return <article key={`${index}-${draft.sourceQuote}`} ref={element=>{if(element)taskRefs.current.set(`suggestion-${index}`,element);else taskRefs.current.delete(`suggestion-${index}`);}} className={`review-task-card ${hidden?'is-dismissed':''} ${focus?.key===`suggestion-${index}`?'is-focused':''}`} aria-label={`Suggested task ${index+1}`}>
            <div className="review-task-meta"><span>{hidden?'Dismissed':'Suggested'}</span>{annotation&&<button type="button" onClick={()=>{selectPassage(annotation.key);setMobileView('transcript');}}>{sourceLabel(annotation.anchor)}</button>}</div><strong>{draft.title}</strong>{draft.suggestedDueDate&&<p>Suggested date: {draft.suggestedDueDate}</p>}
            <details><summary>Source &amp; checks</summary><blockquote>{draft.sourceQuote}</blockquote><ul>{[...new Set(draft.clarificationRequired)].map((reason,at)=><li key={at}>{reason}</li>)}</ul>{draft.dateProvenance&&<p>Date source: {draft.dateProvenance.sourceText}{draft.dateProvenance.yearSource!=='EXPLICIT_IN_QUOTE'?' · Check the inferred year.':''}</p>}{draft.dateClarificationReason&&<p>{draft.dateClarificationReason}</p>}</details>
            <div className="review-card-actions">{hidden?<button type="button" disabled={locked} onClick={()=>restore(draft.sourceQuote)}>Restore</button>:<><button type="button" className="review-task-add" disabled={locked} onClick={()=>beginTask({quote:draft.sourceQuote,title:draft.title,description:draft.description===draft.sourceQuote?'':draft.description,dueDate:draft.suggestedDueDate||''})}>Add task</button><button type="button" disabled={locked} onClick={()=>dismiss(draft.sourceQuote)}>Dismiss</button></>}</div>
          </article>;
        })}
        {!tasks.length&&!candidates.length&&<p className="review-subtle">No tasks detected. You can add one manually or approve the summary on its own.</p>}
        {!!dismissed.length&&<button type="button" className="review-history-toggle" aria-expanded={showDismissed} onClick={()=>setShowDismissed(value=>!value)}>{showDismissed?'Hide dismissed':'Dismissed'} ({dismissed.length})</button>}
        {lastDismissed&&<div role="status" className="review-undo">Suggestion dismissed <button type="button" disabled={locked} onClick={()=>restore(lastDismissed)}>Undo</button></div>}
        <details className="review-summary" open={editSummary||undefined}><summary>Summary</summary><button type="button" disabled={locked} onClick={()=>setEditSummary(value=>!value)}>{editSummary?'Done editing':'Edit summary'}</button>{editSummary?<textarea aria-label="Proposed relationship summary" rows={5} maxLength={8000} disabled={locked} value={summary} onChange={event=>setSummary(event.target.value)}/>:<p>{summary}</p>}</details>
        {!!saved.structuredFacts?.length&&<details className="review-findings" onToggle={event=>setShowFindings(event.currentTarget.open)}><summary>Other findings</summary>{saved.structuredFacts.filter(fact=>!candidates.some(task=>task.sourceQuote===fact.quote)).map((fact,index)=><p key={index}><span>{fact.category.replaceAll('_',' ').toLowerCase()}</span>{fact.quote}</p>)}</details>}
        {!!checks.length&&<details className="review-checks"><summary>Review checks ({checks.length})</summary><ul>{checks.map((check,index)=><li key={index}>{check}</li>)}</ul></details>}
        {saved.coverageNotice&&<p className="review-subtle">{saved.coverageNotice}</p>}
        <div className="review-comments"><label htmlFor={feedbackId}>Review comments{checks.length?' · required for approval':''}</label><textarea id={feedbackId} ref={commentsRef} aria-label="Review comments" aria-invalid={!!feedbackError} aria-describedby={feedbackError?`${feedbackId}-error`:undefined} rows={2} maxLength={4000} disabled={locked} value={feedback} onChange={event=>{setFeedback(event.target.value);if(event.target.value.trim().length>=5)setFeedbackError('');}}/>{feedbackError&&<p id={`${feedbackId}-error`} className="review-field-error" role="alert">{feedbackError}</p>}</div>
        <p className="review-subtle">{editor?'Finish or cancel the task editor first.':dirty?'Save the draft before recording a decision.':'Approval saves the summary and selected tasks.'} Comments are recorded with the decision.</p>
        <div className="review-decisions"><button type="button" className="task-button task-button-primary" disabled={locked||dirty||!!editor} onClick={()=>decide('APPROVE')}>Approve summary{tasks.length?` & ${tasks.length} task${tasks.length===1?'':'s'}`:''}</button><button type="button" disabled={locked||dirty||!!editor} onClick={()=>decide('CLARIFY')}>Request changes</button><button type="button" disabled={locked||dirty||!!editor} onClick={()=>decide('REJECT')}>Reject</button></div>
      </aside>
    </div>
  </section>;
}
