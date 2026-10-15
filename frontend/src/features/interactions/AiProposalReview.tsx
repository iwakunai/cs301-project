import React, { useEffect, useId, useRef, useState } from 'react';
import { useApi } from '../../api';
import { AiProposal, InteractionSource } from '../../types';
import { Alert, StatusBadge } from '../../components/UI';
import './workspace.css';
import {
  Sparkles,
  CheckCircle2,
  XCircle,
  HelpCircle,
  Edit2,
  Save,
  X,
  Loader2,
  Plus,
  RotateCcw,
  EyeOff
} from 'lucide-react';

interface AiProposalReviewProps {
  proposal: AiProposal;
  source: InteractionSource;
  onDecisionComplete: (decision: 'APPROVE' | 'REJECT' | 'CLARIFY') => void;
  onClose: () => void;
}

export const AiProposalReview: React.FC<AiProposalReviewProps> = ({
  proposal,
  source,
  onDecisionComplete,
  onClose
}) => {
  const api = useApi();
  const reviewRef = useRef<HTMLElement>(null);
  useEffect(() => {
    const previousFocus = document.activeElement as HTMLElement | null;
    reviewRef.current?.focus({ preventScroll: true });
    reviewRef.current?.scrollIntoView({ block: 'start', behavior: 'auto' });
    return () => { if (previousFocus?.isConnected) previousFocus.focus({ preventScroll: true }); };
  }, []);

  const [savedProposal, setSavedProposal] = useState(proposal);
  const [tasks, setTasks] = useState(proposal.proposedFollowUpTasks);
  const [taskDates, setTaskDates] = useState<Record<number, string>>(() => Object.fromEntries(
    (proposal.proposedUndatedTasks || []).map((draft, index) => [index, draft.suggestedDueDate || ''])
  ));
  const [taskTitles, setTaskTitles] = useState<Record<number, string>>({});
  const [taskDescriptions, setTaskDescriptions] = useState<Record<number, string>>({});
  const [checkedActions, setCheckedActions] = useState<Record<number, boolean>>({});
  const [showDismissedSuggestions, setShowDismissedSuggestions] = useState(false);
  const [lastDismissedQuote, setLastDismissedQuote] = useState<string | null>(null);
  const [suggestionUpdate, setSuggestionUpdate] = useState<{quote: string; dismiss: boolean} | null>(null);
  const [proposalVersion, setProposalVersion] = useState(proposal.version);
  const [isEditing, setIsEditing] = useState<boolean>(false);
  const [summary, setSummary] = useState<string>(proposal.proposedSummary);
  const [staffFeedback, setStaffFeedback] = useState<string>('');
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [decisionError, setDecisionError] = useState<string | null>(null);
  const [feedbackInvalid, setFeedbackInvalid] = useState(false);
  const feedbackRef = useRef<HTMLTextAreaElement>(null);
  const checks = [...new Set(savedProposal.ambiguities || [])];
  const hasAmbiguities = checks.length > 0;
  const [expandedSuggestion, setExpandedSuggestion] = useState<string | null>(null);
  const suggestionFormId = useId();
  const title = source.sourceMetadata.audioFileName?.trim() || source.title?.trim() || 'Interaction draft';

  const handleSaveEdits = async () => {
    setIsSubmitting(true);
    setErrorMessage(null);
    try {
      const saved = await api.updateAiProposal(
        proposal.clientId,
        proposal.id,
        {
          proposedSummary: summary,
          proposedFollowUpTasks: tasks
        },
        proposalVersion
      );
      setSavedProposal(saved);
      setSummary(saved.proposedSummary);
      setTasks(saved.proposedFollowUpTasks);
      setProposalVersion(saved.version);
      setIsEditing(false);
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to save proposal edits.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleCancelEdits = () => {
    setSummary(savedProposal.proposedSummary);
    setTasks(savedProposal.proposedFollowUpTasks);
    setIsEditing(false);
  };

  const handleClarifiedTask = async (index: number) => {
    const draft = savedProposal.proposedUndatedTasks?.[index];
    if (!draft || isSubmitting || isEditing || !checkedActions[index] || !taskDates[index] || tasks.some(task => task.description.includes(`Source: ${draft.sourceQuote}`))) return;
    setIsSubmitting(true); setErrorMessage(null);
    try {
      const title = (taskTitles[index] ?? draft.title).trim();
      const description = `${taskDescriptions[index] ?? draft.description}\nAgent reviewed source and confirmed the action and due date. Source: ${draft.sourceQuote}`;
      if (!title) throw new Error('Enter the Agent follow-up action before saving.');
      const next = [...tasks, { title, description, dueDate: taskDates[index], priority: 'MEDIUM' as const }];
      const saved = await api.updateAiProposal(proposal.clientId, proposal.id, {proposedFollowUpTasks: next}, proposalVersion);
      setSavedProposal(saved);
      setTasks(saved.proposedFollowUpTasks); setProposalVersion(saved.version);
      setExpandedSuggestion(null);
    } catch (err: any) { setErrorMessage(err.message || 'Could not save the clarified task proposal.'); }
    finally { setIsSubmitting(false); }
  };

  const handleDecision = async (decision: 'APPROVE' | 'REJECT' | 'CLARIFY') => {
    setDecisionError(null);
    setFeedbackInvalid(false);
    if (isEditing) { setDecisionError('Save or cancel your proposal edits before recording a decision.'); return; }
    if ((decision === 'CLARIFY' || (decision === 'APPROVE' && hasAmbiguities)) && staffFeedback.trim().length < 5) {
      setFeedbackInvalid(true);
      setDecisionError(decision === 'APPROVE'
        ? 'Approval was not saved. In Review comments, explain how you confirmed or excluded the ambiguous suggestions (at least 5 characters).'
        : 'Clarification was not saved. In Review comments, describe what needs checking (at least 5 characters).');
      feedbackRef.current?.focus();
      return;
    }
    setIsSubmitting(true);
    setErrorMessage(null);
    try {
      const client = await api.getClient(proposal.clientId);
      await api.reviewAiProposal(proposal.clientId, proposal.id, decision, staffFeedback || undefined, proposalVersion, client.version);
      onDecisionComplete(decision);
    } catch (err: any) {
      setDecisionError(err.message || `Failed to record decision ${decision}.`);
    } finally {
      setIsSubmitting(false);
    }
  };

  const dismissSuggestion = async (quote: string, dismiss: boolean) => {
    setIsSubmitting(true); setSuggestionUpdate({quote, dismiss}); setErrorMessage(null);
    try {
      const prior = savedProposal.dismissedUndatedTaskQuotes || [];
      const dismissedUndatedTaskQuotes = dismiss ? [...new Set([...prior, quote])] : prior.filter(item => item !== quote);
      const saved = await api.updateAiProposal(proposal.clientId, proposal.id, {dismissedUndatedTaskQuotes}, proposalVersion);
      setSavedProposal(saved); setProposalVersion(saved.version);
      setLastDismissedQuote(dismiss ? quote : null);
    } catch (err: any) { setErrorMessage(err.message || 'Could not update the suggestion.'); }
    finally { setIsSubmitting(false); setSuggestionUpdate(null); }
  };

  return (
    <section ref={reviewRef} tabIndex={-1} className="ai-proposal-review interaction-review-panel" aria-label="AI proposal review">
      <div className="interaction-review-heading">
        <div className="flex min-w-0 items-center gap-2">
          <div className="interaction-review-icon"><Sparkles size={20} aria-hidden="true" /></div>
          <div className="min-w-0"><h3>{title}</h3><StatusBadge status="DRAFT" variant="warning" /></div>
        </div>
        <button type="button" aria-label="Close proposal review" onClick={onClose} disabled={isSubmitting} className="interaction-close-button"><X size={16} /></button>
      </div>

      {errorMessage && <Alert type="error" title="Draft not saved" onDismiss={() => setErrorMessage(null)}>{errorMessage}</Alert>}

      <section className="interaction-compact-summary" aria-label="Interaction summary">
        <header className="interaction-compact-section-heading"><h4>Summary</h4>
          {!isEditing ? <button type="button" aria-label="Edit draft" disabled={isSubmitting} onClick={() => setIsEditing(true)} className="task-button task-button-quiet"><Edit2 size={14} />Edit</button>
            : <div className="flex flex-wrap gap-2"><button type="button" disabled={isSubmitting} onClick={handleCancelEdits} className="task-button task-button-quiet">Cancel edits</button><button type="button" disabled={isSubmitting} onClick={handleSaveEdits} className="task-button task-button-secondary"><Save size={14} />Save edits</button></div>}
        </header>
        {isEditing ? <textarea aria-label="Proposed relationship summary" rows={4} disabled={isSubmitting} value={summary} onChange={event => setSummary(event.target.value)} className="interaction-compact-input" /> : <p className="whitespace-pre-wrap">{summary}</p>}
      </section>

      <section aria-label="Extracted tasks" className="interaction-compact-tasks">
        <header className="interaction-compact-section-heading"><h4>Tasks <span className="interaction-compact-count">{tasks.length} selected</span></h4>
          {!!savedProposal.dismissedUndatedTaskQuotes?.length && <button type="button" aria-expanded={showDismissedSuggestions} onClick={() => setShowDismissedSuggestions(value => !value)} className="task-button task-button-quiet"><EyeOff size={14} />{showDismissedSuggestions ? 'Hide dismissed' : 'Dismissed'} ({savedProposal.dismissedUndatedTaskQuotes.length})</button>}
        </header>

        {tasks.map((task, index) => <article key={index} className="interaction-compact-task interaction-compact-task-selected">
          {isEditing ? <div className="interaction-task-editor">
            <label>Task<input aria-label={`Proposed task action ${index + 1}`} maxLength={200} value={task.title} onChange={event => setTasks(current => current.map((item, i) => i === index ? {...item, title: event.target.value} : item))} /></label>
            <label>Description<textarea aria-label={`Proposed task description ${index + 1}`} maxLength={4000} rows={2} value={task.description} onChange={event => setTasks(current => current.map((item, i) => i === index ? {...item, description: event.target.value} : item))} /></label>
            <label>Due date<input aria-label={`Proposed task due date ${index + 1}`} type="date" value={task.dueDate} onChange={event => setTasks(current => current.map((item, i) => i === index ? {...item, dueDate: event.target.value} : item))} /></label>
            <button type="button" aria-label={`Remove selected task ${index + 1}`} onClick={() => setTasks(current => current.filter((_, i) => i !== index))} className="task-button task-button-quiet">Remove task</button>
          </div> : <><div className="interaction-compact-section-heading"><strong>{task.title}</strong><span className="interaction-task-selected-label"><CheckCircle2 size={14} />Selected</span></div><p className="interaction-task-date">Due {task.dueDate}</p>
            {task.description && <details className="interaction-compact-details"><summary>Details</summary><p className="whitespace-pre-wrap">{task.description}</p></details>}</>}
        </article>)}

        {savedProposal.proposedUndatedTasks?.map((draft, index) => {
          const dismissed = !!savedProposal.dismissedUndatedTaskQuotes?.includes(draft.sourceQuote);
          const added = tasks.some(task => task.description.includes(`Source: ${draft.sourceQuote}`));
          if (added || (dismissed && !showDismissedSuggestions)) return null;
          const expanded = expandedSuggestion === draft.sourceQuote;
          return <article key={draft.sourceQuote} className={`interaction-compact-task ${dismissed ? 'interaction-compact-task-dismissed' : ''}`}>
            <div className="interaction-compact-section-heading"><strong>{draft.title}</strong>
              <div className="interaction-task-actions">{dismissed
                ? <button type="button" disabled={isSubmitting || isEditing} onClick={() => dismissSuggestion(draft.sourceQuote, false)} className="task-button task-button-secondary"><RotateCcw size={14} />Restore</button>
                : <><button type="button" aria-expanded={expanded} aria-controls={`${suggestionFormId}-${index}`} disabled={isSubmitting || isEditing} onClick={() => setExpandedSuggestion(expanded ? null : draft.sourceQuote)} className="task-button task-button-secondary">{expanded ? <X size={14} /> : <Plus size={14} />}{expanded ? 'Cancel' : 'Add task'}</button>
                  <button type="button" aria-label={`Dismiss suggestion: ${draft.title}`} disabled={isSubmitting || isEditing} onClick={() => dismissSuggestion(draft.sourceQuote, true)} className="task-button task-button-quiet">{suggestionUpdate?.quote === draft.sourceQuote && suggestionUpdate.dismiss ? 'Dismissing…' : 'Dismiss'}</button></>}
              </div>
            </div>
            {!dismissed && <>
              {!expanded && draft.suggestedDueDate && <p className="interaction-task-date">Suggested date: {draft.suggestedDueDate}</p>}
              <details className="interaction-compact-details"><summary>Source</summary><blockquote>{draft.sourceQuote}</blockquote>
                {!!draft.clarificationRequired.length && <ul>{draft.clarificationRequired.map((item, i) => <li key={i}>{item}</li>)}</ul>}
                {draft.dateProvenance && <p>Date source: {draft.dateProvenance.sourceText}</p>}
                {draft.dateClarificationReason && <p>{draft.dateClarificationReason}</p>}
              </details>
              {expanded && <div id={`${suggestionFormId}-${index}`} className="interaction-task-editor">
                <label>Task<input aria-label={`Clarified action ${index + 1}`} maxLength={200} value={taskTitles[index] ?? draft.title} onChange={event => setTaskTitles(current => ({...current, [index]:event.target.value}))} disabled={isSubmitting || isEditing} /></label>
                <label>Description<textarea aria-label={`Clarified action description ${index + 1}`} maxLength={3000} rows={2} value={taskDescriptions[index] ?? draft.description} onChange={event => setTaskDescriptions(current => ({...current, [index]:event.target.value}))} disabled={isSubmitting || isEditing} /></label>
                <label>Due date<input aria-label={`Confirmed due date ${index + 1}`} type="date" value={taskDates[index] || ''} onChange={event => setTaskDates(current => ({...current, [index]:event.target.value}))} disabled={isSubmitting || isEditing} /></label>
                {draft.dateProvenance && draft.dateProvenance.yearSource !== 'EXPLICIT_IN_QUOTE' && <p className="text-amber-800">The year was inferred. Check the date.</p>}
                <label className="interaction-task-confirmation"><input type="checkbox" checked={!!checkedActions[index]} onChange={event => setCheckedActions(current => ({...current, [index]:event.target.checked}))} disabled={isSubmitting || isEditing} />I checked the action, responsible person and date.</label>
                <button type="button" disabled={isSubmitting || isEditing || !checkedActions[index] || !taskDates[index] || !(taskTitles[index] ?? draft.title).trim()} onClick={() => handleClarifiedTask(index)} className="task-button task-button-primary">Select task</button>
              </div>}
            </>}
          </article>;
        })}
        {!tasks.length && !savedProposal.proposedUndatedTasks?.length && <p className="text-sm text-neutral-500">No extracted tasks.</p>}
      </section>

      {hasAmbiguities && <details className="interaction-compact-details interaction-review-checks"><summary>Review checks ({checks.length})</summary><ul>{checks.map((item, index) => <li key={index}>{item}</li>)}</ul></details>}
      <details className="interaction-compact-details"><summary>Source details</summary>
        {savedProposal.coverageNotice && <p role="note">{savedProposal.coverageNotice}</p>}
        <p className="interaction-compact-original">{source.transcribedText || source.rawContent || [...new Set(savedProposal.sourceEvidenceQuotes)].join('\n\n') || 'No source text is available.'}</p>
        <dl className="interaction-provenance"><div><dt>Source</dt><dd>{source.id} · v{source.version}</dd></div>{savedProposal.provider && <div><dt>Provider</dt><dd>{savedProposal.provider}</dd></div>}{source.sourceSha256 && <div><dt>Original SHA-256</dt><dd>{source.sourceSha256}</dd></div>}</dl>
      </details>

      <div className="interaction-review-comments space-y-2">
        <label htmlFor="ai-review-comments" className="text-sm font-semibold">Review comments{hasAmbiguities ? ' · required for approval' : ''}</label>
        <p id="ai-review-comments-help" className="text-xs text-neutral-500">{hasAmbiguities ? 'Explain how you resolved the review checks.' : 'Required when requesting changes.'}</p>
        <textarea id="ai-review-comments" ref={feedbackRef} aria-label="Review comments" aria-invalid={feedbackInvalid} aria-describedby="ai-review-comments-help" rows={2} maxLength={4000} value={staffFeedback} onChange={event => { setStaffFeedback(event.target.value); if (feedbackInvalid && event.target.value.trim().length >= 5) { setFeedbackInvalid(false); setDecisionError(null); } }} placeholder="Add review comments" className="interaction-compact-input" />
      </div>
      {decisionError && <Alert type="error" title="Decision not saved" onDismiss={() => setDecisionError(null)}>{decisionError}</Alert>}
      {isEditing && <p className="text-sm text-amber-800">Save or cancel edits before approving.</p>}
      <div className="interaction-review-footer"><p>Approval saves the summary{tasks.length ? ` and ${tasks.length} selected task${tasks.length === 1 ? '' : 's'}` : ''}.</p>
        <div className="proposal-decision-actions interaction-review-decisions">
          <button type="button" disabled={isSubmitting || isEditing} onClick={() => handleDecision('REJECT')} className="task-button task-button-quiet"><XCircle size={15} />Reject</button>
          <button type="button" disabled={isSubmitting || isEditing} onClick={() => handleDecision('CLARIFY')} className="task-button task-button-secondary"><HelpCircle size={15} />Request changes</button>
          <button type="button" disabled={isSubmitting || isEditing} onClick={() => handleDecision('APPROVE')} className="task-button task-button-primary">{isSubmitting ? <Loader2 size={15} className="animate-spin" /> : <CheckCircle2 size={15} />}Approve summary{tasks.length > 0 ? ` & ${tasks.length} task${tasks.length === 1 ? '' : 's'}` : ''}</button>
        </div>
      </div>

      {lastDismissedQuote && savedProposal.dismissedUndatedTaskQuotes?.includes(lastDismissedQuote) && <div role="status" className="interaction-dismissal-toast"><span>Suggestion dismissed</span><button type="button" disabled={isSubmitting || isEditing} onClick={() => dismissSuggestion(lastDismissedQuote, false)} className="task-button task-button-quiet">Undo</button><button type="button" aria-label="Close dismissal message" onClick={() => setLastDismissedQuote(null)} className="interaction-close-button"><X size={14} /></button></div>}
    </section>
  );
};
