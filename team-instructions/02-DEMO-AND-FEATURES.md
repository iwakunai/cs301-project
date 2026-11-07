# Demonstrate distinct workflows

Read the [15-minute runbook](../docs/demo/PROJECT-DEMO-PLAN-15-MINUTES.md), [input/KYC matrix](../docs/demo/INPUTS-AND-KYC-TEST-MATRIX.md), [follow-up walkthrough](../docs/changes/FOLLOW-UP-TASKS-WALKTHROUGH.md) and [role/tab guide](../docs/demo/ROLE-AND-TAB-WALKTHROUGH.md). Synthetic assets live in the source checkout's `Scrooge-CRM-Demo-Pack`; open its INDEX.html.

| Feature | Workflow and outcome | Control to show |
|---|---|---|
| 1 — Staff | Root manages Admins; Admin manages Agents | Exclusive roles, active staff and denied routes |
| 2 — Clients/accounts | Agent creates/edits/verifies profiles and permitted account lifecycle | Owner/version checks, unverified state and balance-dependent deletion refusal |
| 3 — Imports | Admin imports external-source transactions/balance snapshots; Agent reads permitted account data | Manifest/hash/status, separate source and Admin monetary-read denial; CRM cannot move money |
| 4 — Interactions | Capture note/audio/email/simulated chat; process source; review/edit/dismiss suggestions; approve interaction/tasks | Supporting quotes, editable dates, optional tasks and human approval |
| 5 — Documents | Upload original, OCR, reconcile declarations/candidates, inspect and decide | Missing/conflicting/low-confidence findings and exact lineage; OCR is not authenticity proof |
| 6 — KYC | Confirm explained prototype risk, contact, actual response, HOLD resolution and completion | Unknown is not LOW; email acceptance is not response; evidence/state guards |

Distinct features share client data. Approved evidence can be reused for periodic KYC. Evidence approval remains separate from manual client verification; neither an upload nor an AI approval verifies identity by itself.

Prepare genuine processed results through UI/API before class, retaining source IDs/hashes/job states. Keep a fresh client for live intake and a separate rehearsed KYC case. Never insert successful results into SQL. Suggested 15 minutes: 2 role/client, 1 imports, 3 documents/conflicts, 3 interactions/tasks, 2 KYC, 1 mail/audit, 3 architecture/buffer. Show pending/error status and return later instead of waiting silently for CPU jobs. Label recorded fallback as rehearsal evidence.

December meeting inputs include a progress update on 14 December 2026 and payslip on 15 December 2026. Explicit grounded deadlines should recommend editable dates. Tentative calls and generic remarks must not receive invented deadlines/tasks. Plain transcription does not prove speaker identity. Existing proposals are historical outputs; use a fresh proposal/source to exercise changed extraction, rather than rewriting approved records.

Expand a useful suggestion, check/change its action/date and save a draft task. Dismiss without a date; approving a summary with zero tasks is valid. Only explicit approval creates authoritative records. The latest scoped tests verified date prefill, editing 14→16, saving and dismiss/Undo plus a 390px layout; see exact receipts, not a whole-project sign-off.

Demonstrate matching evidence as the positive case and deliberately missing/conflicting evidence as refusal. A discrepancy invites review, not automatic fraud accusation. Risk weights/intervals are project assumptions, not approved bank policy. The local chat simulator does not prove live Meta/WhatsApp delivery.
