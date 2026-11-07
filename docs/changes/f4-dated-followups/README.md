# Dated follow-ups — 15 October 2026

## Written notes - 6 November 2026 (PROPOSED)

On `fix/ai-task-detection-2026-11-06`, based on `030b8a1`. Live drafts gave no tasks because the task check in `ai.actionable` expected spoken wording such as "please" or "I will", and it dropped sentences Nova had picked correctly.

**The model's categories now decide.** A sentence Nova tags as a request or commitment becomes an optional task (`ai.model_task`), whatever its wording, unless one of these applies:

- **`DEADLINE` alone is not trusted.** The prompt defines it as any statement with a date, so such a sentence needs the code check.
- **A sentence also tagged `CONCERN` or `AMBIGUITY` is not trusted**, and also needs the code check. Nova tagged "Please stop calling me." as both a concern and a request.
- **Wording that is never a task** (`ai.task_excluded`): prohibitions, "don't want", "stop calling", "not to", "wants no", "no follow-up", "no further", "nothing further", "Client declined…" and a quote that is only a date.

**Code detection is the fallback** for dated sentences Nova did not pick. It accepts:

- **Third-person actions:** "Agent will call…", "Client to provide…", including a client name masked as `[CLIENT]`. Subjects are role words and `[CLIENT]` only.
- **Reported requests:** "Client asked Agent to send…", and "asked for", "requested", "wants" or "needs" followed by a named item such as a callback, statement, report or form.
- **First-person requests:** "I want to book a meeting…", "I'd like the statement…".
- **Bare instructions:** "Follow up with…", "Send…", "Reminder to chase…". A verb followed by a preposition reads as a noun, so "Call on 14 December went well." and "Email from the client…" are not instructions.

**Dates:** "the 11th of November" is accepted, and the `of` form needs an ordinal, so "page 2 of December statement" is not a date. A misspelt month never becomes a date. A date before the source was saved is not suggested. The existing guards for conditional, cancelled, tentative and relative wording apply to trusted tasks too.

`ai.split_actions` turns a sentence into one suggestion per action only when every clause is an action with exactly one date. "Client asked for a callback on 14 December and wants the statement by 15 December." gives two, and each quote stays an exact source slice. Anything less clear stays whole and asks the Agent to choose a date, including date ranges and "Send the statement on 14 December and the report on 15 December." A condition, cancellation or tentative word anywhere in the sentence, or a correction in the next sentence, still blocks the date.

**Limits:**

- **Wrong suggestions follow the model.** If Nova tags small talk or a finished action as a request, such as "Thanks for your help." or "Statement received.", it appears as a suggestion. With every sentence tagged a request, 47 of 51 sentences in the quality cases become suggestions. All stay optional and unselected until an Agent approves them.
- **Accepted false matches in the code check:** "Book value fell on 14 December 2026.", "I would like to stop the calls by 14 December 2026." and "I want to avoid a meeting on 14 December 2026." can become dated suggestions. `book` and `FIRST_PERSON_ITEM` were kept by the user's decision, to protect against Nova missing a booking.
- **Missed without the model:** a sentence naming a staff member ("Priya to send…"), "Check with the client on…", and any undated action.
- A request also tagged as a concern is dropped if it fails the code check.

`scripts/evaluate-ai-quality.py` now records each draft's tasks against the expected tasks in `ai-quality-cases.json`, because the Phase 2 run otherwise measures summaries only. The labels are agent-authored. Nova's accuracy on tasks is unmeasured until that run. Offline checks and six one-sentence Nova answers only; see [test evidence](../../project/TEST-EVIDENCE.md).

## What was wrong

The uploaded conversation explicitly mentioned a progress update by 14 December 2026 and a payslip by 15 December 2026. The old model schema allowed only three quotes per category. Plain transcripts have no verified speakers, so many promises compete in the same unattributed category. Also, quotes classified only as DEADLINE could not become optional follow-up suggestions. The date input already supported prefilling, but those missing actions never reached it.

## What changed

Model categories allow up to six exact quotes each, with 42 model facts overall. A bounded English source-date check recovers concrete dated actions omitted by the model, using exact source slices rather than paraphrases. Recovered suggestions are labelled separately. Dated candidates are prioritized, identical/subset quotes are deduplicated, optional suggestions are capped at 24, and coverage limits are visible. Summaries stay within the review API's 8,000-character limit.

Date recommendations fail closed for conditional, cancelled, negated, relative, conflicting, document-date or ambiguous pronoun context. An immediately preceding named-object sentence can support a bounded contiguous delivery question; it does not identify its speaker. This is conservative English pattern coverage, not complete conversational understanding. Unknown speakers remain unknown. No client fields or tasks are automatically approved or selected.

Recommended dates now appear in visible editable inputs on the suggestion cards. Undated suggestions keep their optional date form collapsed. Changing a recommendation does not create a task. The Agent must explicitly check the source, select a draft and approve the interaction.

## Verification actually performed

Two independent roles implemented and reviewed the backend correction. Focused AI/F4/local-extension checks: **57 passed**, with one existing Starlette/httpx warning. Cases include both missing December actions, deadline-only categories, source grounding, cancellation, conditions, document dates, pronouns, deduplication and bounds. Final integrated results are recorded in [test evidence](../../project/TEST-EVIDENCE.md).

Root inspected the actual rendered `AiProposalReview` component using a clearly labelled synthetic fixture with no live API/model. Both date inputs prefilled correctly. Native date-control keyboard editing changed 14 to 16 December; selecting the draft retained **2026-12-16**, while the second date stayed **2026-12-15**. Dismiss/undo on the second suggestion retained the first selected draft. No approval was submitted. A scripted date fill that changed the DOM without updating React was discarded as an automation artifact; native control editing established the actual behavior.

At a 390-pixel browser viewport, document content/client width both measured 375 pixels (scrollbar excluded); no horizontal overflow. The first fixture render lacked the app's base stylesheet; this test-harness error was corrected and the styled page was inspected again. These are scoped component checks, not a fresh live audio → model → database → approval demonstration.

Actual rendered evidence: [desktop](01-prefilled-dates.jpg), [phone](02-mobile-prefilled-dates.jpg). The development fixture is `frontend/tests/fixtures/dated-followups.html`; it is absent from the production entry graph. From `frontend`, start Vite on an unused localhost port and open that path. It uses page-memory mock saves and cannot approve a real interaction.

## Use the correction

Rebuild the backend workers and frontend only after checking out or merging the corrected code. Existing saved proposals retain their original output and reviewer changes. For an unapproved older draft, reject it if you want to discard that draft, then choose **Prepare a draft** on the existing source. This does not require uploading the recording again. An approved interaction is not silently regenerated. We did not reject, regenerate or reset anything in the shared demo during verification.

Actual Ollama/Bedrock semantic quality, other languages, longer cross-turn commitments and all provider-quality cases remain open. The AWS adapter tests must run against this shared assembly code; actual AWS services, runtime integration and deployment remain separate migration gates.
