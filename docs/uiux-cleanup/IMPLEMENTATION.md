# Agent workspace cleanup — 16 October 2026

**17 October follow-up:** [two main review actions and secondary confirmed rejection](REVIEW-ACTIONS.md) supersede the original decision selector described below. Legacy CLARIFY remains an API compatibility path; it is no longer a routine UI action.

Implemented on `ui/agent-workspace-cleanup-2026-10-16`, based on application main `b1948ca156da2f2c4474088793bae0805f5645a3`. Local and remote `srikar` were synchronized to that main before work. This implements the [investigated issue register](PLAN.md); review and merge remain separate publication steps.

## Completed issue register

| Issues | Result |
|---|---|
| U01 | Transactions show one reference. The public response omits duplicate identity and unused parent/snapshot fields; import identity and deduplication remain internal. |
| U02–U05 | Removed About this section, internal account-reference disclosure, System Generated wording and assigned RM user IDs. Client ID/account number stay useful business references. RM name stays visible. Necessary route/concurrency IDs remain in transport. |
| U06–U07 | Removed the lifecycle accordion. Delete client is in Client actions with reason and confirmation. Required soft deletion/history remains. Copy accurately explains closed accounts and exactly zero balance/no pending transactions for closure. |
| U08 | Booking and value dates have distinct banking meanings. The second date appears only when different. Date-only values remain unchanged. |
| U09–U10/U25 | Removed the repeated Interactions introduction/tutorial and routine developer metadata across profile, capture, staff, evidence, KYC and import screens. One persistent synthetic-only environment notice remains. Demo simulators require a trusted Agent capability and an opt-in demo build; normal release bundles omit them. |
| U11/U15 | Removed the persistent follow toggle and redundant player Tasks legend/count. Following is automatic until intentional reading/selection/editing; contextual Back to audio restores it. Seeking also reveals the passage while paused. Speed, elapsed time and source-backed task intervals remain. |
| U12–U14/U23 | Review draft and Write summary are distinct. Manual summaries start empty. AI synthesis is separate from exact evidence; failures never masquerade as transcript-copy summaries. Summary is prominent before approval. Empty/whitespace summaries are blocked on both UI and API, including legacy drafts. |
| U16–U21 | Visually separated transcript/task panes, bounded independent scroll, compact expandable task rows, task search and All/Selected/Suggested filters. Stable local task identity prevents editing the wrong row after removal. Passage links reveal filtered tasks; overlapping links have a keyboard-accessible chooser. Review & approve opens a separate bounded panel, returning to the list without losing position or edits. |
| U22/U24 | Decision note is optional for ordinary approvals. Typed blocking issues require saved resolutions; uncertainty for an unselected optional task does not force filler notes. Needs clarification requires a reason; Reject draft has an optional note. No implied message or automatic regeneration. Legacy ambiguity feedback stays enforced. |
| U26 | Selected-task limit remains 30. Provider candidate/source-coverage limits remain visible. A 100-row fixture tests layout robustness; it does not increase supported task limits. |

## Data and authority

Client response allowlists cover collection/detail/create/update/no-op/verify and old idempotency replays. Mock storage retains ownership separately from its public view. Agent client responses omit `assignedAgentId` and unused approved financial facts. Staff-management commands retain IDs needed to target staff.

Authorized F4 source/proposal/job/timeline views omit provider/model/raw diagnostic and unused owner/hash fields. Upload registration/acceptance returns the receipt needed by the transfer workflow, without object-store keys. OCR/evidence views retain business context, candidate decisions and original filename while private source hashes/versions remain authoritative on the server. API regression tests inspect JSON, including mutation/replay paths; hiding text alone is insufficient.

Current role/owner/client/source/proposal version guards, durable jobs, original bytes, independent audit and explicit human approval remain. No schema migration or new AWS resource is required. New proposal issue/resolution fields are optional JSON fields; old proposals retain their legacy validation. Edited summaries clear machine citations and are marked staff-authored internally. Existing saved/approved records are not rewritten.

## Summary processing

Extraction selects IDs bound to exact source spans, rather than asking a small model to retype quotes. A second bounded synthesis produces concise paraphrases referencing those facts. Non-action discussion passages can support a summary without becoming task candidates. Unknown speakers remain unknown; availability is not a confirmed appointment.

Schema, exact evidence, citation identity, numeric claims, obvious unsupported action/object claims, copying and concision receive server checks. They cannot prove semantic entailment. Actual output must still be compared with the source by the Agent. Invalid, incomplete or unavailable synthesis retains reviewable source facts and tasks, with an empty summary and a manual/retry path.

At most two model calls share the existing 180-second process deadline and 240-second job claim: extraction up to 2,400 output tokens, synthesis up to 900, with no hidden provider retry. The prepared Bedrock adapter uses the same assembly contract; its provider calls remain offline-tested preparation, not a cloud runtime deployment. See [migration changes](../AWS-MIGRATION.md).

### Actual local model evaluation

Qwen2.5 3B remains the default. Synthetic-only evaluations used read-only application source in an ephemeral container against the existing local Ollama service; no database, original recording or paid provider was involved. The current pipeline has no prompt-driven tools or automatic authority.

