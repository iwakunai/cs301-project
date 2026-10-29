# Feature 6 implementation update — 8 October 2026

This change implements the risk-policy portion of the latest uploaded Feature 4–6 brief. It keeps the selected Option 2 architecture: ordinary Feature 6 methods inside Core, with separate scheduled/background KYC work. It adds no Lambda, queue, bucket, OCR pipeline or AI risk classifier. Features retain distinct workflows and may share approved client data.

The review actually accessed the uploaded `dfb1c0e3-68f1-4e03-8676-642031dffe47/Pasted text.txt`, shared guidance/Feature 6 skill/role I dossier, current `features.py`, reconciliation code, KYC UI/types and existing feature tests. Some large guidance output was truncated; this is not a fresh full source or diagram certification. No AWS account, deployed permissions, native diagram images or browser was tested by this focused reviewer.

## What Feature 6 does

An Agent examines an existing client's verified information and records explicit factor determinations. The deterministic policy proposes a score and band; the Agent confirms or overrides with a reason. The configured band determines the next review date. The scheduled due sweep and KYC worker later create review work. Contact evidence, actual response, HOLD and completion remain separate states, and completion schedules the next cycle.

**It does not require newly processed documents for every periodic review.** The current completion guard requires the current onboarding record to be `APPROVED` and the client to be `VERIFIED`. Existing approved evidence satisfies this guard. When changed circumstances require new evidence, the Agent reopens the shared Feature 5 evidence workflow, processes/verifies that evidence, and then reconfirms risk. Feature 6 has no second OCR pipeline. This is consistent with the uploaded brief's distinction between initial verification and recurring KYC review.

## Explainable prototype rules

`backend/app/risk.py` now supplies `LOCAL-PROTOTYPE-2026.2`. These are project assumptions, not regulatory rules or a real PEP/sanctions/country-screening system.

| Explicit factor | Points | How it becomes known |
|---|---:|---|
| PEP indicator | 3 | Agent determination with evidence notes |
| High-risk geography | 2 | Agent determination; never inferred merely from nationality or country |
| Complex ownership | 2 | Agent determination from reviewed information |
| Multiple/complex wealth sources | 1 | Agent determination from reviewed sources |
| Material unresolved wealth discrepancy | 2 | Agent judges materiality and unresolved status; an OCR mismatch alone is insufficient |
| Important missing evidence | 1 | Agent determination, or an absent mandatory item in the current configured checklist |

Score 0–1 suggests LOW, 2–4 MEDIUM, and 5–11 HIGH. For example, PEP + complex ownership + multiple wealth sources gives 3 + 2 + 1 = 6, suggesting HIGH. The maximum is 11; the UI must not display `/100`.

Every manual factor is a literal boolean or unknown. Missing values, coercible strings such as `"false"`, stale input versions, an unverified client, missing Agent provenance and stale/future-dated determination dates remain **unknown**. Unknown is not evidence that a risk factor is absent. The result includes a known-factor score, provisional band, `isProvisional`, individual factor provenance and `missingOrStaleInputs`. Normal confirmation must fail until determinations are current; a LOW provisional suggestion is not a completed LOW assessment.

An absent mandatory original sets the missing-evidence factor to true even if an Agent sends false. Presence alone does not establish authenticity or statutory completeness. Manual determinations do not turn candidate OCR/AI output into authoritative evidence.

## Version and date contracts

The KYC record stores `riskInputs` with six booleans, `version`, `clientVersion`, `onboardingVersion`, `confirmedBy`, `confirmedAt` and `notes`. Core stamps actor/time/source versions; the browser cannot choose them. The proposal includes these versions and an `inputFingerprint` over the policy, current sources, interpreted values/provenance and interval configuration. Core re-evaluates before confirmation/completion and rejects stale or provisional proposals.

The risk-band confirmation itself updates the client version. Core must rebase that one legitimate self-write and its fingerprint, without losing the original Agent determination or pretending unrelated later profile changes were reviewed. Changing client information, onboarding state, factor determinations or policy configuration requires a fresh current factor assessment and risk confirmation.

| Configuration | Default | Meaning |
|---|---:|---|
| `KYC_REVIEW_DAYS_LOW` | 180 | Days from confirmation/completion for LOW |
| `KYC_REVIEW_DAYS_MEDIUM` | 90 | Days for MEDIUM |
| `KYC_REVIEW_DAYS_HIGH` | 30 | Days for HIGH |
| `KYC_RESPONSE_DAYS` | 14 | Deadline after first qualifying contact |
| `KYC_RISK_INPUT_MAX_AGE_DAYS` | 180 | Maximum age of a factor determination |

These are configurable prototype choices. Values must be integers 1–730. Invalid configuration fails explicitly. Core calculates dates from the policy; a submitted arbitrary future date must not replace that calculation. First qualifying contact anchors the response deadline once. Email acceptance is not mail-server delivery, client reading or actual response.

