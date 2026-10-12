# Feature 4 implementation and model review — 8 October 2026

The uploaded full Feature 4–6 brief is the governing specification. Features have distinct workflows and outcomes while sharing client data, approved evidence and infrastructure. This change retains Option 2 and the existing cloud resource allocation; it does not change the Draw.io topology or create a second document pipeline.

## Current correction: optional actions and date recommendations — 8 October 2026

This supersedes earlier statements that ISO-dated machine actions are automatically selected or natural month/day dates cannot be recommended. All extracted actions are now optional candidates; `proposedFollowUpTasks` starts empty. The existing historical `proposedUndatedTasks` field also carries dated candidates with optional `suggestedDueDate`, `dateProvenance` and `dateClarificationReason`.

A narrow source-grounded parser handles ISO and English named-month dates. Explicit years are recorded as source evidence. A missing year may use a timezone-aware captured timestamp's Singapore year only as a visibly labelled assumption; capture time is not a verified meeting date. Past yearless dates are not rolled into a future year. Tentative/relative/invalid/multiple dates and weekday conflicts require clarification. Date advice cannot establish speaker identity or consent.

A conservative action filter excludes generic remarks, courtesy/availability, vague bookkeeping and prohibition-only statements from task candidates; they remain in extracted summary facts. This does not prove complete semantic classification. The Agent can still correct the summary, edit a useful candidate, dismiss it without a date, or approve zero tasks. Ordinary source text must not create a task merely because it contains a date.

The frontend keeps candidate forms collapsed, displays any date recommendation, prefills an editable date field and keeps source/actor confirmation and final approval. Existing uploaded originals/proposals are retained unchanged; new processing uses this behavior. Five synthetic audio sets were regenerated with December 2026 dates and read by real local Whisper. Earlier audio receipts are archived by asset version.

## What changed

The previous model prompt often grouped several conversational turns into one request. Its task assembly discarded every useful action without an ISO date. That made natural meeting conversations appear to have no follow-up work.

`backend/app/ai.py` now asks for separate source-quote groups: concerns, requests, Agent commitments, client commitments, unattributed commitments, deadlines and ambiguities. Quotes must be short and exactly present in the minimized source. A model-generated paraphrase cannot become evidence: unsupported items are omitted and counted in a visible clarification warning. If no supported items remain, processing fails rather than supplying a fake result.

Plain Whisper transcription does not identify speakers. The application therefore leaves roles unknown and promises unattributed. A sole explicit `Agent:`/`Client:` line in a manually entered source can establish the proposed role, including when that label is inside the quoted span. Conflicting role labels stay unknown. A quote also classified as tentative/ambiguous cannot become a confirmed commitment. This checks source labels, not biometric identity or the truth of a manually written note.

Actions without a usable confirmed date now survive in `proposedUndatedTasks`. Each contains title, description, sourceQuote, sourceCategory, speaker, deadlineText and clarificationRequired. These are **candidates**, not saved follow-up tasks. The Agent must confirm the action, who is responsible and the calendar date before adding it to the dated task proposal. Client promises may justify an Agent follow-up to check receipt; the Agent must edit the action accordingly. Yearless dates such as “October 12th” and weekdays are not silently converted to a year/date. Repeated quote references do not generate duplicate undated action candidates.

The existing `proposedFollowUpTasks` contract remains: an explicit valid ISO date in a supported request/Agent commitment may produce a dated **proposal**. Only the existing human decision transaction can save an approved interaction/task. AI output still proposes no authoritative client fields. Ownership, source/client versions, durable jobs and post-outcome audit remain outside this provider module and must pass the integrated review.

## Actual provider results

These were real local Ollama calls over synthetic inputs, not fixture results. Temporary code was staged inside the running API container to exercise the provider without changing business records. Trials preceded the final small source-label/deduplication fixes; a current HTTP/browser run is a separate integration gate.

| Trial | Actual result | Scope/limitation |
|---|---|---|
| Qwen2.5 1.5B, complete actual Whisper meeting | 28.64 seconds; short grounded quotes and retained undated actions | Still missed promises and wrongly treated availability as a concern; semantic review failed |
| Qwen2.5 1.5B, shortened excerpt/grouped schema investigations | Exact-quote validation rejected unsupported output | No invented proposal or fixture replacement was saved |
| Qwen2.5 3B, diagnostic grouped output | 34.04 seconds; 18 raw extracted facts, four non-verbatim items | Diagnostic only; bypassed final assembly solely to inspect raw model defects; never an approvable CRM proposal |
| Qwen2.5 3B, complete actual Whisper meeting | 36.03 seconds; supported concerns/requests/promises/deadlines, five unsupported quotes omitted with warning | Improved coverage, but remaining request/concern/ambiguity category errors mean partial quality only |
| Qwen2.5 3B, explicitly labelled short synthetic note | 18.39 seconds; zero unsupported quotes; dates survived without invented calendar values | Still miscategorized some statements. Final source-label fix is separately covered by regression tests; this historical trial does not prove that final HTTP path |

