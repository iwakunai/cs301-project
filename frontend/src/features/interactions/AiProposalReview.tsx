import { useEffect, useId, useMemo, useRef, useState } from 'react';
import { Check, ChevronDown, Plus, Search, X } from 'lucide-react';
import { useApi } from '../../api';
import type { ApiError } from '../../api/types';
import type { AiProposal, InteractionSource } from '../../types';
import { Alert, Modal } from '../../components/UI';
import { useDraftGuard } from '../../components/draftGuard';
import { ReviewTranscript, type ReviewAnnotation, type ReviewSelection } from './ReviewTranscript';
import { anchorQuote, clock, selectionAnchor, taskExcerpt, transcriptDocument, type TranscriptAnchor } from './transcriptModel';
import './review-workspace.css';

type Task = AiProposal['proposedFollowUpTasks'][number];
type LocalTask = Task & { localId: string };
type Resolution = NonNullable<AiProposal['reviewIssueResolutions']>[number];
type Candidate = NonNullable<AiProposal['proposedUndatedTasks']>[number];
type Editor = Task & { quote: string; confirmed: boolean; localId?: string; anchor?: TranscriptAnchor };
type Decision = 'APPROVE' | 'REJECT' | 'CLARIFY';
type Props = { proposal: AiProposal; source: InteractionSource; onDecisionComplete: (decision: Decision) => void; onClose: () => void };
type Row = { key: string; index: number; title: string; description: string; quote: string; date?: string | null; kind: 'selected' | 'suggested'; dismissed?: boolean; task?: LocalTask; candidate?: Candidate };
const wireTask = ({ title, description, dueDate, priority }: Task): Task => ({ title, description, dueDate, priority });
const taskKey = (task: Task) => JSON.stringify(wireTask(task));
const signature = (summary: string, tasks: Task[], dismissed: string[], resolutions: Resolution[]) => JSON.stringify([summary, tasks.map(wireTask), [...dismissed].sort(), [...resolutions].sort((a, b) => a.issueId.localeCompare(b.issueId))]);