The policy calendar explicitly uses Singapore UTC+8, independent of a Docker/AWS host's timezone. UTC determination timestamps are converted to that calendar before checking age. Controlled `as_of` dates in tests remain explicit.

## Integration reviewed

The integrator added the following Core integration while this review was active:

| Endpoint / entry | Responsibility |
|---|---|
| `GET /api/v1/clients/{id}/kyc` | Existing distinct KYC workspace |
| `PUT .../kyc/risk-inputs` | Strict Agent determinations, source/version stamping, proposal and audit |
| `POST .../kyc/propose-risk` | Re-evaluate from saved determinations/current evidence |
| `PUT .../kyc/confirm-risk` | Current-source check, explicit reason, policy date, safe version rebase |
| `PUT .../kyc/complete` | Actual response, no HOLD, confirmed current risk, reusable approved evidence, policy date/history |
| `sweep_due` → durable KYC job → `execute_job` | Existing bounded, duplicate-safe due work with current-owner/state checks |

The focused review found the new signature wiring and fingerprint checks consistent with the module. Root owns Core/API, frontend integration, migration documentation, full-suite checks and browser evidence. This document is not a claim that those broader checks passed.

## Verification and remaining tests

Focused policy tests cover thresholds, the 6-point example, missing inputs, strict boolean handling, current client/onboarding versions, invalid/stale dates, unverified profiles, mandatory-original absence, deterministic fingerprint/version invalidation and configurable dates. Run from `backend`:

```sh
python -m pytest tests/test_risk.py -q
```

The policy reviewer ran **30 passing policy checks** after the final module change, plus **30 passing Feature 4–6 HTTP/domain checks** against the integrated Core adapter. The expanded positive domain case completes a second due KYC cycle using the same approved originals, with controlled time and no additional OCR job. These are deterministic local checks, not browser/AWS/regulatory acceptance.

Core acceptance must additionally prove cross-owner denial, strict API coercion rejection, factor edits invalidating confirmation, source/profile changes invalidating confirmation, override reason/policy dates, reuse of existing approved evidence without new OCR, duplicate due work, deadline anchoring, true response/HOLD/completion guards and UI unknown-state readability. Older positive tests must explicitly determine the factors before confirmation; silently making missing factors false to preserve a historical test would hide the new requirement.

Remaining real-AWS checks include Scheduler/SQS identities, SES feedback states, Data API transactions, independent audit protection and real concurrency/recovery. The local Mailpit acceptance path does not validate SES mail-server delivery or prove genuine non-response. No real bank account action occurs.

## Additional lifecycle corrections — 8 October 2026

The integration review reproduced three defects in disposable local state and corrected them within the existing Core/worker architecture:

| Before | Corrected behavior |
|---|---|
| A scheduled KYC task remained pending after its review completed. | The scheduled worker stores `activeReviewTaskId` and `activeReviewCycleVersion` on the review. Completion validates that exact link and closes that task, disables its reminders, and saves the review/history in the same transaction. An unrelated task with the same title is untouched. |
| A long-running review could fail completion because its earlier predicted next date was now in the past. | Completion calculates the next date from the Singapore completion day and confirmed band's configured interval. The submitted old planning date cannot replace or block this calculation. Confirmation still validates its policy-calculated date. |
| Automatic expiry had no recoverable protected audit record; KYC worker state changes lacked retained SERVICE provenance. | The trusted sweep and KYC/contact worker paths retain SERVICE actor/revision context in their domain transaction. Independent capture follows commit. Audit repair can later recover the original revision after capture failure. A rolled-back revision never becomes a successful audit event. |

The KYC read endpoint now projects stale source/policy/factor information as unconfirmed rather than displaying an outdated decision as current. It retains the prior confirmation for provenance and does not save a new version, rewrite history or audit a fictitious change during GET. The UI shows a pending next date until current factors and Agent confirmation exist. Calendar arithmetic uses Singapore rather than the browser's timezone. Lifecycle errors appear inside open dialogs, closed reviews disable further controls, and a non-anchoring contact is labelled “Did not anchor deadline” rather than assuming it was a retry.

The task linkage applies to newly created periodic review work. Historical tasks created before this correction have no invented cycle link; do not guess associations from their titles. If such local test records remain, review them explicitly rather than silently completing unrelated tasks.

The F6 implementer ran focused SQLite and isolated PostgreSQL regression checks, plus a TypeScript/Vite Docker build and 24 checks of the actual UI calendar function across UTC, Los Angeles and Singapore. New cases exercise bad cycle links, rollback after the task write, same-title unrelated tasks, delayed completion, independent audit outages, idempotent repair and rollback without fabricated audit success. Exact commands, source hashes and outcomes are in `local-acceptance/F6-Defect-Fix-Receipt.json`.

Root separately exercised the actual Daniel HTTP workflow using four previously approved originals, explicit factors, contact/response, HOLD and completion. Its receipt is `local-acceptance/F6-Runtime-Receipt.json`. These scripted decisions and contact notes are synthetic. The focused implementer did not perform an independent rendered/browser pass or a cloud run, and did not reset live demo data.
