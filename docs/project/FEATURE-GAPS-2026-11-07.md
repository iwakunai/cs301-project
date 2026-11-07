# Feature gaps: what is not implemented - 7 November 2026

Which features, limits and acceptance items are **not** in place, checked against the code and the live AWS account. For deployment and activation state see [AWS status](../aws/AWS-STATUS-AND-NEXT-STEPS.md).

## Basis and scope

- **Scope.** The course brief is not in this repository. This uses the project's own scope, set out in [IMPLEMENTATION-PLAN.md](IMPLEMENTATION-PLAN.md): features **F1** staff lifecycle, **F2** clients and accounts, **F3** transactions import, **F4** interactions and AI, **F5** evidence and onboarding, **F6** risk and KYC, plus the shared **audit**.
- **Code.** Items 1 and 4 to 22 were read at branch `docs/update-readme-organise-docs` after merging `origin/main` `79d0860` (PR #38); that code is what `main` `04d5350` holds. This branch differs from `main` only by items 2 and 3 (`8c44266`), so `main` still has them as described in section 1. Code locations are given as `file:line` and will drift.
- **Live.** Read on 7 November 2026 at 06:40 UTC with read-only AWS CLI calls (the `itsa` profile); nothing was changed. Operator-reported tests are labelled **reported** and were not independently checked.
- **Not used.** The 8 October [issue register](IMPLEMENTATION-ISSUE-REGISTER.md) is too old for a current list: most of its "open" items were cloud gates that were closed afterwards.

## Result

All six features and the audit are **implemented and deployed** (items 2 and 3 below have since been built on a task branch but not deployed): every cloud Lambda handler is real (none still raises `slice not enabled`, `backend/app/lambda_handlers/_disabled.py:6`), and the frontend has a section for each area (`accounts`, `audit`, `clients`, `dashboard`, `interactions`, `kyc`, `onboarding`, `transactions`, `users`) with no placeholder or "coming soon" text. What remains is below.

## 1. Not built

| # | Gap | Feature | Evidence |
|---|---|---|---|
| 1 | **Failed sign-ins are not audited on cloud.** `auth-worker` only acknowledges and logs; no event source feeds `auth-q`. The only login audit is one `LOGIN_COMPLETE` when a session row is first created | F1, audit | `backend/app/lambda_handlers/auth_worker.py:1-6` |
| 4 | **Root or Admin cannot reset another staff member's password.** `AdminResetUserPassword` does not exist in the code. Staff use "Forgot your password?". Changing your own password does exist | F1 | `backend/app/cloud_security.py:84` (own account only); no admin reset in `backend/app/aws/cognito_admin.py` |
| 5 | **Imports over 1,000 records are rejected.** One transaction handles at most 1,000 rows, with no saved offset or multi-batch checkpoint. The demo data is far below this | F3 | `backend/app/imports.py:162` |
| 6 | **Real WhatsApp** is not integrated. The channel is a signed test webhook (decision D-CH3); no Meta Business integration exists | F4 | [channels decisions](../aws/slices/channels/DECISIONS.md) |

## 1a. Built on a task branch, not deployed

Items 2 and 3 were built on `feat/audit-async-capture-and-source-ip` (base main `04d5350`, **PROPOSED**: implementation commit `8c44266`, not merged, not deployed). The live account still behaves as described in the original rows until the rollout in the 7 November entry of [AWS-MIGRATION.md](../aws/AWS-MIGRATION.md) is approved and run.

| # | Was | Now (on the branch) | Evidence |
|---|---|---|---|
| 2 | **Asynchronous audit capture** was not built: Core captured in-process and the `capture` Lambda only repaired. | After a successful, revision-backed request Core saves the action, request ID and source IP on the revision's retained context (migration `0007`), then invokes `capture` once per revision with a references-only `REVISION` payload. `capture` writes the audit event, idempotent on the revision ID, and raises on failure so Lambda retries and then `capture-failure`. If the context save or the invoke is not accepted, Core captures in-process under the same event ID. Reads, denials, failures and conflicts stay in-process. `AUTH_CHECKPOINT` is still not built (it belongs to gap 1), and `capture` refuses it. | `backend/app/audit.py` (`dispatch_revisions`, `capture_revision`), `backend/app/lambda_handlers/capture.py`, `backend/migrations/0007_revision_audit_context.sql`, `backend/tests/test_async_audit_capture.py` |
| 3 | **Client IP** was `NOT_CAPTURED` on cloud. | Core records the viewer address (`ipSource` `EDGE`) only when the request carries the CloudFront-added `X-CRM-Edge-Key` that matches `EDGE_ORIGIN_KEY`; otherwise API Gateway's address (`API_GATEWAY`); never `X-Forwarded-For`. With no key configured it stays `NOT_CAPTURED`, which is also the rollback. | `backend/app/client_ip.py`, `tofu/workloads/edge.tofu`, `backend/tests/test_client_ip.py` |

Remaining limits: audit rows for successful changes become eventual (usually under a second) once deployed; `REPAIR` waits 5 minutes before touching a revision; direct calls to the API hostname still bypass CloudFront and WAF, so their IP is API Gateway's; the shared key is a weak secret by design (see [KNOWN-GAPS](../aws/slices/core-audit/KNOWN-GAPS.md) gap 3). Neither item has had any Lambda, IAM, CloudFront or Aurora acceptance, and the core-audit acceptance checks recorded against the current image digest need re-running on the new image.

## 2. Built, but limited on cloud

| # | Limit | Feature | Evidence |
|---|---|---|---|
| 7 | **AI drafts refuse input longer than one chunk** (422 `AI_INPUT_LIMIT`), so long meeting transcripts get no cloud draft | F4 | `backend/app/features.py:623`, `backend/app/aws/providers.py:136` |
| 8 | **AI summary retry is unavailable** (422 `AI_SUMMARY_RETRY_UNAVAILABLE`). Staff write the summary in the draft instead | F4 | `backend/app/features.py:677`, `backend/app/lambda_handlers/ai_worker.py:57` |
| 9 | **Viewing an S3 original works only for audio and document evidence.** Other S3-backed originals return 409 `ORIGINAL_VIEW_UNAVAILABLE` | F5 | `backend/app/storage.py:167`, `:183` |
| 10 | **A staff-requested import run waits for the daily pull** (02:00 Singapore) instead of running at once; the local build still imports immediately | F3 | `backend/app/imports.py:73-74` |
| 11 | **The local sign-in, password and authenticator routes do not exist on cloud.** They answer 404 `MANAGED_BY_IDENTITY_PROVIDER` and the message sends staff to the Cognito staff sign-in page. This is by design, not a defect, but it means those flows cannot be driven through the CRM API | F1 | `backend/app/main.py:99-102` |

Items 7 and 8 describe the earlier deployed v1 contract. A **PROPOSED, undeployed** correction on `fix/ai-cloud-source-and-summary-retry-2026-11-07` accepts the whole bounded masked source and enables summary-only recovery while retaining saved tasks. [Implementation, privacy limits and tests](../changes/ai-task-drafts/CLOUD-SOURCE-SUMMARY-2026-11-07.md). Keep the earlier rows as deployment limits until the corrected image is released and accepted; source changes alone do not establish cloud acceptance.

## 3. Built, but switched off

| # | Switch | Evidence |
|---|---|---|
| 12 | **Agent-facing email intake was off and is now on.** `EMAIL_INTAKE_AVAILABLE` was `0` with an empty address at 04:46 UTC; the 06:07 UTC manual apply set it to `1` with the shared intake address, and the `mime-q` consumer has been enabled since 04:30 UTC. Kept here only so the earlier reading is not lost; the remaining email acceptance gates are item 17 | [AWS status](../aws/AWS-STATUS-AND-NEXT-STEPS.md) |
| 13 | **`lifecycle-repair` schedule is DISABLED.** It is the scheduled repair for staff departures and reassignment (F1). Meant to stay off until the staff-disable check passes in the account | live read, 7 November |

## 4. Not accepted or not tested

These are not missing code. They are missing proof.

| # | Item | Notes |
|---|---|---|
| 14 | **Load.** 1,000 monthly Agents, 100 concurrent users, 30,000 to 40,000 clients, five-second response | Only a local 40,000-client read test exists |
| 15 | **Aurora failover and restore**, original-object recovery, worker crash and replay | None run in the account |
| 16 | **AI draft quality.** Drafts run on Nova Pro, but the quality run over the 120 synthetic records is not recorded. **Reported:** the draft on a test email returned no model tasks (`model_task_drafts 0`, summary unavailable); PR #38 (deployed 06:24 UTC) is the correction and has not been re-tested | [live email checks](../aws/slices/channels/LIVE-EMAIL-CHECKS-2026-11-07.md) |
| 17 | **Email end to end, partly reported.** A plain-text email and an email with a PDF were reported received, viewable, classified and processed. Not accepted: duplicate and refusal handling, authentication-negative messages, other roles, audio attachments, and the KYC-only reply-to (now live on `notify-worker`). Outbound delivery and the reminder and KYC email paths are not recorded | [live email checks](../aws/slices/channels/LIVE-EMAIL-CHECKS-2026-11-07.md) |
| 18 | **Browser document uploads and audio uploads** on cloud: no end-to-end check recorded. An emailed PDF was reported processed to candidates | |
| 19 | **Applied database migrations.** A read-only `SELECT` of `schema_migrations` was denied by the permission classifier and was not retried | Run `scripts/migrate-aurora.sh` in plan mode to confirm |
| 20 | **Core-audit acceptance checks.** 2 of the 12 are recorded; PR #7 proposes the 5 November record and is unmerged | |
| 21 | **Grading-account sign-in** (assessment accounts) | `ASSESSMENT_ACCESS_ENABLED=1` on Core, acceptance unrecorded |
| 22 | **Cost** against the USD 400 ceiling has not been priced | The team's USD 300 project budget is an early-warning threshold under it |

One open defect: a document job sits in `dlq-doc-q` (alarm firing since 6 November 06:16 UTC, cause unknown). See [The `dlq-doc-q` message](../aws/AWS-STATUS-AND-NEXT-STEPS.md#the-dlq-doc-q-message).

## 5. Not in scope by design

- The **banking source is a mock**. It stands in for the real bank feed, which sits outside this system.
- **No money moves.** The CRM records and reads; monetary changes are the external source's responsibility.
- The **local build's** demo tools (client chat simulator, Ollama, Whisper, Tesseract, Mailpit, demo reset) are not on AWS.
- **Clients do not sign in** to this CRM.

## What this does not cover

- No check of the UI beyond the section list and a search for placeholder text.
- No re-test of item 1 beyond reading the code and the recorded gap documents. Items 2 and 3 are covered only by offline tests on the task branch.
- No requirement text from the original course brief, so a requirement that is not in the project's own feature list would not appear here.
