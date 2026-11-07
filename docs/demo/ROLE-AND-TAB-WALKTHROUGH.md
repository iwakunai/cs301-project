# What each workspace and client tab is for

Reviewed against the running local application and actual source on 9 October 2026. This guide explains the current build. AWS provider and load acceptance are still separate migration work.

## Start with the person signing in

An Agent works with their currently assigned clients. An Operations Admin manages Agents and operational oversight. Root Admin manages Operations Admins. These are separate responsibilities; Root does not automatically inherit access to client finances. Root can open the audit log and sees every event; the Operations Admin audit view hides events performed by, or targeting, a Root account.

| Role | Workspace pages | Purpose |
|---|---|---|
| Agent | My dashboard | A starting point for client status and follow-ups. Current counters cover the first ten assigned clients, not an unrestricted bank-wide total. |
| Agent | My clients | Search and filter the Agent's current portfolio, create clients, then open their seven client sections. |
| Agent | Data imports | Inspect source import information limited to currently owned client rows. |
| Operations Admin | Agent management | Create/manage Agents, request recovery emails, and deactivate departing Agents with safe portfolio reassignment. |
| Operations Admin | Client directory | Read client identity, verification/status and assignment. No financial records or private feature decisions. |
| Operations Admin | Audit log | Inspect sanitized records of operations and outcomes, including protected audit queries themselves, excluding Root account activity. |
| Operations Admin | Data imports | Inspect import progress, counts and permitted rejection details without client balances or raw evidence. |
| Root Admin | Admin management | Create/manage Operations Admin accounts. Root's own account is protected from changes in this workspace. |
| Root Admin | Audit log | Inspect all sanitized audit records, including Root's own activity and Operations Admin actions. |

The menu hides unavailable pages. A manually entered URL now shows a clear role restriction rather than an empty screen. Backend authorization is still necessary: hiding a tab alone is never the security boundary.

## Accounts and Transactions: why both exist

**Accounts answers: what accounts does this client have?** It lists account identifiers/types, currency, branch, status and the most recently imported balance snapshot. It also contains Feature 2's account lifecycle controls. Opening a new account record requires verified client identity. Closing an account requires the server's current zero-balance/freshness checks; a browser display of zero is not sufficient.

**Transactions answers: what activity was recorded in a particular account?** Choose a linked account and inspect its imported credits, debits, fees or interest, with booking/value dates and status. Filters help narrow the history. The Transactions action on an Accounts row selects that same account in the Transactions section.

These sections also make Feature 3 visible to the Agent. The daily mock banking export supplies transactions and balance snapshots. Locally, an independent HTTP source supplies a manifest and exact file bytes, and a worker validates/imports them. The planned AWS path uses the independent source API, CRM raw S3 staging and ingestion workers. The browser retrieves authorized records through Core; it does not read a source S3 bucket directly.

Example from the current synthetic demo:

1. Open Amelia's Accounts section: `ACC-DEMO-0204`, checking, SGD, imported balance SGD25,000.
2. Click the Transactions action on that row.
3. The selected account is the same account; its synthetic credit appears with the source reference and booking date.
4. Filter to Debits: the UI says no transactions match those filters, rather than implying that no history exists at all.

An account balance snapshot and a transaction's booking date are different facts; their displayed dates can differ. The existing demo export contains fixed transaction booking dates and date-specific balance snapshots. Do not describe this fixture as a complete live banking ledger. Reconciliation quality, source completeness and freshness under failure/load need further acceptance.

The CRM cannot send money, make payments or insert a browser-generated transaction. An initial-deposit declaration in the account form records what was declared; it does not deposit funds or replace the authoritative imported balance. The pre-existing synthetic demo account can be visible even while Amelia's profile remains unverified; that does not permit opening a new account without verification.

## The seven client sections

| Section | What staff do | Why it is separate |
|---|---|---|
| Overview | Inspect/edit approved profile details and complete manual identity verification. | Feature 2's authoritative client record and lifecycle, not an AI draft. |
| Accounts | Inspect linked account records/status and balance snapshots; use guarded account opening/closure. | An account is a financial relationship, distinct from individual activity records. |
| Transactions | Select a linked account and filter imported monetary activity. | Feature 3's transaction history, distinct from the account's current snapshot. |
| Interactions & AI | Capture meeting audio/notes/inbound messages, inspect transcript/source, and review AI proposals. Explicit approval commits the summary and selected task proposals. | Feature 4's conversation workflow. A draft is not an approved relationship record. |
| Documents & Onboarding | Register/upload originals, record funds/wealth declarations, compare OCR candidates and resolve evidence findings. | Feature 5's evidence workflow. Approval does not automatically verify or activate the client. |
| KYC & Risk | Review current deterministic risk factors, confirm classification, record contact and actual responses separately, then complete or hold periodic review. | Feature 6's ongoing review workflow. Unknown factors are not a confirmed LOW classification. |
| Follow-Up Tasks | Create/edit staff actions and dates, start/complete/dismiss tasks, and inspect history/reminders. | The execution view for staff follow-ups, including tasks selected from Feature 4 and manual tasks. Reminders notify staff, not the client. |

These sections are not seven sequential steps that must always be completed in order. They share client data while preserving distinct workflows and outcomes. Feature 6 may reuse approved Feature 5 evidence, as confirmed in the project decisions. Uploaded conversation content does not prove that documents mentioned in that conversation were actually uploaded or reviewed.

## A sensible walkthrough

Start in Overview to identify the client and inspect verification. Visit Documents & Onboarding to review the actual supporting files and declarations. Return to Overview for the separate manual-verification decision when appropriate. Use Accounts and Transactions to understand imported account information. Use Interactions & AI when recording a conversation, then select only useful, reviewed follow-up proposals. Manage those actions in Follow-Up Tasks. Use KYC & Risk for current factor review and periodic contact/review, without treating an email acceptance as a client response.

The current Amelia state is UNVERIFIED/INACTIVE, evidence missing, and risk awaiting review. One meeting has been approved and one dated follow-up exists. That approved conversation does not fill her document checklist or complete KYC. This UI review preserved those records.

## What was actually checked

Actual synthetic Agent, Admin and Root sign-ins; all seven Agent client sections; account-to-transaction selection and transaction filtering; staff search/forms; Admin read-only overview and financial-route denial; audit pagination/filtering; import details; Root protection and denied client/audit routes; desktop and phone layout inspection. Staff creation/deactivation/recovery delivery were not committed in the user's running demo during this review. Isolated regression tests cover server behavior separately.

See [the review and issue register](../archive/local-acceptance/Role-UI-Review.md), [test receipt](../archive/local-acceptance/Role-UI-Receipt.json), [follow-up guide](../changes/FOLLOW-UP-TASKS-WALKTHROUGH.md) and [maintained migration plan](../aws/AWS-MIGRATION.md). This is scoped local acceptance, not a claim that every input/state, physical phone, full project load or AWS security behavior has passed.
