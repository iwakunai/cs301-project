# Architecture → implementation checkpoint

## Latest runtime reset — 8 October 2026, 11:54 UTC

At the user's explicit “do it” instruction, the full local reset completed. The4demo clients are now UNVERIFIED/INACTIVE; uploaded originals, interactions, AI proposals, tasks, OCR/onboarding/KYC/decision/reminder state were cleared. Downloaded Whisper/Ollama model caches, code and demo inputs were preserved. A fresh scheduled synthetic import populated2transactions; this is expected. Fresh Sarah login and Amelia's empty Interactions & AI sources / approved timeline0 were visually verified. Current receipt: canonicalapp docs/archive/receipts/Demo-Reset-Receipt.json; screenshot docs/archive/local-acceptance/screenshots/23-full-reset-empty-interactions.jpg. Earlier Daniel/Amelia completed workflow receipts/screenshots are now historical execution evidence, not live prepared outcomes. No AWS reset/deletion occurred.



8 October 2026, current integrated local implementation. This supersedes earlier same-day statements that typed F5 evidence and six-factor risk inputs were absent. Local code exists; AWS deployment does not. The Option2 diagram/resource allocation is unchanged.

## Actual source and evidence scope

The primary agent and feature/Core/migration reviewers inspected the Python/TypeScript implementation, scoped tests, Docker build output and actual runtime receipts. The primary agent operated the visible local application and captured real screenshots. Reviewer checks are attributed by scope; not every historical named role independently approved the result. Files contain explicit context; they do not install tools or transfer hidden agent state.

## Current implementation

| Area | Current local behavior | Remaining qualification |
|---|---|---|
| F1 | Staff hierarchy, local password/TOTP sessions, active-role controls, disable/reassignment and recovery | Cognito/cloud events and policy/IAM acceptance not built |
| F2 | Versioned owner-protected client/account CRUD and separate manual verification | Full requirement/load acceptance and real cloud runtime remain; no money movement |
| F3 | Independent HTTP source, manifest/hash/bytes, bounded≤1000-row import, numeric processing/rejection audit metadata | Durable multi-batch checkpoints and cloud source/repair adapters remain |
| F4 input | Notes, synthetic MIME/signed mock WhatsApp and real audio upload/Whisper → normalized source | Local chat is not live Meta/SES receipt; transcription does not diarize |
| F4 AI/tasks | Grounded drafts, human edit/clarify/dismiss/approve; saved task edit/dismiss/history/restore; internal reminders | Actual Qwen3b misclassifies some commitments/speakers; semantic quality remains unapproved |
| F5 |13categories; typed source-lined candidates; six selected wealth-source checklists; money/currency/period comparisons; original-based human decisions | Not authenticity/wealth/sanctions certification; actual OCR still needs corrections |
| F6 | Six explicit factor inputs, versioned policy/fingerprint, configurable dates, confirmation/contact/response/HOLD/reuse/history | Project assumptions are not bank-approved policy; live due-cycle/cloud assurance not complete |
| Shared | PostgreSQL records/revisions, durable local jobs, independent post-outcome audit repair, private originals and Mailpit | These are local substitutes, not DataAPI/SQS/S3KMS/ObjectLock/SES guarantees |

Clean seed clients are UNVERIFIED/INACTIVE with risk awaiting review. Stored compatibility MEDIUM is not a confirmed result. Amelia's actual approved meeting task does not verify her identity. Daniel's prepared evidence/KYC state resulted from actual original uploads and explicit test decisions under the earlier combined evidence/verification command—not fabricated seed success. The newest command now preserves F2 state and requires the separate Manual Verification workflow. Historical receipts describe the versions they exercised.

## All21 target functions are still accounted for

This map describes code reuse and missing deployment adapters, **not21 functions already defined or deployed**. The eight local containers are frontend, API, PostgreSQL, general worker, media worker, independent source, Mailpit and Ollama. Two worker lanes locally are a deliberate development arrangement; they do not merge the final per-function permission/event boundaries.

| Target function(s) | Local responsibility represented by | Remaining AWS work |
|---|---|---|
| Core API | `main.py`, `core.py`, `features.py`, auth/storage/import routers | HTTP envelope adapter, validated Cognito context; trusted lifecycle repair entry; one deployment for ordinary CRUD |
| Publisher | `jobs.py`, local `worker.claim()` outbox behavior | Actual SendMessage acceptance/publication, destination routing, prompt wakes and scheduled repair |
| Audit Capture/Reconciler | `audit.py`, independent capture/repair calls | Separate invocation/event contract and scoped permissions |
| Manifest | `source.py` manifest route | Separate source API AWS_IAM, Lambda and scoped private source S3 URL |
| Import Fetch/repair + Import Processor | `imports.py`, IMPORT worker | Distinct fetch/process event adapters and bounded persisted checkpoints |
| Email Adapter + signed WhatsApp Adapter | `features.py` MIME/webhook, `channel_demo.py` protected synthetic sender | SES receipt event; selected legitimate channel adapter; signatures/aliases/dedupe permissions |
| Transcribe Start + Transcript Result | AUDIO job + `media.py` and fenced source persistence | ProviderSTARTING/start receipt, immutable processing key, callbacks/result recovery; no long request waiting |
| AI Worker | AI job, `ai.py` and proposal persistence | Bedrock adapter/evaluation, IAM/model region/cost limits |
| Due Reminder + Reminder Worker | Local sweeps + REMINDER job | Trusted schedules, SQS invocation and stale/task/owner checks |
| Document Start + Document Result | DOCUMENT job, OCR/reconciliation | Textract token/start receipt, SNS/SQS completion, all-page results and scheduled recovery |
| KYC DueSweep + KYC Worker | F6 sweep + KYC_REVIEW job | Trusted Scheduler/SQS modes and version/policy checks |
| Notification Worker + SES Feedback Worker | SMTP worker; manual response route is **not** feedback worker | SES send/provider message identity and actual deduplicated feedback adapter |
| AuthAudit | Local auth/session capture | Real allowlisted provider event/checkpoint adapter, independent capture |
| Audit Writer | AUDIT job and digest file | Conditional protected S3 PUT + exact-version receipt and permissions |

The fixed target also retains11physical buckets,29queues,two APIs,ten schedules and Aurora writer/reader. Thirteen document categories do not create thirteen pipelines/functions. This checkpoint does not reprice or alter the fixed allocation. Updating a resource count requires architecture/manifest/cost review.

## Acceptance and next work

Read TEST-EVIDENCE.md and local-acceptance/Review.html for exact current execution scopes. Actual tests prove selected guards, original processing and workflow transitions; they do not prove every mock file, complete semantic AI quality or every browser/role requirement. The latest integration found and corrected pending-document evidence approval, separate F2 verification, stale-risk read projection, task/reminder preference and KYC lifecycle/audit issues; source/version-specific results remain recorded.

Open priorities: representative AI quality corpus; large-import checkpoints; risk-directory filtering of unconfirmed/stale stored bands; sustained mixed workload and rendered latency; full recovery/PII leakage; genuine cloud adapters/handlers/IaC/security/cost/teardown verification. Budget remains USD400 Weeks5–12 with zero Free Tier/credits and must be remeasured for current usage. Follow AWS-MIGRATION.md. No AWS deployment or destructive cloud cleanup occurred.