export function AiProposalReview({ proposal, source, onDecisionComplete, onClose }: Props) {
  const api = useApi();
  const [saved, setSaved] = useState(proposal);
  const [summary, setSummary] = useState(proposal.proposedSummary || '');
  const sequence = useRef(proposal.proposedFollowUpTasks.length);
  const [tasks, setTasks] = useState<LocalTask[]>(() => proposal.proposedFollowUpTasks.map((task, index) => ({ ...task, localId: `task-${index}` })));
  const [dismissed, setDismissed] = useState(proposal.dismissedUndatedTaskQuotes || []);
  const [resolutions, setResolutions] = useState<Resolution[]>(proposal.reviewIssueResolutions || []);
  const [lastDismissed, setLastDismissed] = useState<string>();
  const [showDismissed, setShowDismissed] = useState(false);
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState<'all' | 'selected' | 'suggested'>('all');
  const [expanded, setExpanded] = useState<string>();
  const [revealNotice, setRevealNotice] = useState('');
  const [feedback, setFeedback] = useState('');
  const [feedbackError, setFeedbackError] = useState('');
  const feedbackId = useId();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [activeAction, setActiveAction] = useState<'SAVE' | 'APPROVE' | 'REJECT' | 'RETRY' | null>(null);
  const [summaryJobId, setSummaryJobId] = useState(proposal.summaryJobId);
  const [summaryCheck, setSummaryCheck] = useState(0);
  const [uncertain, setUncertain] = useState(false);
  const [editor, setEditor] = useState<Editor | null>(null);
  const [editorError, setEditorError] = useState('');
  const [selection, setSelection] = useState<ReviewSelection | null>(null);
  const [focus, setFocus] = useState<{ key: string; serial: number }>();
  const [mobileView, setMobileView] = useState<'transcript' | 'tasks'>('transcript');
  const [showFindings, setShowFindings] = useState(false);
  const [reviewOpen, setReviewOpen] = useState(false);
  const [decisionMode, setDecisionMode] = useState<'APPROVE' | 'REJECT'>('APPROVE');
  const [rejectionNote, setRejectionNote] = useState('');
  const [editSummary, setEditSummary] = useState(!proposal.proposedSummary?.trim());
  const [manualAnchors, setManualAnchors] = useState<Record<string, TranscriptAnchor>>({});
  const panel = useRef<HTMLElement>(null);
  const editorRef = useRef<HTMLInputElement>(null);
  const commentsRef = useRef<HTMLTextAreaElement>(null);
  const taskList = useRef<HTMLDivElement>(null);
  const taskRefs = useRef(new Map<string, HTMLElement>());
  const moreActions = useRef<HTMLElement>(null);
  const cancelRejection = useRef<HTMLButtonElement>(null);
  const document = useMemo(() => transcriptDocument(source), [source]);
  const candidates = saved.proposedUndatedTasks || [];
  const taskDraftNotice = saved.taskDraftStatus && ({
    READY: 'AI task drafts ready. Review before adding.',
    PARTIAL: 'Some AI drafts couldn’t be used. Check each suggestion.',
    FALLBACK: candidates.length ? 'AI task drafts couldn’t be used. Review the source suggestions.' : 'AI task drafts couldn’t be used. Add a task manually.',
    EMPTY: 'No AI-written tasks available. Check the source for follow-ups.',
  } as const)[saved.taskDraftStatus];
  const legacyChecks = saved.reviewIssues === undefined ? [...new Set(saved.ambiguities || [])] : [];
  const selectedQuotes = tasks.map(task => taskExcerpt(task.description));
  const issues = (saved.reviewIssues || []).filter(issue => issue.blocking && (issue.kind !== 'TASK_UNCERTAINTY' || !!issue.sourceQuote && tasks.some(task => task.description.includes(issue.sourceQuote!))));
  const unresolved = issues.filter(issue => !resolutions.some(value => value.issueId === issue.id && value.note.trim().length >= 5));
  const dirty = signature(summary, tasks, dismissed, resolutions) !== signature(saved.proposedSummary || '', saved.proposedFollowUpTasks, saved.dismissedUndatedTaskQuotes || [], saved.reviewIssueResolutions || []);
  const invalidDraft = (summary !== (saved.proposedSummary || '') && !summary.trim()) || resolutions.some(value => value.note.trim().length < 5);
  const stale = saved.sourceVersion !== undefined && saved.sourceVersion !== source.version;
  const decided = !['DRAFT', 'CLARIFICATION_REQUESTED'].includes(saved.status);
  const locked = busy || uncertain || stale || decided;
  const needsFeedback = legacyChecks.length > 0;
  const feedbackLabel = needsFeedback ? 'How did you resolve the flagged items?' : 'Approval note (optional)';
  useDraftGuard(dirty || !!editor || !!feedback.trim() || !!rejectionNote.trim(), busy);
  useEffect(() => {
    const previous = window.document.activeElement as HTMLElement | null;
    panel.current?.focus({ preventScroll: true }); panel.current?.scrollIntoView({ block: 'start' });
    return () => { if (previous?.isConnected) previous.focus({ preventScroll: true }); };
  }, []);
  useEffect(() => { if (editor) { taskList.current?.scrollTo({ top: 0 }); editorRef.current?.focus({ preventScroll: true }); } }, [!!editor]);
  useEffect(() => {
    if (!summaryJobId) return;
    let cancelled = false, checks = 0, checking = false;
    setBusy(true); setActiveAction('RETRY');
    const timer = window.setInterval(async () => {
      if (checking || cancelled) return;
      checking = true;
      try {
        if (++checks > 225) throw new Error('Processing continues on the server. Check the saved draft later.');
        const job = await api.getInteractionJob(proposal.clientId, summaryJobId);
        if (cancelled) return;
        if (job.status === 'COMPLETED' || job.status === 'FAILED') {
          window.clearInterval(timer);
          const next = await api.getAiProposal(proposal.clientId, proposal.id);
          if (cancelled) return;
          adopt(next); setEditSummary(!next.proposedSummary?.trim()); setSummaryJobId(undefined);
          if (job.status === 'FAILED') setError('Summary processing did not finish. Your saved tasks are unchanged. Write a summary or retry.');
          setBusy(false); setActiveAction(null);
        }
      } catch (failure) {
        if (cancelled) return;
        window.clearInterval(timer); setError((failure as Error).message || 'The saved result could not be checked.');
        setUncertain(true); setBusy(false); setActiveAction(null);
      } finally { checking = false; }
    }, 1000);
    return () => { cancelled = true; window.clearInterval(timer); };
  }, [summaryJobId, summaryCheck]);

  const annotations = useMemo<ReviewAnnotation[]>(() => [
    ...tasks.flatMap(task => { const quote = taskExcerpt(task.description); return quote ? [{ key: task.localId, title: task.title, kind: 'selected' as const, anchor: manualAnchors[task.localId] || anchorQuote(document.text, document.blocks, quote) }] : []; }),
    ...candidates.flatMap((draft, index) => dismissed.includes(draft.sourceQuote) || selectedQuotes.includes(draft.sourceQuote) ? [] : [{ key: `suggestion-${index}`, title: draft.title, kind: 'suggested' as const, anchor: anchorQuote(document.text, document.blocks, draft.sourceQuote) }]),
    ...(showFindings ? (saved.structuredFacts || []).flatMap((fact, index) => candidates.some(task => task.sourceQuote === fact.quote) ? [] : [{ key: `finding-${index}`, title: fact.category.replaceAll('_', ' ').toLowerCase(), kind: 'finding' as const, anchor: anchorQuote(document.text, document.blocks, fact.quote) }]) : []),
  ], [tasks, candidates, dismissed, document, showFindings, saved.structuredFacts, manualAnchors]);

  function scrollToTask(key: string) {
    window.requestAnimationFrame(() => {
      const container = taskList.current, row = taskRefs.current.get(key);
      if (!container || !row) return;
      const outer = container.getBoundingClientRect(), inner = row.getBoundingClientRect();
      if (inner.top < outer.top) container.scrollTop += inner.top - outer.top;
      else if (inner.bottom > outer.bottom) container.scrollTop += Math.min(inner.top - outer.top, inner.bottom - outer.bottom);
      row.querySelector<HTMLButtonElement>('.review-task-expand')?.focus({ preventScroll: true });
    });
  }
  function selectPassage(key: string, target: 'tasks' | 'transcript' = 'tasks') {
    if (search || filter !== 'all') { setSearch(''); setFilter('all'); setRevealNotice('Filters cleared to show the linked task.'); }
    setExpanded(key); setMobileView(target); setFocus(current => ({ key, serial: (current?.serial || 0) + 1 }));
    if (target === 'tasks') scrollToTask(key);
  }
  function beginTask(value?: Partial<Editor>) {
    if (locked) return;
    if (editor && !window.confirm('Replace the unfinished task draft?')) return;
    const quote = value?.quote ?? selection?.text ?? '';
    if (quote.length > 3000) { setError('Select a shorter passage (up to 3,000 characters).'); return; }
    setEditor({ title: quote.trim().slice(0, 200), description: '', dueDate: '', priority: 'MEDIUM', confirmed: false, quote, anchor: value?.quote === undefined && selection ? selectionAnchor(document.blocks, selection.from, selection.to) : undefined, ...value });
    setEditorError(''); setSelection(null); setMobileView('tasks');
  }
  function addTask() {
    if (!editor || locked) return;
    const description = [editor.description.trim(), editor.quote ? `Source excerpt: ${editor.quote}` : ''].filter(Boolean).join('\n');
    if (!editor.title.trim() || !/^\d{4}-\d{2}-\d{2}$/.test(editor.dueDate) || !editor.confirmed) { setEditorError('Enter a task, choose its due date and confirm your review.'); return; }
    if (description.length > 4000) { setEditorError('Shorten the description or selected excerpt to fit 4,000 characters.'); return; }
    if (!editor.localId && tasks.length >= 30) { setEditorError('A draft supports up to 30 selected tasks.'); return; }
    const localId = editor.localId || `task-${sequence.current++}`;
    const task: LocalTask = { title: editor.title.trim(), description, dueDate: editor.dueDate, priority: editor.priority, localId };
    if (editor.anchor) setManualAnchors(current => ({ ...current, [localId]: editor.anchor! }));
    setTasks(current => editor.localId ? current.map(value => value.localId === localId ? task : value) : [...current, task]);
    setEditor(null); setEditorError(''); setError(''); setExpanded(localId); setSearch(''); setFilter('all'); scrollToTask(localId);
  }
  function editTask(task: LocalTask) {
    const quote = taskExcerpt(task.description);
    beginTask({ ...task, quote, anchor: manualAnchors[task.localId], description: quote ? task.description.startsWith('Source excerpt: ') ? '' : task.description.split('\nSource excerpt: ')[0].split('\nAgent reviewed source and confirmed')[0] : task.description, confirmed: false });
  }
  function dismiss(quote: string) { setDismissed(current => [...new Set([...current, quote])]); setLastDismissed(quote); }
  function restore(quote: string) { setDismissed(current => current.filter(value => value !== quote)); setLastDismissed(undefined); setShowDismissed(false); setSearch(''); setFilter('all'); }
  function adopt(next: AiProposal) {
    const unused = [...tasks];
    setTasks(next.proposedFollowUpTasks.map(task => { const at = unused.findIndex(old => taskKey(old) === taskKey(task)); const old = at >= 0 ? unused.splice(at, 1)[0] : undefined; return { ...task, localId: old?.localId || `task-${sequence.current++}` }; }));
    setSaved(next); setSummary(next.proposedSummary || ''); setDismissed(next.dismissedUndatedTaskQuotes || []); setResolutions(next.reviewIssueResolutions || []); setFeedbackError('');
  }
  async function saveDraft() {
    if (locked || editor || !dirty || invalidDraft) return;
    setBusy(true); setActiveAction('SAVE'); setError('');
    try {
      const next = await api.updateAiProposal(proposal.clientId, proposal.id, {
        ...(summary !== (saved.proposedSummary || '') ? { proposedSummary: summary.trim() } : {}), proposedFollowUpTasks: tasks.map(wireTask), dismissedUndatedTaskQuotes: dismissed,
        ...(saved.reviewIssues !== undefined ? { reviewIssueResolutions: resolutions.map(value => ({ ...value, note: value.note.trim() })) } : {}),
      }, saved.version);
      adopt(next);
    } catch (failure) { const value = failure as Partial<ApiError>; setUncertain(!!value.outcomeUnknown || value.status === 409); setError(value.message || 'The draft could not be saved. Your changes are still here.'); }
    finally { setBusy(false); setActiveAction(null); }
  }
  async function retrySummary() {
    if (locked || dirty || editor || summary.trim()) return;
    setBusy(true); setActiveAction('RETRY'); setError('');
    try {
      const client = await api.getClient(proposal.clientId);
      const accepted = await api.retryAiSummary(proposal.clientId, proposal.id, saved.version, client.version);
      setSummaryJobId(accepted.jobId);
    } catch (failure) {
      const value = failure as Partial<ApiError>;
      setUncertain(!!value.outcomeUnknown || value.status === 409);
      setError(value.message || 'The retry could not be confirmed. Check the saved draft before trying again.');
      setBusy(false); setActiveAction(null);
    }
  }
  async function checkSaved(replace = false) {
    if (busy) return;
    if (replace && !window.confirm('Discard local edits and load the saved draft?')) return;
    setBusy(true);
    try {
      const next = await api.getAiProposal(proposal.clientId, proposal.id);
      if (replace || signature(summary, tasks, dismissed, resolutions) === signature(next.proposedSummary || '', next.proposedFollowUpTasks, next.dismissedUndatedTaskQuotes || [], next.reviewIssueResolutions || [])) { adopt(next); setSummaryJobId(next.summaryJobId); setSummaryCheck(value => value + 1); setUncertain(false); setError(''); setEditor(null); }
      else setError('The saved draft differs from your local edits. Your edits are kept; reload the saved draft when ready.');
    } catch (failure) { setError((failure as Partial<ApiError>).message || 'The saved draft could not be checked.'); }
    finally { setBusy(false); }
  }
  async function decide(decision: 'APPROVE' | 'REJECT') {
    if (locked || dirty || editor) return;
    if (decision === 'APPROVE' && (!summary.trim() || unresolved.length)) { setFeedbackError(!summary.trim() ? 'Write a summary before approval.' : 'Explain how you resolved or excluded each flagged item, then save the draft.'); return; }
    if (decision === 'APPROVE' && needsFeedback && feedback.trim().length < 5) { setFeedbackError('Explain what you checked, corrected or excluded (at least 5 characters).'); window.requestAnimationFrame(() => commentsRef.current?.focus()); return; }
    setFeedbackError(''); setBusy(true); setActiveAction(decision); setError('');
    try { const client = await api.getClient(proposal.clientId); await api.reviewAiProposal(proposal.clientId, proposal.id, decision, (decision === 'REJECT' ? rejectionNote : feedback).trim() || undefined, saved.version, client.version); onDecisionComplete(decision); }
    catch (failure) { const value = failure as Partial<ApiError>; setError(value.message || 'The decision was not confirmed.'); if (value.outcomeUnknown || value.status === 409) setUncertain(true); }
    finally { setBusy(false); setActiveAction(null); }
  }
  function close() { if (!busy && (!(dirty || editor || feedback.trim() || rejectionNote.trim()) || window.confirm('Discard unsaved review work and close?'))) onClose(); }
  function backToReview() { setDecisionMode('APPROVE'); window.requestAnimationFrame(() => moreActions.current?.focus()); }
  function confirmRejection() { setDecisionMode('REJECT'); setError(''); window.requestAnimationFrame(() => cancelRejection.current?.focus()); }
  function sourceLabel(anchor: TranscriptAnchor) { return anchor.start !== undefined ? `~${clock(anchor.start)}` : anchor.status === 'ambiguous' ? 'Repeated passage' : anchor.status === 'unmatched' ? 'Source match unavailable' : 'Timing unavailable'; }
  const rows: Row[] = [
    ...tasks.map((task, index) => ({ key: task.localId, index, title: task.title, description: task.description, quote: taskExcerpt(task.description), date: task.dueDate, kind: 'selected' as const, task })),
    ...candidates.flatMap((candidate, index) => selectedQuotes.includes(candidate.sourceQuote) ? [] : [{ key: `suggestion-${index}`, index, title: candidate.title, description: candidate.description, quote: candidate.sourceQuote, date: candidate.suggestedDueDate, kind: 'suggested' as const, dismissed: dismissed.includes(candidate.sourceQuote), candidate }]),
  ];
  const visibleRows = rows.filter(row => (!row.dismissed || showDismissed) && (filter === 'all' || row.kind === filter) && `${row.title} ${row.description} ${row.quote} ${row.date || ''}`.toLowerCase().includes(search.trim().toLowerCase()));
  const decisionLabel = `Approve summary${tasks.length ? ` & ${tasks.length} task${tasks.length === 1 ? '' : 's'}` : ''}`;
  const saveHelp = activeAction === 'RETRY' ? 'Preparing the summary. Saved task choices are kept.' : editor ? 'Finish or cancel the task edit first.' : invalidDraft ? 'Enter a summary and complete any resolution notes you started.' : dirty ? 'Save your changes before approving.' : 'Draft saved. Approval is a separate step.';
  const reviewErrors = <>{error && <Alert type="error" title="Review needs attention" onDismiss={() => setError('')}>{error}</Alert>}{uncertain && <div className="review-recovery"><button type="button" disabled={busy} onClick={() => checkSaved()}>Check saved draft</button><button type="button" disabled={busy} onClick={() => checkSaved(true)}>Reload saved draft</button></div>}</>;

  return <section ref={panel} tabIndex={-1} className="interaction-review-workspace" aria-label="AI proposal review">
    <header className="review-workspace-header"><div><p className="review-eyebrow">Interaction review</p><h3>{source.sourceMetadata.audioFileName || source.title || 'Interaction draft'}</h3></div><div className="review-header-actions"><span role="status">{busy ? activeAction === 'APPROVE' ? 'Approving...' : activeAction === 'REJECT' ? 'Rejecting...' : activeAction === 'SAVE' ? 'Saving...' : 'Checking...' : uncertain ? 'Check saved state' : dirty ? 'Unsaved changes' : decided ? saved.status.toLowerCase() : 'Draft saved'}</span>{!reviewOpen && <button type="button" className="task-button task-button-primary" disabled={locked || !dirty || !!editor || invalidDraft} onClick={saveDraft}>{activeAction === 'SAVE' ? 'Saving...' : 'Save draft'}</button>}<button type="button" className="review-close" aria-label="Close proposal review" disabled={busy} onClick={close}><X size={18} /></button></div></header>
    {!reviewOpen && reviewErrors}
    {stale && <p role="alert">This source changed after the draft was prepared. Refresh the source and prepare a current draft before reviewing.</p>}
    <nav className="review-mobile-tabs" aria-label="Review panes"><button type="button" aria-pressed={mobileView === 'transcript'} onClick={() => setMobileView('transcript')}>Transcript</button><button type="button" aria-pressed={mobileView === 'tasks'} onClick={() => setMobileView('tasks')}>Tasks · {tasks.length} selected</button></nav>
    <div className={`review-document review-view-${mobileView}`}>
      <ReviewTranscript source={source} annotations={annotations} focus={focus} onFocus={key => selectPassage(key)} selection={selection} onSelection={setSelection} onAdd={() => beginTask()} locked={locked} editing={!!editor || reviewOpen} />
      <aside className="review-task-pane" aria-label="Task review">
        <header className="review-pane-heading"><h4>Tasks <span>{tasks.length} selected</span></h4><button type="button" aria-label="Add task manually from task pane" disabled={locked || tasks.length >= 30} onClick={() => beginTask({ quote: '' })}><Plus size={17} /></button></header>
        <div className="review-task-toolbar"><label className="review-task-search"><Search size={16} aria-hidden="true" /><input aria-label="Search tasks" placeholder="Search tasks" value={search} onChange={event => { setSearch(event.target.value); setRevealNotice(''); }} /></label><div className="review-task-filters" aria-label="Filter review tasks">{(['all', 'selected', 'suggested'] as const).map(value => <button key={value} type="button" aria-pressed={filter === value} onClick={() => { setFilter(value); setRevealNotice(''); }}>{value[0].toUpperCase() + value.slice(1)}</button>)}</div><p role="status" className="review-results">{visibleRows.length} shown · {tasks.length}/30 selected</p></div>
        {taskDraftNotice && <p className="review-task-notice" role="status" aria-label="Task drafting status">{taskDraftNotice}</p>}
        {revealNotice && <p className="review-subtle" role="status">{revealNotice}</p>}
        <div ref={taskList} className="review-task-list" tabIndex={0} aria-label="Review task list">
          {editor && <div className="review-task-editor" aria-label="Task editor"><div className="review-pane-heading"><h4>{editor.localId ? 'Edit task' : 'Add task'}</h4><button type="button" aria-label="Cancel task editor" disabled={busy} onClick={() => { const key = editor.localId; setEditor(null); setEditorError(''); if (key) scrollToTask(key); }}><X size={17} /></button></div>
            {editor.quote && <blockquote>{editor.quote}</blockquote>}
            <label>Task title<input ref={editorRef} aria-label="Task title" maxLength={200} disabled={locked} value={editor.title} onChange={event => setEditor({ ...editor, title: event.target.value })} /></label>
            <label>Description<textarea aria-label="Task description" rows={2} maxLength={4000} disabled={locked} value={editor.description} onChange={event => setEditor({ ...editor, description: event.target.value })} /></label>
            <div className="review-task-fields"><label>Due date<input aria-label="Task due date" type="date" required disabled={locked} value={editor.dueDate} onChange={event => setEditor({ ...editor, dueDate: event.target.value })} /></label><label>Priority<select aria-label="Task priority" disabled={locked} value={editor.priority} onChange={event => setEditor({ ...editor, priority: event.target.value as Task['priority'] })}>{['LOW', 'MEDIUM', 'HIGH'].map(value => <option key={value} value={value}>{value.toLowerCase()}</option>)}</select></label></div>
            <label className="review-confirmation"><input type="checkbox" disabled={locked} checked={editor.confirmed} onChange={event => setEditor({ ...editor, confirmed: event.target.checked })} />I checked the action, responsible person and date.</label>
            {editorError && <p role="alert">{editorError}</p>}<button type="button" className="task-button task-button-primary" disabled={locked || !editor.title.trim() || !editor.dueDate || !editor.confirmed} onClick={addTask}>{editor.localId ? 'Update task' : 'Add to draft'}</button>
          </div>}
          {visibleRows.map(row => { const annotation = annotations.find(value => value.key === row.key); const open = expanded === row.key; return <article key={row.key} ref={element => { if (element) taskRefs.current.set(row.key, element); else taskRefs.current.delete(row.key); }} className={`review-task-card ${row.kind === 'selected' ? 'is-selected' : ''} ${row.dismissed ? 'is-dismissed' : ''} ${focus?.key === row.key ? 'is-focused' : ''}`} aria-label={`${row.kind === 'selected' ? 'Selected' : 'Suggested'} task ${row.index + 1}`}>
            <div className="review-task-meta"><span>{row.kind === 'selected' && <Check size={13} />}{row.dismissed ? 'Dismissed' : row.kind === 'selected' ? 'Selected' : row.candidate?.draftMethod === 'MODEL' ? 'AI drafted' : row.candidate?.draftMethod === 'SOURCE' ? 'From source' : 'Suggested'}</span>{annotation && <button type="button" aria-label={`Show source: ${sourceLabel(annotation.anchor)}`} onClick={() => selectPassage(row.key, 'transcript')}>{sourceLabel(annotation.anchor)}</button>}</div>
            <button type="button" className="review-task-expand" aria-label={`${open ? 'Collapse' : 'Expand'} task: ${row.title}`} aria-expanded={open} aria-controls={open ? `details-${row.key}` : undefined} onClick={() => setExpanded(open ? undefined : row.key)}><strong>{row.title}</strong><ChevronDown size={16} aria-hidden="true" /></button>
            <p className="review-task-date">{row.date ? `${row.kind === 'selected' ? 'Due' : 'Suggested date:'} ${row.date}` : 'Choose a date when adding'}{row.task ? ` · ${row.task.priority.toLowerCase()}` : ''}</p>
            {open && <div id={`details-${row.key}`} className="review-task-details">{row.task ? <>{row.task.description && <p>{row.task.description.split('\nSource excerpt: ')[0]}</p>}{row.quote && <blockquote>{row.quote}</blockquote>}<div className="review-card-actions"><button type="button" disabled={locked} onClick={() => editTask(row.task!)}>Edit</button><button type="button" disabled={locked || !!editor} onClick={() => { setTasks(current => current.filter(task => task.localId !== row.key)); setExpanded(undefined); }}>Remove</button></div></> : <>
              <details><summary>Source &amp; checks</summary><blockquote>{row.quote}</blockquote><ul>{[...new Set(row.candidate!.clarificationRequired)].map((reason, index) => <li key={index}>{reason}</li>)}</ul>{row.candidate!.dateProvenance && <p>Date source: {row.candidate!.dateProvenance.sourceText}{row.candidate!.dateProvenance.yearSource !== 'EXPLICIT_IN_QUOTE' ? ' · Check the inferred year.' : ''}</p>}{row.candidate!.dateClarificationReason && <p>{row.candidate!.dateClarificationReason}</p>}</details>
              <div className="review-card-actions">{row.dismissed ? <button type="button" disabled={locked} onClick={() => restore(row.quote)}>Restore</button> : <><button type="button" className="review-task-add" disabled={locked || tasks.length >= 30} onClick={() => beginTask({ quote: row.quote, title: row.title, description: row.description === row.quote ? '' : row.description, dueDate: row.date || '' })}>Add task</button><button type="button" disabled={locked || !!editor} onClick={() => dismiss(row.quote)}>Dismiss</button></>}</div>
            </>}</div>}
          </article>; })}
          {!visibleRows.length && <p className="review-subtle">{search || filter !== 'all' ? 'No tasks match. Change your search or filter.' : 'No tasks to review. Add one manually or approve the summary on its own.'}</p>}
        </div>
        <div className="review-task-bottom">{!!dismissed.length && <button type="button" className="review-history-toggle" aria-expanded={showDismissed} onClick={() => setShowDismissed(value => !value)}>{showDismissed ? 'Hide dismissed' : 'Dismissed'} ({dismissed.length})</button>}{lastDismissed && <div role="status" className="review-undo">Suggestion dismissed <button type="button" disabled={locked} onClick={() => restore(lastDismissed)}>Undo</button></div>}{tasks.length >= 30 && <p className="review-subtle">30-task limit reached. Remove a task before adding another.</p>}</div>
      </aside>
    </div>
    {saved.coverageNotice && <p className="review-subtle review-coverage" role="status">{saved.coverageNotice}</p>}
    <footer className="review-action-bar"><p>{saveHelp}</p><button type="button" className="task-button task-button-primary" disabled={busy || !!editor} onClick={() => { setDecisionMode('APPROVE'); setReviewOpen(true); }}>Review &amp; approve</button></footer>
    <Modal isOpen={reviewOpen} onClose={() => decisionMode === 'REJECT' ? backToReview() : setReviewOpen(false)} title={decisionMode === 'REJECT' ? 'Reject draft?' : 'Review summary and tasks'} description={decisionMode === 'REJECT' ? 'No approved summary or tasks will be created. The original source is retained.' : 'Save unfinished changes as a draft. Approve when the summary and selected tasks are ready.'} maxWidth="max-w-2xl" busy={busy} unsavedChanges={false}>
      <div className="review-decision-panel">
        {reviewErrors}
        {decisionMode === 'REJECT' ? <>
          <p className="review-subtle">You can prepare a new draft from the source later.</p>
          <label className="review-comments">Reason (optional)<textarea aria-label="Rejection reason (optional)" rows={2} maxLength={4000} disabled={locked} value={rejectionNote} onChange={event => setRejectionNote(event.target.value)} /></label>
          <div className="review-decisions"><button ref={cancelRejection} type="button" className="task-button task-button-secondary" disabled={busy} onClick={backToReview}>Back to review</button><button type="button" className="task-button review-reject" disabled={locked || dirty || !!editor} onClick={() => decide('REJECT')}>{activeAction === 'REJECT' ? 'Rejecting...' : 'Reject draft'}</button></div>
        </> : <>
        <section className="review-summary"><div className="review-pane-heading"><h4>Summary</h4><button type="button" disabled={locked} onClick={() => setEditSummary(value => !value)}>{editSummary ? 'Preview summary' : 'Edit summary'}</button></div>
          {source.transcriptionNotice && <p className="review-subtle">{source.transcriptionNotice}</p>}
          {activeAction === 'RETRY' ? <p className="review-subtle" role="status">Preparing a new summary. Your saved task choices are kept.</p> : saved.summaryNotice ? <p className="review-subtle">{saved.summaryNotice}</p> : !summary.trim() && <p className="review-subtle">The source and task suggestions are available. A reliable summary still needs to be prepared.</p>}
          {!summary.trim() && saved.summaryRetryable !== false && <button type="button" className="task-button task-button-secondary" disabled={locked || dirty || !!editor} onClick={retrySummary}>{activeAction === 'RETRY' ? 'Preparing summary...' : 'Retry summary'}</button>}
          {!summary.trim() && dirty && <p className="review-subtle">Save your task changes before retrying the summary.</p>}
          {editSummary ? <label className="review-summary-label">Summary<textarea aria-label="Proposed relationship summary" rows={5} maxLength={8000} disabled={locked} value={summary} placeholder="Summarize the discussion, outcome and next steps." onChange={event => setSummary(event.target.value)} /></label> : <p>{summary || 'Summary unavailable — write one or retry from the source.'}</p>}
          {!summary.trim() && <p className="review-field-error">Write a summary before approval.</p>}
        </section>
        <details className="review-source-compare"><summary>Compare with source</summary><p>{document.text}</p></details>
        <section className="review-selected-overview"><h4>{tasks.length} task{tasks.length === 1 ? '' : 's'} selected</h4>{tasks.length ? <ul tabIndex={0} aria-label="Selected tasks">{tasks.map(task => <li key={task.localId}><span>{task.title}</span><time>{task.dueDate}</time></li>)}</ul> : <p className="review-subtle">The summary can be approved without tasks.</p>}</section>
        {!!saved.structuredFacts?.length && <details className="review-findings" onToggle={event => setShowFindings(event.currentTarget.open)}><summary>Source facts</summary>{saved.structuredFacts.map((fact, index) => <p key={fact.factId || index}>{fact.quote}</p>)}</details>}
        {legacyChecks.length > 0 && <section className="review-checks"><h4>Flagged items</h4><ul>{legacyChecks.map((check, index) => <li key={index}>{check}</li>)}</ul></section>}
        {issues.length > 0 && <section className="review-checks"><h4>Resolve flagged items</h4><p>Explain what you checked, corrected or excluded. Save these notes with the draft.</p>{issues.map((issue, index) => { const value = resolutions.find(item => item.issueId === issue.id); const update = (changes: Partial<Resolution>) => setResolutions(current => [...current.filter(item => item.issueId !== issue.id), { issueId: issue.id, disposition: 'RESOLVED', note: '', ...value, ...changes }]); return <div key={issue.id} className="review-issue"><p>{issue.message}</p><label>Outcome<select aria-label={`Flagged item ${index + 1} outcome`} disabled={locked} value={value?.disposition || 'RESOLVED'} onChange={event => update({ disposition: event.target.value as Resolution['disposition'] })}><option value="RESOLVED">Checked or corrected</option><option value="EXCLUDED">Excluded from this record</option></select></label><label>Resolution note<textarea aria-label={`Flagged item ${index + 1} resolution`} rows={2} maxLength={1000} disabled={locked} value={value?.note || ''} onChange={event => update({ note: event.target.value })} placeholder="Explain what you checked, corrected or excluded." /></label>{value && value.note.trim().length < 5 && <p className="review-field-error">Use at least 5 characters.</p>}</div>; })}</section>}
        <div className="review-comments"><label htmlFor={feedbackId}>{feedbackLabel}</label><p id={`${feedbackId}-help`} className="review-subtle">Recorded when you approve.{needsFeedback ? ' Explain what you checked, corrected or excluded.' : ''}</p><textarea id={feedbackId} ref={commentsRef} aria-invalid={!!feedbackError} aria-describedby={feedbackError ? `${feedbackId}-help ${feedbackId}-error` : `${feedbackId}-help`} rows={2} maxLength={4000} disabled={locked} value={feedback} onChange={event => { setFeedback(event.target.value); if (event.target.value.trim().length >= 5) setFeedbackError(''); }} />{feedbackError && <p id={`${feedbackId}-error`} className="review-field-error" role="alert">{feedbackError}</p>}</div>
        <p className="review-subtle" role="status">{saveHelp}</p>
        <div className="review-decisions"><button type="button" className="task-button task-button-secondary" disabled={locked || !dirty || !!editor || invalidDraft} onClick={saveDraft}>{activeAction === 'SAVE' ? 'Saving...' : 'Save draft'}</button><button type="button" className="task-button task-button-primary" disabled={locked || dirty || !!editor || !summary.trim()} onClick={() => decide('APPROVE')}>{activeAction === 'APPROVE' ? 'Approving...' : decisionLabel}</button></div>
        <details className="review-more-actions" onKeyDown={event => { if (event.key === 'Escape' && event.currentTarget.open) { event.preventDefault(); event.stopPropagation(); event.currentTarget.open = false; moreActions.current?.focus(); } }}><summary ref={moreActions}>More actions</summary><button type="button" disabled={locked || dirty || !!editor} onClick={confirmRejection}>Reject draft…</button>{dirty && <p className="review-subtle">Save your changes before rejecting this draft.</p>}</details>
        </>}
      </div>
    </Modal>
  </section>;
}
