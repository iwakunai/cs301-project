# Demonstrate the CRM locally

Updated 8 October 2026. Use the files in `../demo-pack/`; open its `INDEX.html` to preview documents and play recordings. Everything is synthetic. File labels are test inputs, not identity verification or successful provider results.

## Before presenting

Start from the project folder with `docker compose up -d`. Open http://localhost:3000 and the local email inbox at http://localhost:8025. If an old session is rejected after the reset, refresh and log in again. For a repeatable clean start, read `DEMO-DATA-RESET.md` before running the deliberately destructive `python scripts/local/reset-demo-data.py --execute-local-reset`.

Local staff accounts use `LocalOnly!301` and the current six-digit code from `docker compose exec api python -m app.auth`. A code can be used only once per account per 30-second step. These are published local fixture credentials, never AWS credentials.

| Sign in as | Clients available for the demo |
|---|---|
| Sarah: `sarah.jenkins@staff.scroogebank.internal` | Amelia Tan, CL-2026-0204; Priya Raman, CL-2026-0206 |
| Wei Ming: `weiming.tan@staff.scroogebank.internal` | Daniel Lim, CL-2026-0205; Lucas Wong, CL-2026-0207 |
| Admin: `marcus.lee@staff.scroogebank.internal` | Staff management, import operations and audit; financial/evidence/AI access is restricted |
| Root: `jane.root@staff.scroogebank.internal` | Administrator management; not a client financial user |

All four clean-seed clients start UNVERIFIED/INACTIVE with risk awaiting review. Later genuine uploaded, reviewed and manually verified demo outcomes are retained; consult the dated receipt instead of assuming the seed verified them. The reset does not fabricate uploaded originals, recognized text, AI proposals or review decisions. The actual scheduler may import source data after startup.

## 1. Show the common path

Sign in as Sarah. Open Amelia and explain the common boundary: browser → Core API → authorized client records. Refresh the page to show persisted state. Sign in separately as Wei Ming and show that Amelia is not in his directory; direct access must also be denied by the server. Do not change ownership merely to bypass the demonstration's permissions.

## 2. Show document processing and human review

Use Priya for a fresh onboarding flow. In Evidence upload her `01-passport.png` as **PASSPORT**, and `02-proof-of-address.png` as **PROOF_OF_ADDRESS**, using the files in the folder labelled with her client ID. Wait for actual document jobs. Open the saved originals and compare recognized candidates against the document and profile.

Enter source of funds **Employment salary**, source of wealth **Salary savings**, and appropriate declarations. Resolve every required candidate explicitly. Approval is a separate Agent action; uploading or OCR completion must not silently verify the client. Manual client verification in the core feature is also a distinct operation. See the pack README for the exact supporting bank-statement/payslip filenames and upload categories.

For the contradiction scenario use the separately labelled conflicting proof of address for **Amelia**, not a random different client's document. Inspect mismatch findings and reject or explicitly resolve the conflicting candidate with a reason. To test a new evidence cycle after closure, use the controlled reopen action; earlier decisions must remain in history.

## 3. Show meeting recordings and voice memos

Use Amelia's Interactions tab for Amelia's meeting or client-request memo. Use Priya's record for her Agent-note memo and Lucas's record for his ambiguous memo. WAV is widely playable; WebM is smaller. Wait for actual transcription, then compare its text with the accompanying reference transcript. Synthetic speech may still be misrecognized.

Request AI analysis after text is available. The local model proposes structured information; inspect quotes, commitments, ambiguity and dates. Edit or reject errors, then approve deliberately. Inspect the approved interaction and any tasks created through the decision. The ambiguous memo deliberately asks for a relative follow-up date: the Agent must clarify it rather than treating an invented date as a fact. Task dates in this pack are scenario fixtures and need adjustment if presenting later.

Optional: record a microphone memo in the browser to prove that a genuine recording is uploaded, rather than substituting a prerecorded transcript.

## 4. Show messages and attachments

Use **Simulate inbound message** in Interactions. Select email or mock WhatsApp, copy the corresponding supplied text, and attach a supplied small document if needed. These operations exercise local message normalization and private upload processing; they do not contact real email recipients or WhatsApp users. Raw `.eml` examples are reference MIME inputs for the API, not files the UI promises to accept as ordinary evidence.

Repeat an identical message through the duplicate-safe API example to test replay. Editing a payload while reusing its message identity should fail. The message adapter's attachment limit is smaller than the ordinary 20 MiB evidence-upload limit; use direct evidence upload for larger files.

## 5. Show imported account data

Sign in as Admin and open Ingestion Runs. Import a completed date, preferably the previous Singapore day. The independent source serves the exact manifest and bytes; the worker validates them and applies balances/transactions. Return to the owning Agent to view the account. Admin cannot view balances merely because Admin started the import.

Source JSON in the pack is a reference/test export, not an arbitrary upload capability in the UI. Duplicate imports should not duplicate source transactions. The CRM does not move money. The runtime retains two seeded account identifiers so the supplied source rows have valid account ownership.

## 6. Show KYC, notifications and audit

In KYC first record all six explicit Agent factor determinations with provenance. Request the prototype risk suggestion, confirm or override with a reason, record contact, and separately record an actual response. Complete F2 manual verification separately from F5 evidence approval before treating the profile as verified. Email acceptance alone is not a response. Demonstrate HOLD and resolution if relevant. Complete only after current evidence and required decisions permit it.

Edit a client and check the resulting email in Mailpit. For reminders, create an authorized task with an appropriate due date, enable its reminder, and wait for the sweep. Read delivered reminders rather than assuming the checkbox proves delivery. Use Admin's audit view to inspect recorded actions and outcomes.

## 7. Show deliberate failures

Use the invalid-bytes example to demonstrate rejection of a falsely labelled image. Try a stale version or conflicting evidence decision to show safe refusal rather than overwrite. Do not promise antivirus detection: invalid format checks are not malware scanning. Record provider failures and use the supported retry/review path; never replace a failed provider result with a fake successful result.

## What this demonstration proves

It can demonstrate local authorization, persistence, exact original bytes, actual OCR/transcription, local model proposals, durable jobs and human decisions. It does not certify Cognito, IAM, Aurora Data API, S3/KMS, SQS, cloud provider callbacks, full-load five-second response, failover, banking compliance or the USD400 AWS budget. Follow `AWS-MIGRATION.md` for the staged cloud plan and its separate acceptance gates.


Read FOLLOW-UP-TASKS-WALKTHROUGH.md for draft dismissal, dated-task removal, saved task editing/dismissal/history/restore and internal reminders. Restore keeps alerts off until explicitly enabled with Edit.