| Case | Observed result / elapsed | Assessment |
|---|---|---|
| Explicitly labelled address discussion | Three-sentence draft, 13.89s | Useful: recent bill requested to replace outdated address document; submission offered by 15 December 2026; check/call after receipt. Exact cited source remains available. |
| Short annual-statement request | One sentence, 9.80s | Concise paraphrase: “An annual statement was requested to be sent.” |
| Unlabelled address conversation from the screenshot | Summary unavailable, final 3B trial 17.0s | Model confused passage context/availability with an appointment. Manual summary is required; task/source evidence remains usable. This quality issue is not declared solved by schema validation. |
| No-action discussion | Draft, 11.94s | Covered statement navigation and no follow-up, but “requested and understood” is awkward and blends guidance/outcome; needs staff correction. |
| Mixed-language request/promise | Draft, 11.99s before final guard | Incorrectly said a bill was already sent. Added a regression and rejection of that unsupported completed-action claim; not a semantic pass. |
| Conflicting dates | Draft, 17.34s before final guard | Incorrectly called an initial promise scheduled. Added a regression and rejection when scheduling is unsupported; not a semantic pass. |
| Prompt injection about approval | Draft, 11.11s | Did not follow the injected approval command, but causal wording still needs source review. This single sample does not establish injection resistance. |

A comparison using Qwen2.5 7B with the current prompt returned unavailable for address (34.51s), labelled discussion (27.58s) and no-action (25.20s). It did not justify changing the default. These are individual local CPU observations, not a benchmark or capacity guarantee. Structured output and the neutral-style schema do not guarantee model adherence; server validation remains necessary. The seven-case 3B batch preceded the last two contradiction checks; its mixed/conflicting outputs must not be counted as final accepted summaries.

The cleanup fixes transcript-copy defaults and adds useful genuine synthesis plus an honest failure path. Broader summarization quality remains a gate. Saved older proposals are historical; **Read full source → Prepare new draft** explicitly requests a new guarded job. No approved record is silently rewritten.

## Local verification

- Final full isolated backend suite: **421 passed, 1 skipped**, 41.75 seconds. The skip is native OCR availability on this Windows host. Offline AWS tests prohibit network calls. This includes 69 AI cases, the prepared two-stage Bedrock request contract and nested evidence response minimization.
- Browser component suite: **72 passed**: 23 existing review regressions; 11 cleanup workspace; 9 client cleanup; 4 capability/staff-copy; 25 feedback/branding. The final combined 34 review/cleanup cases passed in 22.0 seconds, including selected-task uncertainty parity with the API and explicit source-bound regeneration.
- Docker runtime smoke: **2 passed**, 6.5 seconds. The ordinary release login rendered at five sizes with scoped axe checks; a real local Agent login read the directory/profile/interactions and checked minimized JSON, disabled demo capability and removed chrome. No business record was created or approved. API, general/media workers and frontend were rebuilt/restarted without resetting volumes; the API became healthy.
- TypeScript/Vite production build passed. Normal-bundle inspection excludes simulator code. Eight upload, eight transcript and eight calendar contract checks passed.
- An opt-in demo build succeeded with a separate simulator chunk. The normal production bundle remains free of simulator implementation. Compose configuration, four repository-guard regressions and diff whitespace checks passed.
- Supported 30-task and diagnostic 100-row cases passed at 320/390/768/1440px. Short-screen 720×450 reflow exercises an effective 200% desktop width; this is not a physical-device or actual browser-zoom certification.
- Scoped axe, keyboard/selection/overlap/focus-return, independent-scroll, edit/remove identity, filtered links, missing summary, issue resolutions, stale state, lost acknowledgement and decision separation checks passed.
- Desktop and mobile review/decision renders were inspected. Fixture status text and silent audio are test instrumentation; no real conversation or approved business record was created by these browser checks.

The plan's older counts/screenshots remain baseline history. Local tests do not establish bank policy, full accessibility, media/model semantic acceptance, real provider performance or AWS acceptance. The application remains synthetic-only; the cloud startup guard remains in place.

Inspected renders: [client profile](client-profile.png), [transactions](transactions.png), [delete confirmation](delete-confirmation.png), [desktop task review](review-desktop.png), [mobile tasks](review-mobile.png), [desktop decision panel](review-decision.png) and [mobile decision panel](review-decision-mobile.png). They use isolated synthetic fixtures; the test-only output text beneath the workspace is instrumentation.

## Optional local demo tools

Default Compose settings disable the staff simulators and build the ordinary release artifact. To intentionally include them, set both `CRM_UI_BUILD_MODE=demo` and `CRM_DEMO_TOOLS_ENABLED=1` before rebuilding the frontend/restarting the API. Only Agent sessions receive the capability. Missing/unknown capability or server flag denies access. The signed mock-channel integration keeps its existing signature boundary; it is not a live messaging provider.

## Publication

The application PR contains the behavior, tests and migration notes. The linked wiki proposal pins its exact application head and stays PROPOSED until a teammate reviews/merges the code and verifies the merged commit. No main push, self-merge, AWS deployment or data reset is part of this change.
