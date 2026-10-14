# Dated follow-ups — 15 October 2026

## What was wrong

The uploaded conversation explicitly mentioned a progress update by 14 December 2026 and a payslip by 15 December 2026. The old model schema allowed only three quotes per category. Plain transcripts have no verified speakers, so many promises compete in the same unattributed category. Also, quotes classified only as DEADLINE could not become optional follow-up suggestions. The date input already supported prefilling, but those missing actions never reached it.

## What changed

Model categories allow up to six exact quotes each, with 42 model facts overall. A bounded English source-date check recovers concrete dated actions omitted by the model, using exact source slices rather than paraphrases. Recovered suggestions are labelled separately. Dated candidates are prioritized, identical/subset quotes are deduplicated, optional suggestions are capped at 24, and coverage limits are visible. Summaries stay within the review API's 8,000-character limit.

Date recommendations fail closed for conditional, cancelled, negated, relative, conflicting, document-date or ambiguous pronoun context. An immediately preceding named-object sentence can support a bounded contiguous delivery question; it does not identify its speaker. This is conservative English pattern coverage, not complete conversational understanding. Unknown speakers remain unknown. No client fields or tasks are automatically approved or selected.

Recommended dates now appear in visible editable inputs on the suggestion cards. Undated suggestions keep their optional date form collapsed. Changing a recommendation does not create a task. The Agent must explicitly check the source, select a draft and approve the interaction.

## Verification actually performed

Two independent roles implemented and reviewed the backend correction. Focused AI/F4/local-extension checks: **57 passed**, with one existing Starlette/httpx warning. Cases include both missing December actions, deadline-only categories, source grounding, cancellation, conditions, document dates, pronouns, deduplication and bounds. Final integrated results are recorded in [test evidence](../TEST-EVIDENCE.md).

Root inspected the actual rendered `AiProposalReview` component using a clearly labelled synthetic fixture with no live API/model. Both date inputs prefilled correctly. Native date-control keyboard editing changed 14 to 16 December; selecting the draft retained **2026-12-16**, while the second date stayed **2026-12-15**. Dismiss/undo on the second suggestion retained the first selected draft. No approval was submitted. A scripted date fill that changed the DOM without updating React was discarded as an automation artifact; native control editing established the actual behavior.

At a 390-pixel browser viewport, document content/client width both measured 375 pixels (scrollbar excluded); no horizontal overflow. The first fixture render lacked the app's base stylesheet; this test-harness error was corrected and the styled page was inspected again. These are scoped component checks, not a fresh live audio → model → database → approval demonstration.

Actual rendered evidence: [desktop](01-prefilled-dates.jpg), [phone](02-mobile-prefilled-dates.jpg). The development fixture is `frontend/tests/fixtures/dated-followups.html`; it is absent from the production entry graph. From `frontend`, start Vite on an unused localhost port and open that path. It uses page-memory mock saves and cannot approve a real interaction.

## Use the correction

Rebuild the backend workers and frontend only after checking out or merging the corrected code. Existing saved proposals retain their original output and reviewer changes. For an unapproved older draft, reject it if you want to discard that draft, then choose **Prepare a draft** on the existing source. This does not require uploading the recording again. An approved interaction is not silently regenerated. We did not reject, regenerate or reset anything in the shared demo during verification.

Actual Ollama/Bedrock semantic quality, other languages, longer cross-turn commitments and all provider-quality cases remain open. The AWS adapter tests must run against this shared assembly code; actual AWS services, runtime integration and deployment remain separate migration gates.
