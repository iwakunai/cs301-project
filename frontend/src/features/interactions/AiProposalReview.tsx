import React, { useEffect, useRef, useState } from 'react';
import { useApi } from '../../api';
import { AiProposal, InteractionSource } from '../../types';
import { Alert, SectionHeader, StatusBadge } from '../../components/UI';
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
  Calendar,
  Quote,
  ShieldCheck,
  AlertCircle,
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
  const [proposedPhone, setProposedPhone] = useState<string>(proposal.proposedClientFields?.phone || '');
  const [proposedAddress, setProposedAddress] = useState<string>(proposal.proposedClientFields?.address || '');
  const [staffFeedback, setStaffFeedback] = useState<string>('');
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [decisionError, setDecisionError] = useState<string | null>(null);
  const [feedbackInvalid, setFeedbackInvalid] = useState(false);
  const feedbackRef = useRef<HTMLTextAreaElement>(null);
  const hasAmbiguities = !!savedProposal.ambiguities?.length;

  const handleSaveEdits = async () => {
    setIsSubmitting(true);
    setErrorMessage(null);
    try {
      const saved = await api.updateAiProposal(
        proposal.clientId,
        proposal.id,
        {
          proposedSummary: summary,
          proposedFollowUpTasks: tasks,
          proposedClientFields: {
            ...proposal.proposedClientFields,
            phone: proposedPhone || undefined,
            address: proposedAddress || undefined
          }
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
    setProposedPhone(savedProposal.proposedClientFields?.phone || '');
    setProposedAddress(savedProposal.proposedClientFields?.address || '');
    setIsEditing(false);
  };

  const handleClarifiedTask = async (index: number) => {
    const draft = savedProposal.proposedUndatedTasks?.[index];
    if (!draft || isEditing || !checkedActions[index] || !taskDates[index]) return;
    setIsSubmitting(true); setErrorMessage(null);
    try {
      const title = (taskTitles[index] ?? draft.title).trim();
      const description = `${taskDescriptions[index] ?? draft.description}\nAgent reviewed source and confirmed the action and due date. Source: ${draft.sourceQuote}`;
      if (!title) throw new Error('Enter the Agent follow-up action before saving.');
      const next = [...tasks, { title, description, dueDate: taskDates[index], priority: 'MEDIUM' as const }];
      const saved = await api.updateAiProposal(proposal.clientId, proposal.id, {proposedFollowUpTasks: next}, proposalVersion);
      setSavedProposal(saved);
      setTasks(saved.proposedFollowUpTasks); setProposalVersion(saved.version);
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
      {/* Header */}
      <div className="interaction-review-heading">
        <div className="flex items-center gap-2">
          <div className="interaction-review-icon">
            <Sparkles className="w-5 h-5" aria-hidden="true" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h3>Review interaction draft</h3>
              <StatusBadge status="DRAFT · NOT APPROVED" variant="warning" />
            </div>
            <p className="text-sm text-neutral-600 mt-0.5">
              {source.title} <span className="text-neutral-400">· Draft v{proposalVersion}</span>
            </p>
          </div>
        </div>

        <button
          aria-label="Close proposal review"
          onClick={onClose}
          disabled={isSubmitting}
          className="interaction-close-button"
        >
          <X className="w-4 h-4" />
        </button>
      </div>

      {errorMessage && (
        <Alert type="error" title="Proposal Decision Guard" onDismiss={() => setErrorMessage(null)}>
          {errorMessage}
        </Alert>
      )}

      {/* Contract Policy Callout */}
      <div className="interaction-review-guidance">
        <ShieldCheck size={20} aria-hidden="true" />
        <div><strong>Your review controls what is saved</strong><p>Check the summary against the original source, select only useful follow-ups, then record a decision. Approval saves the summary and selected tasks. Profile notes remain unapplied.</p></div>
      </div>

      <div className="interaction-review-comparison">
      <div className="interaction-review-summary-column">
      {/* Proposed Summary */}
      <div className="bg-white p-4 rounded-lg border border-neutral-200 space-y-2">
        <div className="flex items-center justify-between">
          <span className="text-sm font-semibold text-neutral-700">1. Review the proposed summary</span>
          {!isEditing ? (
            <button
              onClick={() => setIsEditing(true)}
              disabled={isSubmitting}
              className="text-sm text-blue-600 hover:text-blue-800 flex items-center gap-1 font-medium"
            >
              <Edit2 className="w-3 h-3" />
              <span>Edit Proposal</span>
            </button>
          ) : (
            <div className="flex items-center gap-2">
              <button
                onClick={handleCancelEdits}
                disabled={isSubmitting}
                className="text-sm text-neutral-500 hover:text-neutral-800"
              >
                Cancel
              </button>
              <button
                onClick={handleSaveEdits}
                disabled={isSubmitting}
                className="text-sm text-blue-600 font-semibold hover:text-blue-800 flex items-center gap-1"
              >
                <Save className="w-3 h-3" />
                Save Edits
              </button>
            </div>
          )}
        </div>

        {isEditing ? (
          <textarea
            aria-label="Proposed relationship summary"
            rows={3}
            value={summary}
            onChange={(e) => setSummary(e.target.value)}
            className="w-full text-sm border border-neutral-300 rounded p-2 focus:outline-hidden focus:ring-1 focus:ring-neutral-900"
          />
        ) : (
          <p className="text-sm text-neutral-800 leading-relaxed whitespace-pre-wrap">{summary}</p>
        )}
      </div>

      {/* Grounded Source Evidence Quotes */}
      {proposal.structuredFacts?.length ? <details className="interaction-structured-facts"><summary>Extracted source statements ({proposal.structuredFacts.length})</summary><div>{proposal.structuredFacts.map((fact, index) => <blockquote key={index}><header>{fact.category.replace(/_/g, ' ')}{fact.speaker && <span>Speaker: {fact.speaker.toLowerCase()}</span>}</header><p>“{fact.quote}”</p></blockquote>)}</div></details> : null}
      {proposal.ambiguities?.length ? <Alert type="warning" title="Clarify before approval"><ul className="list-disc pl-4 space-y-1">{proposal.ambiguities.map((item, index) => <li key={index}>{item}</li>)}</ul></Alert> : null}
      </div>
      <aside className="interaction-evidence-column" aria-label="Source evidence for comparison">
      <div className="space-y-3">
        <span className="text-sm font-semibold text-neutral-700 flex items-center gap-1">
          <Quote className="w-3.5 h-3.5 text-amber-600" />
          Compare with source evidence
        </span>
        <div className="space-y-1.5">
          {proposal.sourceEvidenceQuotes.map((quote, idx) => (
            <blockquote
              key={idx}
              className="interaction-evidence-quote"
            >
              {quote}
            </blockquote>
          ))}
        </div>
        {!proposal.sourceEvidenceQuotes.length && <p className="text-sm text-neutral-500">No linked quotes were supplied. Review the saved source directly before deciding.</p>}
        <details className="interaction-review-original"><summary>Read the saved original source</summary><p>{source.transcribedText || source.rawContent || 'No source text is available.'}</p></details>
        <dl className="interaction-provenance"><div><dt>Source</dt><dd>{source.id} · v{source.version}</dd></div>{proposal.provider && <div><dt>Draft provider</dt><dd>{proposal.provider}</dd></div>}{source.sourceMetadata.audioFileName && <div><dt>Original recording</dt><dd>{source.sourceMetadata.audioFileName}</dd></div>}</dl>
      </div>
      </aside>
      </div>

      {/* Proposed Profile Field Candidates */}
      <details className="interaction-profile-proposals" open={isEditing || undefined}>
        <summary>
          Unapplied profile notes (not saved to the client)
        </summary>
        <p className="text-sm text-neutral-500 mt-3">Verify these suggestions and edit the client profile separately. Approving this interaction does not apply them.</p>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm mt-3">
          <div>
            <span className="text-neutral-500 block mb-1">Proposed Mobile Number:</span>
            {isEditing ? (
              <input
                aria-label="Proposed mobile number"
                type="text"
                value={proposedPhone}
                onChange={(e) => setProposedPhone(e.target.value)}
                className="w-full border border-neutral-300 rounded px-2 py-1 font-sans"
              />
            ) : (
              <span className="font-sans font-medium text-neutral-900">
                {proposedPhone || 'No change proposed'}
              </span>
            )}
          </div>
          <div>
            <span className="text-neutral-500 block mb-1">Proposed Residential Address:</span>
            {isEditing ? (
              <input
                aria-label="Proposed residential address"
                type="text"
                value={proposedAddress}
                onChange={(e) => setProposedAddress(e.target.value)}
                className="w-full border border-neutral-300 rounded px-2 py-1 font-sans"
              />
            ) : (
              <span className="font-medium text-neutral-900">
                {proposedAddress || 'No change proposed'}
              </span>
            )}
          </div>
        </div>
      </details>

      {/* Proposed Follow-up Tasks */}
      <div className="space-y-2">
        <SectionHeader title={`2. Selected follow-up tasks (${tasks.length})`} description="These task proposals will be created only if you approve this interaction." />
        {!tasks.length && <div className="interaction-no-selected-tasks"><Calendar size={19} aria-hidden="true" /><p>No tasks selected. You can approve the summary on its own, or review an optional suggestion below.</p></div>}
        <div className="divide-y divide-neutral-200 border border-neutral-200 rounded-lg overflow-hidden bg-white">
          {tasks.map((t, idx) => (
            <div key={idx} className="p-3 text-sm space-y-1">
              {isEditing ? <div className="space-y-2">
                <label className="block">Task action <input aria-label={`Proposed task action ${idx+1}`} maxLength={200} value={t.title} onChange={e => setTasks(current => current.map((item,index) => index===idx ? {...item,title:e.target.value} : item))} className="w-full border border-neutral-300 rounded p-2" /></label>
                <label className="block">Task description <textarea aria-label={`Proposed task description ${idx+1}`} maxLength={4000} value={t.description} onChange={e => setTasks(current => current.map((item,index) => index===idx ? {...item,description:e.target.value} : item))} className="w-full border border-neutral-300 rounded p-2" /></label>
                <label className="block">Task due date <input aria-label={`Proposed task due date ${idx+1}`} type="date" value={t.dueDate} onChange={e => setTasks(current => current.map((item,index) => index===idx ? {...item,dueDate:e.target.value} : item))} className="border border-neutral-300 rounded p-2 ml-2" /></label>
                <button type="button" onClick={() => setTasks(current => current.filter((_,index) => index!==idx))} className="text-rose-700">Remove this task proposal</button>
              </div> : <><div className="flex items-center justify-between">
                <span className="font-semibold text-neutral-900">{t.title}</span>
                <span className="font-sans text-sm bg-neutral-100 text-neutral-700 px-1.5 py-0.5 rounded border border-neutral-200">
                  Due: {t.dueDate}
                </span>
              </div>
              <p className="text-neutral-600">{t.description}</p>
              </>}
            </div>
          ))}
        </div>
      </div>

      {savedProposal.proposedUndatedTasks?.length ? <section className="interaction-optional-suggestions">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h4 className="font-semibold">Optional follow-up suggestions</h4>
          {(savedProposal.dismissedUndatedTaskQuotes?.length || 0) > 0 && <button type="button" aria-expanded={showDismissedSuggestions} onClick={() => setShowDismissedSuggestions(current => !current)} className="inline-flex items-center gap-2 rounded-full border border-neutral-200 px-3 py-1.5 text-xs font-medium text-neutral-600 hover:bg-neutral-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600">
            <EyeOff className="h-3.5 w-3.5" aria-hidden="true" />
            {showDismissedSuggestions ? 'Hide dismissed' : 'Dismissed'} ({savedProposal.dismissedUndatedTaskQuotes?.length || 0})
          </button>}
        </div>
        <p className="text-sm text-neutral-600">Keep only useful actions. You can approve the summary with no follow-up tasks, or dismiss a suggestion without entering a date. A date extracted from the transcript is a recommendation you can change; saving here selects a draft task, and approval creates it.</p>
        {savedProposal.coverageNotice && <p role="note" className="rounded-lg border border-amber-200 p-3 text-sm text-amber-900">{savedProposal.coverageNotice}</p>}
        {lastDismissedQuote && savedProposal.dismissedUndatedTaskQuotes?.includes(lastDismissedQuote) && <div role="status" className="fixed bottom-5 left-5 right-5 z-50 flex items-center justify-between gap-3 rounded-xl border border-neutral-200 bg-white p-4 text-sm text-neutral-600 shadow-xl sm:left-auto sm:w-[28rem]">
          <div className="min-w-0"><p className="inline-flex items-center gap-2 font-medium text-neutral-800"><EyeOff className="h-4 w-4" aria-hidden="true" />Suggestion dismissed</p><p className="mt-1 break-words">“{savedProposal.proposedUndatedTasks?.find(item => item.sourceQuote === lastDismissedQuote)?.title}”</p></div>
          <button type="button" disabled={isSubmitting || isEditing} onClick={() => dismissSuggestion(lastDismissedQuote, false)} className="inline-flex shrink-0 items-center gap-1.5 rounded px-2 py-1 font-semibold text-blue-700 hover:bg-blue-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600 disabled:opacity-40"><RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />Undo</button>
          <button type="button" aria-label="Close dismissal message" onClick={() => setLastDismissedQuote(null)} className="rounded p-1 text-neutral-400 hover:bg-neutral-100 hover:text-neutral-700 focus-visible:outline-2 focus-visible:outline-blue-600"><X className="h-4 w-4" aria-hidden="true" /></button>
        </div>}
        {savedProposal.proposedUndatedTasks.map((draft, index) => {
          const dismissed = savedProposal.dismissedUndatedTaskQuotes?.includes(draft.sourceQuote);
          if (dismissed && !showDismissedSuggestions) return null;
          const added = tasks.some(task => task.description.includes(`Source: ${draft.sourceQuote}`));
          const dateInput = <label className="flex flex-wrap items-center gap-2 font-medium text-neutral-700">Due date (editable recommendation)
            <input aria-label={`Confirmed due date ${index+1}`} type="date" value={taskDates[index] || ''}
              disabled={isSubmitting || isEditing}
              onChange={e => setTaskDates(current => ({...current, [index]:e.target.value}))}
              className="max-w-full rounded-lg border border-neutral-300 bg-white p-2 font-normal disabled:opacity-50" />
          </label>;
          return <div key={draft.sourceQuote} className={`rounded-xl border p-4 space-y-3 text-sm ${dismissed ? 'border-dashed border-neutral-200 bg-neutral-50/60' : 'border-neutral-200 bg-white shadow-xs'}`}>
            <div className="flex items-start justify-between gap-4">
              <div className="min-w-0 space-y-1.5"><span className="inline-block rounded bg-neutral-100 px-2 py-0.5 text-xs font-semibold text-neutral-500">{dismissed ? 'Dismissed suggestion' : 'Suggestion'} {index + 1}</span><p className={`break-words font-semibold leading-relaxed ${dismissed ? 'text-neutral-500' : 'text-neutral-900'}`}>{draft.title}</p></div>
              {!dismissed && !added && <button type="button" aria-label={`Dismiss suggestion: ${draft.title}`} title={`Dismiss this suggestion: ${draft.title}. You can undo or restore it.`} disabled={isSubmitting || isEditing} onClick={() => dismissSuggestion(draft.sourceQuote, true)} className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-neutral-200 bg-neutral-50 px-3 py-2 text-xs font-medium text-neutral-600 transition-colors hover:bg-neutral-100 hover:text-neutral-900 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600 disabled:opacity-40">
                {suggestionUpdate?.quote === draft.sourceQuote && suggestionUpdate.dismiss ? <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" /> : <X className="h-3.5 w-3.5" aria-hidden="true" />}
                {suggestionUpdate?.quote === draft.sourceQuote && suggestionUpdate.dismiss ? 'Dismissing…' : 'Dismiss this'}
              </button>}
            </div>
            {!dismissed && <div className="interaction-suggestion-provenance"><span>{draft.sourceCategory.replace(/_/g, ' ')} · Speaker: {draft.speaker.toLowerCase()}</span><blockquote>“{draft.sourceQuote}”</blockquote></div>}
            {!dismissed && draft.extractionMethod === 'SOURCE_DATE_RECOVERY' && <p className="text-xs text-neutral-600">Found by checking dated actions in the source; confirm the action and responsible person.</p>}
            {dismissed ? <div className="flex items-center justify-between gap-3 text-xs">
              <span className="inline-flex items-center gap-1.5 text-neutral-500"><EyeOff className="h-3.5 w-3.5" aria-hidden="true" />Dismissed{added ? ' · Selected task still remains; remove it using Edit Proposal.' : ' · Not selected as a task'}</span>
              <button type="button" disabled={isSubmitting || isEditing} onClick={() => dismissSuggestion(draft.sourceQuote, false)} className="inline-flex shrink-0 items-center gap-1.5 rounded px-2 py-1 font-medium text-blue-700 hover:bg-blue-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600 disabled:opacity-40"><RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />Restore</button>
            </div> : added ? <p className="text-emerald-700">Selected for approval. To change its date or remove it, use Edit Proposal above.</p> : <>
              <div className="flex items-center justify-between gap-3">
                <p className="text-neutral-600">{draft.suggestedDueDate ? `Recommended date: ${draft.suggestedDueDate} — review before saving.` : 'No clear deadline in the source. Leave this unselected, dismiss it, or choose a date if you need a task.'}</p>
              </div>
              {draft.suggestedDueDate && <div className="space-y-2 rounded-lg border border-blue-100 bg-blue-50/40 p-3">
                {dateInput}
                <p className="text-xs text-neutral-600">Prefilled from this suggestion's source. Change it if needed; this does not select or create a task.</p>
              </div>}
              <details className="rounded border border-neutral-200 p-3">
                <summary className="cursor-pointer font-medium text-blue-700">Make this a follow-up task</summary>
                <div className="mt-3 space-y-3">
                  {draft.clarificationRequired.length > 0 && <p className="text-neutral-600">Review: {draft.clarificationRequired.join('; ')}</p>}
                  {draft.dateProvenance && <p className="text-neutral-600">Date source: “{draft.dateProvenance.sourceText}”. {draft.dateProvenance.yearSource === 'EXPLICIT_IN_QUOTE' ? 'The year is stated in the source.' : 'The year is assumed from when this source was captured, not a verified meeting date. Check the year.'} You can change the editable date recommendation.</p>}
                  {draft.dateClarificationReason && <p className="text-amber-800">{draft.dateClarificationReason}</p>}
                  <label className="block">Agent follow-up action <input aria-label={`Clarified action ${index+1}`} maxLength={200} value={taskTitles[index] ?? draft.title} onChange={e => setTaskTitles(current => ({...current,[index]:e.target.value}))} className="w-full border border-neutral-300 rounded p-2" /></label>
                  <label className="block">Action description <textarea aria-label={`Clarified action description ${index+1}`} maxLength={3000} value={taskDescriptions[index] ?? draft.description} onChange={e => setTaskDescriptions(current => ({...current,[index]:e.target.value}))} className="w-full border border-neutral-300 rounded p-2" /></label>
                  {!draft.suggestedDueDate && dateInput}
                  <label className="flex gap-2 items-start"><input type="checkbox" checked={!!checkedActions[index]} onChange={e => setCheckedActions(current => ({...current,[index]:e.target.checked}))} />I checked the source and confirmed this action, responsible person and date.</label>
                  <button disabled={isSubmitting || isEditing || !checkedActions[index] || !taskDates[index] || !(taskTitles[index] ?? draft.title).trim()} onClick={() => handleClarifiedTask(index)} className="px-3 py-2 bg-blue-600 text-white rounded disabled:opacity-40">Save task proposal</button>
                </div>
              </details>
            </>}
          </div>;
        })}
      </section> : null}

      {/* Feedback and decision errors stay beside the decision controls. */}
      <div className="interaction-review-comments space-y-2">
        <h4 className="text-sm font-semibold text-neutral-900">3. Record your decision</h4>
        <label htmlFor="ai-review-comments" className="flex flex-wrap items-center gap-2 text-sm font-semibold text-neutral-700">
          Review comments
          {hasAmbiguities && <span className="rounded bg-amber-100 px-2 py-0.5 text-xs text-amber-900">Required for approval</span>}
        </label>
        <p id="ai-review-comments-help" className="text-sm text-neutral-600">
          {hasAmbiguities ? 'Before approving, explain how you confirmed or excluded ambiguous suggestions. ' : 'Approval comments are optional for this draft. '}
          To request clarification, describe what needs checking. Required comments need at least 5 characters; rejection does not require comments.
        </p>
        <textarea id="ai-review-comments" ref={feedbackRef} aria-label="Review comments" aria-invalid={feedbackInvalid} aria-describedby="ai-review-comments-help"
          rows={2} maxLength={4000} value={staffFeedback}
          onChange={e => {
            setStaffFeedback(e.target.value);
            if (feedbackInvalid && e.target.value.trim().length >= 5) { setFeedbackInvalid(false); setDecisionError(null); }
          }}
          placeholder="Describe what you verified, excluded, or need clarified."
          className={`w-full text-sm rounded-lg p-2.5 bg-white focus:outline-hidden focus:ring-2 ${feedbackInvalid ? 'border border-rose-400 focus:ring-rose-300' : 'border border-neutral-300 focus:ring-blue-200'}`}
        />
      </div>

      <p className="text-sm text-neutral-600">Unselected suggestions never become tasks. You do not need to assign every suggestion a date.</p>
      {decisionError && <Alert type="error" title="Decision not saved" onDismiss={() => setDecisionError(null)}>{decisionError}</Alert>}

      {/* Decision Action Buttons */}
      {isEditing && <p className="text-sm text-amber-800">Save or cancel your edits before recording a decision.</p>}
      <div className="proposal-decision-actions interaction-review-decisions">
        <button
          disabled={isSubmitting || isEditing}
          onClick={() => handleDecision('REJECT')}
          className="px-3 py-1.5 text-sm font-medium text-rose-700 hover:bg-rose-50 border border-rose-200 rounded-lg transition-colors flex items-center gap-1"
        >
          <XCircle className="w-3.5 h-3.5" />
          <span>Reject Proposal</span>
        </button>

        <button
          disabled={isSubmitting || isEditing}
          onClick={() => handleDecision('CLARIFY')}
          className="px-3 py-1.5 text-sm font-medium text-amber-800 hover:bg-amber-100 border border-amber-300 rounded-lg transition-colors flex items-center gap-1"
        >
          <HelpCircle className="w-3.5 h-3.5" />
          <span>Request Clarification</span>
        </button>

        <button
          disabled={isSubmitting || isEditing}
          onClick={() => handleDecision('APPROVE')}
          className="px-4 py-1.5 text-sm font-semibold text-white bg-blue-600 hover:bg-blue-700 rounded-lg transition-colors flex items-center gap-1.5 shadow-xs"
        >
          {isSubmitting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />}
          <span>Approve summary{tasks.length > 0 ? ` & ${tasks.length} task${tasks.length === 1 ? '' : 's'}` : ''}</span>
        </button>
      </div>
    </section>
  );
};