Actual receipts are the full meeting trial (repository reference: `../demo-pack/long-meeting-ai-3b-receipt.json`), the labelled note trial (repository reference: `../demo-pack/labelled-note-ai-3b-receipt.json`), the 1.5B trial (repository reference: `../demo-pack/long-meeting-ai-quality-receipt.json`) and the diagnostic (repository reference: `../demo-pack/ai-3b-diagnostic-receipt.json`). They explicitly distinguish successful inference from semantic acceptance. The full meeting input is the actual recognized Whisper transcript, with its recorded source hash; speaker labels in the reference screenplay were not injected into the audio result.

The selected local default is Qwen2.5 3B, with an environment override available. This is a modest local quality improvement, not approval of its banking accuracy. Root measured approximately 15.4 GiB allocated Docker memory before the trial and pulled the official model into the model-cache volume. Model disk/memory, first load and concurrent OCR/transcription need measurement on each teammate's machine. The cloud Bedrock model remains a separate selection/evaluation; choosing a local model does not select a cloud model or change the AWS budget.

## Verified boundaries and remaining work

The scoped native run passed **16 AI/local-extension tests**, with one existing TestClient deprecation warning. These cover source-exact quoting, extra-field rejection, unsupported-only failure, partial-output warnings, source role attribution, relative-date preservation, no fabricated profile updates, tentative arrangements and task proposal behavior. A deterministic guard test is not evidence that a model understands every conversation.

Root integrates the review UI and HTTP gate: visible source facts and warnings, editable action/date candidates, an explicit ambiguity-resolution note before approval, and the existing version/owner restrictions. The integrated browser/HTTP receipt must demonstrate those behaviors before calling this workflow accepted. This document alone does not certify the UI or approval guard.

Remaining semantic work includes a balanced annotated corpus across note/email/mock chat/transcript channels, prompt-injection cases, long/mixed-speaker conversations, omitted actions, category precision, date attribution and model-repeatability measurements. Two meaningful provider inputs are not a full evaluation corpus. No autonomous commitment inference, complete diarization, bank-grade PII coverage or production model-quality acceptance is claimed.

Raw original audio/documents remain synthetic private local files. Prompt minimization is not complete anonymization or proof of S3/KMS encryption. Before AWS, preserve this proposal schema/grounding/clarification boundary in the Bedrock adapter, measure token/runtime limits, and rerun the same quality corpus against the allowed Singapore model. See [the maintained migration plan](AWS-MIGRATION.html).

## Reading/access receipt

This implementer accessed the entire current uploaded brief, canonical application AGENTS/README, current migration/implementation/test/review documents, `ai.py`, relevant worker/features/type/UI callers, actual meeting transcription/model receipts, root workspace AGENTS, START-HERE, decisions/resume/shared context, Feature 4 skill/locator, role G, Review 04 and the historical Feature 4 developer trace. Some large history outputs were truncated; historical documents are context rather than acceptance evidence. No architecture image was visually reviewed or edited in this scoped model change, and no cloud deployment was performed.

## Integrated review fixes before browser acceptance

The implementer subsequently reviewed the current proposal UI/HTTP decision path and found three workflow defects. These were fixed in `review_proposal` and `AiProposalReview.tsx` without changing other feature processing:

1. A CLARIFY decision changed the source's workflow version but left the proposal guarding the old version, preventing later editing/approval. The same transaction now advances that control reference while retaining `generatedSourceVersion` and the decision's before/after source lineage. It does not authorize changed source text: a later content/version change still fails as `STALE_SOURCE`. Whitespace is not accepted as clarification feedback.
2. An undated proposal previously offered only a checkbox/date. The Agent can now edit the follow-up action/description before saving it as a dated candidate, and can edit/remove existing dated task proposals. A client promise can therefore become an appropriate Agent action to check receipt rather than a misleading “I'll send…” task. Nothing is created as an authoritative task until approval.
3. Cancel previously left unsaved edited text visible, and approval could run while edits remained unsaved. Cancel now restores the last saved proposal; decision buttons remain disabled until edits are saved or cancelled. Saving a task/summary updates the guarded proposal version.

The resulting focused run passed **20 tests** across AI guards, local extensions and four new HTTP review regressions. The new regressions verify clarification→edit→approval with retained lineage, changed-source rejection, ambiguity feedback and draft tasks remaining unapproved, and whitespace-feedback rejection. Docker's frontend build passed TypeScript and Vite. The native `npm run build` initially could not find `tsc` because this canonical source folder had no native `node_modules`; the cached Linux Docker build performed the actual successful check. No native dependency-install success is claimed.

Root still owns the combined service rebuild and actual rendered browser review. Code/build checks alone do not constitute visual or whole-workflow acceptance.

## Follow-up reminder preference correction

The follow-up review found that Start/Restore implicitly enabled reminders, overriding a saved preference. The narrow frontend correction makes Start retain the task's existing reminder choice; Complete/Dismiss turn reminders off, and Restore from a completed/dismissed task leaves them off. The Agent can explicitly use Edit to enable reminders after restoring. Restore changes the same retained task rather than duplicating or hard-deleting it.

Proposal captions now distinguish dismissing an unselected undated suggestion from removing a selected dated task proposal through Edit Proposal. Both retain source evidence and require explicit approval before creating any new authoritative task. The task date cell uses no-wrap text after root's rendered screenshot showed the ISO date splitting across lines. Root owns verification of the deployed pixels and live controls; this scoped edit used no login, model job or data reset.
