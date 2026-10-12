import React, { useRef, useState } from 'react';
import { useApi } from '../../api';
import { AiProposal, InteractionSource } from '../../types';
import { Alert, Modal } from '../../components/UI';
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
    <div className="ai-proposal-review bg-amber-50/40 border border-amber-200/90 rounded-xl p-5 space-y-5 shadow-xs">
      {/* Header */}
      <div className="flex items-start justify-between gap-3 border-b border-amber-200/70 pb-3">
        <div className="flex items-center gap-2">
          <div className="w-7 h-7 rounded-md bg-amber-500 text-white flex items-center justify-center shadow-2xs">
            <Sparkles className="w-4 h-4" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-sm font-bold text-neutral-900 tracking-tight">
                Source extraction draft (v{proposalVersion})
              </h3>
              <span className="text-sm font-sans font-semibold bg-amber-200/80 text-amber-900 px-1.5 py-0.5 rounded">
                DRAFT PROPOSAL — NOT APPROVED
              </span>
            </div>
            <p className="text-sm text-neutral-600 mt-0.5">
              Review every suggestion against source: <span className="font-semibold text-neutral-800">{source.title}</span>
            </p>
          </div>
        </div>

        <button
          aria-label="Close proposal review"
          onClick={onClose}
          className="text-neutral-400 hover:text-neutral-700 p-1 rounded transition-colors"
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
      <div className="p-3 bg-white/80 border border-amber-200 rounded-lg text-sm text-neutral-600 space-y-1">
        <p className="font-semibold text-neutral-800">Human Disposition Requirement (Feature 4)</p>
        <p>
          AI-generated draft extractions remain strictly isolated from approved client relationship records.
          Approved summaries and follow-up tasks require your explicit decision. Suggested profile changes remain proposals; edit the client profile separately after verification.
        </p>
      </div>

      {/* Proposed Summary */}
      <div className="bg-white p-4 rounded-lg border border-neutral-200 space-y-2">
        <div className="flex items-center justify-between">
          <span className="text-sm font-semibold text-neutral-700">Proposed Relationship Summary</span>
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
            rows={3}
            value={summary}
            onChange={(e) => setSummary(e.target.value)}
            className="w-full text-sm border border-neutral-300 rounded p-2 focus:outline-hidden focus:ring-1 focus:ring-neutral-900"
          />
        ) : (
          <p className="text-sm text-neutral-800 leading-relaxed">{summary}</p>
        )}
      </div>

      {/* Grounded Source Evidence Quotes */}
      {proposal.provider && <p className="text-xs text-neutral-500">Provider: {proposal.provider}. This is a draft requiring your review.</p>}
      {proposal.structuredFacts?.length ? <section className="border border-neutral-200 rounded-lg p-4 space-y-3"><h4 className="text-sm font-semibold">Structured facts from the source</h4>{proposal.structuredFacts.map((fact, index) => <div key={index} className="text-sm"><strong className="text-neutral-700">{fact.category.replace(/_/g, ' ')}</strong><p className="mt-1 text-neutral-600">“{fact.quote}”</p></div>)}</section> : null}
      {proposal.ambiguities?.length ? <Alert type="warning" title="Clarify before approval"><ul className="list-disc pl-4 space-y-1">{proposal.ambiguities.map((item, index) => <li key={index}>{item}</li>)}</ul></Alert> : null}
      <div className="space-y-2">
        <span className="text-sm font-semibold text-neutral-700 flex items-center gap-1">
          <Quote className="w-3.5 h-3.5 text-amber-600" />
          Linked Source Evidence Quotes
        </span>
        <div className="space-y-1.5">
          {proposal.sourceEvidenceQuotes.map((quote, idx) => (
            <div
              key={idx}
              className="p-2.5 bg-neutral-50/80 border border-neutral-200 rounded text-sm font-sans text-neutral-700 italic"
            >
              {quote}
            </div>
          ))}
        </div>
      </div>

      {/* Proposed Profile Field Candidates */}
      <div className="bg-white p-4 rounded-lg border border-neutral-200 space-y-3">
        <span className="text-sm font-semibold text-neutral-700 block">
          Unapplied profile notes (not saved to the client)
        </span>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
          <div>
            <span className="text-neutral-500 block mb-1">Proposed Mobile Number:</span>
            {isEditing ? (
              <input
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
      </div>

      {/* Proposed Follow-up Tasks */}
      <div className="space-y-2">
        <span className="text-sm font-semibold text-neutral-700 block">
          Selected follow-up tasks ({tasks.length})
        </span>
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

      {savedProposal.proposedUndatedTasks?.length ? <section className="bg-white border border-amber-200 rounded-lg p-4 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h4 className="font-semibold">Optional follow-up suggestions</h4>
          {(savedProposal.dismissedUndatedTaskQuotes?.length || 0) > 0 && <button type="button" aria-expanded={showDismissedSuggestions} onClick={() => setShowDismissedSuggestions(current => !current)} className="inline-flex items-center gap-2 rounded-full border border-neutral-200 px-3 py-1.5 text-xs font-medium text-neutral-600 hover:bg-neutral-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600">
            <EyeOff className="h-3.5 w-3.5" aria-hidden="true" />
            {showDismissedSuggestions ? 'Hide dismissed' : 'Dismissed'} ({savedProposal.dismissedUndatedTaskQuotes?.length || 0})
          </button>}
        </div>
        <p className="text-sm text-neutral-600">Keep only useful actions. You can approve the summary with no follow-up tasks, or dismiss a suggestion without entering a date. A date extracted from the transcript is a recommendation you can change; saving here selects a draft task, and approval creates it.</p>
        {lastDismissedQuote && savedProposal.dismissedUndatedTaskQuotes?.includes(lastDismissedQuote) && <div role="status" className="fixed bottom-5 left-5 right-5 z-50 flex items-center justify-between gap-3 rounded-xl border border-neutral-200 bg-white p-4 text-sm text-neutral-600 shadow-xl sm:left-auto sm:w-[28rem]">
          <div className="min-w-0"><p className="inline-flex items-center gap-2 font-medium text-neutral-800"><EyeOff className="h-4 w-4" aria-hidden="true" />Suggestion dismissed</p><p className="mt-1 break-words">“{savedProposal.proposedUndatedTasks?.find(item => item.sourceQuote === lastDismissedQuote)?.title}”</p></div>
          <button type="button" disabled={isSubmitting || isEditing} onClick={() => dismissSuggestion(lastDismissedQuote, false)} className="inline-flex shrink-0 items-center gap-1.5 rounded px-2 py-1 font-semibold text-blue-700 hover:bg-blue-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600 disabled:opacity-40"><RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />Undo</button>
          <button type="button" aria-label="Close dismissal message" onClick={() => setLastDismissedQuote(null)} className="rounded p-1 text-neutral-400 hover:bg-neutral-100 hover:text-neutral-700 focus-visible:outline-2 focus-visible:outline-blue-600"><X className="h-4 w-4" aria-hidden="true" /></button>
        </div>}
        {savedProposal.proposedUndatedTasks.map((draft, index) => {
          const dismissed = savedProposal.dismissedUndatedTaskQuotes?.includes(draft.sourceQuote);
          if (dismissed && !showDismissedSuggestions) return null;
          const added = tasks.some(task => task.description.includes(`Source: ${draft.sourceQuote}`));
          return <div key={draft.sourceQuote} className={`rounded-xl border p-4 space-y-3 text-sm ${dismissed ? 'border-dashed border-neutral-200 bg-neutral-50/60' : 'border-neutral-200 bg-white shadow-xs'}`}>
            <div className="flex items-start justify-between gap-4">
              <div className="min-w-0 space-y-1.5"><span className="inline-block rounded bg-neutral-100 px-2 py-0.5 text-xs font-semibold text-neutral-500">{dismissed ? 'Dismissed suggestion' : 'Suggestion'} {index + 1}</span><p className={`break-words font-semibold leading-relaxed ${dismissed ? 'text-neutral-500' : 'text-neutral-900'}`}>{draft.title}</p></div>
              {!dismissed && !added && <button type="button" aria-label={`Dismiss suggestion: ${draft.title}`} title={`Dismiss this suggestion: ${draft.title}. You can undo or restore it.`} disabled={isSubmitting || isEditing} onClick={() => dismissSuggestion(draft.sourceQuote, true)} className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-neutral-200 bg-neutral-50 px-3 py-2 text-xs font-medium text-neutral-600 transition-colors hover:bg-neutral-100 hover:text-neutral-900 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600 disabled:opacity-40">
                {suggestionUpdate?.quote === draft.sourceQuote && suggestionUpdate.dismiss ? <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" /> : <X className="h-3.5 w-3.5" aria-hidden="true" />}
                {suggestionUpdate?.quote === draft.sourceQuote && suggestionUpdate.dismiss ? 'Dismissing…' : 'Dismiss this'}
              </button>}
            </div>
            {!dismissed && draft.title !== draft.sourceQuote && <blockquote className="text-neutral-600">“{draft.sourceQuote}”</blockquote>}
            {dismissed ? <div className="flex items-center justify-between gap-3 text-xs">
              <span className="inline-flex items-center gap-1.5 text-neutral-500"><EyeOff className="h-3.5 w-3.5" aria-hidden="true" />Dismissed{added ? ' · Selected task still remains; remove it using Edit Proposal.' : ' · Not selected as a task'}</span>
              <button type="button" disabled={isSubmitting || isEditing} onClick={() => dismissSuggestion(draft.sourceQuote, false)} className="inline-flex shrink-0 items-center gap-1.5 rounded px-2 py-1 font-medium text-blue-700 hover:bg-blue-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600 disabled:opacity-40"><RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />Restore</button>
            </div> : added ? <p className="text-emerald-700">Selected for approval. To change its date or remove it, use Edit Proposal above.</p> : <>
              <div className="flex items-center justify-between gap-3">
                <p className="text-neutral-600">{draft.suggestedDueDate ? `Recommended date: ${draft.suggestedDueDate} — review before saving.` : 'No clear deadline in the source. Leave this unselected, dismiss it, or choose a date if you need a task.'}</p>
              </div>
              <details className="rounded border border-neutral-200 p-3">
                <summary className="cursor-pointer font-medium text-blue-700">Make this a follow-up task</summary>
                <div className="mt-3 space-y-3">
                  {draft.clarificationRequired.length > 0 && <p className="text-neutral-600">Review: {draft.clarificationRequired.join('; ')}</p>}
                  {draft.dateProvenance && <p className="text-neutral-600">Date source: “{draft.dateProvenance.sourceText}”. {draft.dateProvenance.yearSource === 'EXPLICIT_IN_QUOTE' ? 'The year is stated in the source.' : 'The year is assumed from when this source was captured, not a verified meeting date. Check the year.'} You can change the recommendation below.</p>}
                  {draft.dateClarificationReason && <p className="text-amber-800">{draft.dateClarificationReason}</p>}
                  <label className="block">Agent follow-up action <input aria-label={`Clarified action ${index+1}`} maxLength={200} value={taskTitles[index] ?? draft.title} onChange={e => setTaskTitles(current => ({...current,[index]:e.target.value}))} className="w-full border border-neutral-300 rounded p-2" /></label>
                  <label className="block">Action description <textarea aria-label={`Clarified action description ${index+1}`} maxLength={3000} value={taskDescriptions[index] ?? draft.description} onChange={e => setTaskDescriptions(current => ({...current,[index]:e.target.value}))} className="w-full border border-neutral-300 rounded p-2" /></label>
                  <label className="block">Due date (editable recommendation) <input aria-label={`Confirmed due date ${index+1}`} type="date" value={taskDates[index] || ''} onChange={e => setTaskDates(current => ({...current, [index]:e.target.value}))} className="border border-neutral-300 rounded p-2 ml-2" /></label>
                  <label className="flex gap-2 items-start"><input type="checkbox" checked={!!checkedActions[index]} onChange={e => setCheckedActions(current => ({...current,[index]:e.target.checked}))} />I checked the source and confirmed this action, responsible person and date.</label>
                  <button disabled={isSubmitting || isEditing || !checkedActions[index] || !taskDates[index] || !(taskTitles[index] ?? draft.title).trim()} onClick={() => handleClarifiedTask(index)} className="px-3 py-2 bg-blue-600 text-white rounded disabled:opacity-40">Save task proposal</button>
                </div>
              </details>
            </>}
          </div>;
        })}
      </section> : null}

      {/* Feedback and decision errors stay beside the decision controls. */}
      <div className="space-y-2">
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
      <div className="proposal-decision-actions flex flex-wrap items-center justify-end gap-2 pt-4 border-t border-amber-200">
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
          <span>Approve Proposal &amp; Commit Records</span>
        </button>
      </div>
    </div>
  );
};
