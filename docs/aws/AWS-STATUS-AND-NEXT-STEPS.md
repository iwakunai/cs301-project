# AWS status, next steps and remaining slices

## Current status, 7 November 2026

**Basis.** `origin/main` is `79d0860` (PR #38, merged 06:16 UTC). Merge and Deploy history come from GitHub (`gh`). Live state was **first read by Claude on 7 November 2026 at 04:38 UTC and re-read in full at 06:40 UTC (14:40 SGT)**, after PR #38 deployed, with read-only AWS CLI calls on the user's `itsa` profile (IAM user `ryan`, account `426909276917`) plus public requests to the SPA and API. Nothing was created, changed or deleted, and no application data or logs were read. Unless a row says otherwise, figures are the 06:40 UTC reading; where an earlier reading differed, both are given because the change is itself a finding. Values change within hours. One read was blocked and is listed under "Not verified". Operator-reported tests are labelled **reported** and were not independently checked. This section supersedes the 6 November one below wherever they differ.

### Merged and deployed since 6 November

Every row is a push-to-`main` Deploy run unless noted. Backend changes through PR #38 should therefore be live: all 21 Lambdas were last updated between 06:24:25 and 06:24:58 UTC on 7 November, by the PR #38 deploy (they had been rolled at 02:59 UTC by PR #36), and the SPA `index.html` was last uploaded at 03:01 UTC by PR #36; #38 changed no frontend (timestamps, not a check of the deployed code). PR #37 changed only `tofu/`, CI and docs, so it rolled no function.

| PR | Merge | What it changed | Deploy on merge |
|---|---|---|---|
| #28 | `8a8b18e` | Live review fixes, AI source recovery, document intake message, AI drafts switched to Amazon Nova Pro | success |
| #29 | `29aaa43` | No blocking discard dialog on modal error and KYC completion (SPA) | success |
| #30 | `8062f55` | Task drafts from written notes follow Nova's request and commitment picks ([record](../changes/f4-dated-followups/README.md#written-notes---6-november-2026-proposed)) | success |
| #32 | `dfa15aa` | Structured, source-cited AI task drafts ([record](../changes/ai-task-drafts/README.md)) | cancelled; carried by the later applies |
| #33 | `91ebaf2` | OpenTofu Aurora instance names `-0` and `-1`, matching production | success (see the Aurora finding below) |
| #35 | `d99fa1d` | Staff notes need eight words ([record](../changes/upload-experience/README.md)) | success |
| #31 | `761beb8` | Upload, payslip extraction and review-history corrections ([record](../changes/document-review-fixes/README.md)) | **failure**: S3 state lock `PreconditionFailed`, a second run held the lock; the #34 apply that followed succeeded |
| #34 | `760bc98` | Per-day source exports in B02, new vs unchanged import counts ([record](slices/imports/README.md)) | success |
| #36 | `68bbeae` | Shared email intake, staged ([rollout](slices/channels/SHARED-EMAIL-ROLLOUT-2026-11-07.md)) | success |
| #37 | `04224fc` | Keeps the mail queue pause when the Transcribe rollout profile loads ([record](slices/channels/QUEUE-ROLLOUT-PRECEDENCE-2026-11-07.md)) | **failure**: the deploy role `g4t1-crm-gha-deploy` had no `ses:CreateReceiptRuleSet` (403). Three of the six planned foundation additions and both changes had applied before it stopped (inferred from the retry plan) |
| #38 | `79d0860` | Wrapped email actions stay complete and task drafts are preserved (backend AI; [record](../changes/ai-task-drafts/EMAIL-WRAPPING-2026-11-07.md)) | success (run 42346263083, 06:16 UTC) |

Open: PR #7 (record of the 5 November core-audit acceptance run), unmerged.

**Recovery after the PR #37 failure and the rollout that followed** (manual `workflow_dispatch` runs on `04224fc`; job names do not show the inputs used):

| Run | UTC | Job | Result |
|---|---|---|---|
| 42335505046 | 03:46 | `plan` | success |
| 42335967684 | 03:52 | `apply` | success: foundation created the SES receipt rule set, its activation and rule `inbox`; workloads changed the `mime-q` mapping in place |
| 42337251292 | 04:10 | `plan` | failure, `exit code 3`; the cause was not read |
| 42337591855 | 04:14 | `plan` | success, workloads 0 to add, 1 to change, 0 to destroy |
| 42338300633 | 04:24 | `apply` | success, finished 04:30: one in-place change to the `mime-q` event source mapping |
| 42344687727 | 05:54 | `plan` | success; planned in-place changes to `core` and `notify-worker` |
| 42345605275 | 06:07 | `apply` | success, 0 added, 2 changed, 0 destroyed: `core` and `notify-worker` set to `EMAIL_INTAKE_AVAILABLE` 0 to 1, `EMAIL_INTAKE_ADDRESS` to the shared intake address, and `SES_REPLY_TO_ADDRESS` (KYC reply-to) to the same address |

Pull-request plan runs on 7 November, all success: 05:01 (PR #38's head `12dcee7`) and 05:45 (this PR's head `141d10e`, with `plan-gate`).

The deploy role's SES permission was evidently granted between the failed push run and 03:52, but **who changed it and when is not recorded**. Record it in [AWS-STATE-BUCKET-AND-DEPLOY-ROLE.md](AWS-STATE-BUCKET-AND-DEPLOY-ROLE.md), because the policy is outside OpenTofu. The apply at 06:07 shows the inputs are set in the private workloads variable file (`email_intake_available`); who changed it is not recorded either.

### Live state by slice (read 06:40 UTC)

The footprint is as planned: 21 Lambda functions, 11 buckets, 29 queues, 2 APIs (REST `crm`, HTTP `source`), 10 schedules, two Cognito pools (staff and assessment), one CloudFront distribution. 13 queue consumers exist and all 13 are enabled. 9 of 10 schedules are enabled. 15 of 16 alarms are OK.

| Slice | State read |
|---|---|
| `core-audit` | `audit-q` and `auth-q` consumers enabled; `outbox-publish` (1 minute) and `audit-repair` (15 minutes) on; **`lifecycle-repair` still DISABLED**. Publisher job kinds: AUDIT, IMPORT, AI, REMINDER, KYC_REVIEW, NOTIFICATION, AUDIO, DOCUMENT |
| `imports` | `ingestion` consumer enabled; `import-fetch` on, daily 02:00 Singapore |
| `channels` | SES inbound exists: receipt rule set `g4t1-crm-prod-inbound` active, rule `inbox-to-raw-mime` enabled, MX for `inbox.itsag1t7.com` points at SES. The `mime-q` consumer (`email-adapter`) has been enabled since 04:30:21 UTC; `mime-q` holds 0 messages. **Agent-facing availability is now on:** Core has `EMAIL_INTAKE_AVAILABLE=1` and `EMAIL_INTAKE_ADDRESS=crm@inbox.itsag1t7.com`, set by the 06:07 UTC manual apply (read as `0` and empty at 04:46 UTC). `notify-worker` now carries the same address as its KYC reply-to. **Reported, not verified by Claude** ([record](slices/channels/LIVE-EMAIL-CHECKS-2026-11-07.md)): by 04:40 UTC (the time of the AI log in the `ai` row below), which is before availability was switched on, a plain-text email appeared as a source awaiting review; a second email with a PDF arrived, the original was viewable, the operator classified it, processing finished and candidates appeared; no evidence decision or approval was submitted. Duplicate, refusal, authentication-negative, other-role and audio cases, and the KYC-only reply-to, remain unaccepted |
| `transcribe` | `audio-q` and `audio-result-q` consumers and both audio repair schedules enabled; `TRANSCRIBE_INTAKE_ENABLED=1` on Core. The SPA's CSP `connect-src` lists the regional and global S3 hostnames for the evidence and audio buckets, so the 5 November missing-alias drift is **resolved**. Fresh-page upload not re-tested |
| `reminders-kyc-notify` | `reminder-q`, `kyc-q`, `notify-q`, `feedback-q` consumers enabled; `reminder-due` and `kyc-due` on, daily at 00:00 Singapore time (16:00 UTC). **SES has production access** (review granted, 50,000 messages/day, 12 sent in the last 24 hours), sender `no-reply@itsag1t7.com`. Reminder and email behaviour not checked |
| `ai` | `ai-q` consumer enabled, batch size 1. `ai-worker` uses the Amazon Nova Pro inference profile `apac.amazon.nova-pro-v1:0` in `ap-southeast-1`, chosen to avoid an AWS Marketplace subscription. **Reported:** the AI draft on the test email (counts-only log, 04:40:37 UTC) returned no model task drafts (`model_task_drafts 0`, summary unavailable) and showed copied line fragments; PR #38, deployed at 06:24 UTC, is the correction. Draft quality after #38 has not been re-tested and is not accepted |
| `textract` | `doc-q` and `doc-result-q` consumers and both document repair schedules enabled; `TEXTRACT_INTAKE_ENABLED=1`. **`dlq-doc-q` still holds 1 message and its alarm `dlq-doc-q-not-empty` is in ALARM** (the one open alarm; unchanged since 04:46 UTC); an emailed PDF was reported processed (see `channels`); see "The `dlq-doc-q` message" below |

Other readings:

- **`/health` shows `enabledJobKinds: []`.** That field reports Core's own `ENABLED_JOB_KINDS`, which Core does not set; the publisher carries all eight kinds. It is not evidence that job kinds are off.
- **Assessment accounts:** Core has `ASSESSMENT_ACCESS_ENABLED=1`. Grading-account sign-in acceptance is still unrecorded.
- **Aurora:** 16.15 available, Data API on, deletion protection on, Multi-AZ, scaling 1.0 to 8.0 ACU (the code defaults are 0.5 to 4, so the private variable file overrides them).
- **Budgets:** the project budget `g4t1-crm-prod-monthly` has a limit of **USD 300**. The team set it below the USD 400 project ceiling on purpose, so that the ceiling is not exceeded (team statement, 7 November). The code default `budget_usd` and older text on this page say 400, which is the ceiling, not this alert threshold. A budget alerts and does not stop spending. A second budget named "ITSA Budget" with a USD 350 limit also exists. This read does not establish spend.

### Needs an operator's decision

1. **Aurora has four instances, not two.** `g4t1-crm-prod-0` (current writer) and `-1` date from 4 November. `-writer` and `-reader` were created on 6 November at 14:29 to 14:30 UTC, before PR #33 renamed OpenTofu's instances to `-0` and `-1`. All four are cluster members. Each Serverless v2 instance holds at least its minimum capacity while running, so this is probably extra standing cost, and the state-versus-AWS match is unclear. **The team intends to remove the two extra instances, pending a team decision** (team statement, 7 November); until then they keep running and nothing was changed. The two extra instances are the ones created on 6 November, `-writer` and `-reader`, which OpenTofu no longer names; the current writer is `-0`. Before removing anything, check `tofu state list` so the state and AWS agree, and use the reviewed plan that AGENTS.md requires (an unattended apply refuses to destroy).
2. **Find out why a document job is in `dlq-doc-q`** (details below), then replay or clear it and confirm the alarm resets.
3. **Record the SES IAM change** made after the PR #37 failure (above).
4. **Price the running stack** against the USD 400 ceiling, including the extra Aurora instances while they exist.
5. **Email availability is on** (since the 06:07 UTC apply) while the remaining email acceptance cases are still open: duplicate and refusal handling, authentication-negative messages, other roles, audio, and the KYC-only reply-to. Decide whether to keep it on or pause it with the reviewed controls described in the [rollout record](slices/channels/SHARED-EMAIL-ROLLOUT-2026-11-07.md).

### The `dlq-doc-q` message

First read at 04:46 UTC and re-read at 06:40 UTC (14:40 SGT); metrics and queue attributes only. The message body and application logs were not read. **Unchanged between the two reads.**

- **Status:** 1 message, none in flight or delayed. The alarm `dlq-doc-q-not-empty` has been in ALARM since 2026-11-06 06:16:34 UTC (14:16 SGT), when the 06:10 UTC datapoint reached 1; it was OK before that, since 4 November. The oldest-message age was about 81,000 seconds (22.5 hours) at 04:41 UTC and 87,941 seconds (24.4 hours) at 06:35 UTC, so the message reached the queue at about 06:10 UTC on 6 November and has not changed since.
- **Which path:** it is the dead-letter queue of `doc-q`, consumed by `doc-start`, which moves a message here after 5 failed receives.
- **What the metrics show:** the Lambda `Errors` metric for `doc-start` and `doc-result` is zero for the whole of 6 and 7 November, but `doc-start` had 22 invocations in the hour from 14:00 SGT on 6 November against a baseline of 4 (the 15-minute repair schedule). That is consistent with the message being retried and reported as a failed item without the function raising an error. This is an inference, not a confirmed cause.
- **Age of the code:** it arrived before the PR #27 deploy (07:00 UTC) and every later one, so the code that handled it was the PR #26 build or earlier (the Lambda image history was not read). The document corrections in PR #31 and the whole-image roll by PR #38 (06:24 UTC) came after it, so a replay would exercise the current code.
- **Retention:** 14 days. If nothing is done, the message expires on its own around 20 November and the alarm will clear without the cause being known.
- **Next step:** a person with log access can filter `doc-start` logs for 06:00 to 06:20 UTC on 6 November for the error code (counts and status, not document text). Then replay with `aws sqs start-message-move-task` or purge, once the team agrees. Neither was done.

### Not verified

- **Applied database migrations.** A read-only `SELECT` of `schema_migrations` was denied by the permission classifier, so it was not retried. Migrations `0001` to `0006` are on `main` and the pipeline runs pending ones before images in the recorded runs, but the table was not read. `0007` exists only on the PROPOSED task branch (`8c44266`) and has not been planned or applied against Aurora. Run `scripts/migrate-aurora.sh` (plan only) and record the result.
- The cause of the `dlq-doc-q` message, the outcome of the one `mime-q` message from before 04:30 UTC, CloudWatch log contents, Cognito users and sign-ins, SES delivery, inbound email beyond the operator-reported cases, browser document uploads and audio uploads, AI draft quality after PR #38, the SPA release beyond the `index.html` timestamp, and the Terraform state.
- Load, failover, restore and cost acceptance.

**Still open:** the core-audit acceptance checks (PR #7 unmerged), in-account acceptance for the later slices, the items above, load, failover and recovery tests, and pricing the running stack against its budget.

## Status of 6 November 2026 (superseded where it differs)

*Superseded on 7 November: PR #28 and the Nova Pro change are merged and deployed; the `dlq-doc-q` message is confirmed; SES has production access; the CSP aliases are present; and Deploy results now run through PR #38 (above). The text below keeps its original wording.*

Slices and merges checked at `main` `2228558` (PR #27) from merge history, `deploy/slices.txt` and the code. Activation state comes from the user's live checks below, which the author of this page did not run or observe: this session has no AWS or public-site access. Everything else on this page keeps its original date.

**Slices.** All 21 function handlers are on `main`, and `deploy/slices.txt` selects all of them: `core-audit,imports,channels,transcribe,reminders-kyc-notify,ai,textract`. Successful apply jobs ran on the merges of PR #19 (which added `textract`), #20, #22, #23, #24 and #25; the apply on the PR #21 merge was cancelled. Deploy job results on this page stop at PR #25, apart from the user's report below on PR #27. PR #26 (`53750d6`, [KYC contact and response corrections](../changes/KYC-CONTACT-RESPONSE-FIXES.md)) and PR #27 (`2228558`, [search](../changes/CLIENT-SEARCH-FIX.md) and [client management](../changes/CLIENT-MANAGEMENT-FIXES.md)) change application behaviour but no slice, migration, Lambda handler or `tofu/` file. A selected function is not necessarily taking work:

| Slice | Merged | Last recorded activation state | Source of that state |
|---|---|---|---|
| `core-audit` | PR #3, `ab50df0` | Triggers on; `lifecycle-repair` kept off | Team report, 5 Nov (section 2.4) and the Transcribe overlays |
| `imports` | PR #5, `b9988ac` | Daily pull on | Team report, 5 Nov ([rollout record](slices/imports/README.md#rollout-record-5-november-2026)) |
| `channels` | PR #6, `f42603e` | Functions selected. The 5 Nov interrupted apply deleted some channel resources, and their manual recovery is not recorded. Inbound mail state not recorded | [AWS-MIGRATION change log](AWS-MIGRATION.md#change-log) |
| `transcribe` | PR #13, `c198fa9` | Audio settings active since Apply #39, but a later public check found the global S3 CSP aliases missing again. `tofu/workloads/edge.tofu` on `main` now defines them; the current live header was not re-checked | [Activation record](slices/transcribe/ACTIVATION-2026-11-05.md) |
| `reminders-kyc-notify` | PR #9, `4181bce` | `REMINDER`, `KYC_REVIEW` and `NOTIFICATION` live in the publisher. Reminder and email checks not recorded. A teammate reports KYC review works, not checked. SES sandbox last recorded as on, with one recipient | Live checks below, [slice README](slices/reminders-kyc-notify/README.md) |
| `ai` | PR #16, `ccd27eb` | `AI` live in the publisher and the `ai-q` mapping on, but **drafts fail**: the deployed model needs an AWS Marketplace subscription, which the project rules forbid. Nova Pro is chosen and not deployed yet. Phase 2 quality run not recorded | Live checks below, [slice README](slices/ai/README.md) |
| `textract` | PR #19, `952f5a8` | `TEXTRACT_INTAKE_ENABLED=1` and `DOCUMENT` live in the publisher. End-to-end upload not recorded, and one DLQ reading needs checking (below) | Live checks below, [slice README](slices/textract/README.md) |

Migrations `0001` to `0006` are on `main`, and the pipeline runs pending migrations before images. `0007` exists only on the PROPOSED task branch (`8c44266`).

**Live checks, 6 November (run by the user and pasted or reported).**

- **Deploy for job kinds:** workloads 0 added, 6 changed, 0 destroyed. Any foundation step and the job conclusions were not seen.
- **Settings read from Lambda:** all eight job kinds in the publisher, `TEXTRACT_INTAKE_ENABLED=1`, the AI model ARN matching the allowlist and the `ai-q` mapping enabled with batch size 1.
- **AI drafts fail.** A draft on a synthetic note ended "Needs attention". The same first request with the user's role returned `AccessDeniedException` about an AWS Marketplace subscription. The worker's own error was not read. The project rules forbid Marketplace subscriptions, so Claude Sonnet 5 is dropped. Write summary is the working path until Nova Pro is deployed.
- **PR #27:** the user reports the deploy succeeded; the run ID and commit were not recorded.
- **Search:** the user reports it works after that deploy; which searches were tried is not recorded. The Core log filter for `Data API failure` and `Request failed` printed nothing for the 15 minutes before it ran. The cause came from an existing Aurora log entry ([record](../changes/CLIENT-SEARCH-FIX.md)).
- **DLQs:** all 13 were at 0 after the job-kind deploy. A later reading shows 12 at 0 and appears to show **1 in `dlq-doc-q`**. Carriage returns garbled that output, so this needs a clean re-read. If it is real, a document job failed, and its cause is unknown.
- **Not recorded:** duplicate phone and email messages, the delete dialog, the PR #26 retests, document and audio uploads, a reminder and an email.

**Not deployed:** AI source recovery, the document intake message, review issues 6, 10, 12 and 13, and the change to Amazon Nova Pro through an APAC profile are on `fix/live-crm-blockers-2026-11-06`, unmerged. The operator's one synthetic Nova call succeeded ([details](slices/ai/README.md)); that is access, not draft quality.

**Assessment accounts.** Merged through PRs #21 to #24. The staged apply and the two pool users are operator-reported. Manual Deploy runs followed on `8128117` (UTC):

| Run | Started | Job | Result |
|---|---|---|---|
| 42115027768 | 5 Nov 21:42 | `assessment-accounts` | failure |
| 42115411983 | 5 Nov 21:44 | `assessment-accounts` | success |
| 42115956765 | 5 Nov 21:48 | `assessment-accounts` | success |
| 42116635499 | 5 Nov 21:53 | `plan` | success |
| 42117611980 | 5 Nov 21:59 | `apply` | success |
| 42149705526 | 6 Nov 02:20 | `plan` | success |
| 42150452112 | 6 Nov 02:27 | `apply` (step Apply) | failure |
| 42151460668 | 6 Nov 02:37 | `apply` | success |

Job names do not show the inputs used, so **these runs do not establish whether the relink, provisioning or `ASSESSMENT_ROLLOUT=active` happened, or why the two failures occurred.** The operator should record those outcomes in [the assessment runbook](../auth/assessment-accounts/README.md). Grading-account sign-in acceptance remains unrecorded.

**Still open:** the core-audit acceptance checks not yet recorded (open PR #7 proposes a record of the 5 November run and is unmerged), in-account acceptance for the later slices, load, failover and recovery tests, and pricing the running stack against USD 400.


The sections from here on were written 4 November 2026 on branch `infra/opentofu-aws-2026-10-29` at `26e3aee` (working tree clean), and are superseded by Current status above where they differ. Updated later the same day after the Root administrator was created its TOTP was enrolled and Root signed in. Updated on 5 November 2026 after an Admin and Agent A were created, the demo data was seeded and the core-audit triggers were switched on (all reported by the team; see the verification table).

## How much of this is verified

| Claim | Basis |
|---|---|
| Foundation and workloads stacks are applied | The saved plans `tofu/foundation.tfplan` and `tofu/workloads/workloads.tfplan` (both 4 Nov 21:08) show **no pending changes**. The workloads plan lists 53 resources, all `no-op`. |
| The SPA is released | Reported by the team, and seen from the public internet on 4 Nov: `https://itsag1t7.com/` and `/auth/callback` return the app from CloudFront, and the released bundle contains the Cognito domain and `/auth/callback`. |
| `scripts/migrate-aurora.sh --apply` has been run | Reported by the team. Consistent with `https://api.itsag1t7.com/health` answering `{"status":"ok","environment":"aws","database":"aurora-data-api","awsReady":true,"enabledJobKinds":[]}` on 4 Nov. That proves the API reaches Aurora, not that every migration is recorded. |
| `audit_events` rows are being written to Aurora | **Seen** in a Data API query pasted by the team on 4 Nov (`SELECT ... FROM audit_events ORDER BY timestamp DESC LIMIT 10`). The pasted output was cut off after about six rows: `GET_USERS` events from 13:31 to 13:45 UTC, all `SUCCESS`, actor name `Root Administrator`, role `ROOT`, `ipAddress` `NOT_CAPTURED`. This confirms the Root staff record exists in Aurora and that Core's in-process audit capture works over the Data API. A `LOGIN_COMPLETE` row was not in the visible part of that paste; the team has since reported it confirmed in the database (not pasted, so the row's time and event ID are not recorded here). |
| The Root administrator exists, has TOTP and can sign in | Reported by the team: TOTP enrolled and "sign in works" through `https://itsag1t7.com`. Not re-checked: no Cognito or Aurora call was made and the session was not observed. If the sign-in reached the CRM screens (not only the Cognito page), that also implies the API Gateway authorizer accepted the token and Core found a staff mapping for it, but that is an inference. The address used, the audit and session rows, and where the TOTP secret is stored are not recorded here. |
| An Admin and Agent A exist; demo data is seeded (5 Nov) | Reported by the team. Root created the Admin and the Admin created Agent A through the CRM; Cognito emailed the temporary passwords. `scripts/seed-cloud.sh --demo-data --owner-a <Agent A>` loaded the demo clients and accounts. One observation: the first Admin creation left the Staff dialog loading although Cognito sent the email; not diagnosed (Network status and Core logs not captured). Agent B is not recorded as created. |
| Acceptance checks 1 and 11 pass (recorded 4 Nov UTC / 5 Nov SGT) | Response headers pasted by the team; see the recorded results in [aws-core-audit/README.md](slices/core-audit/README.md#recorded-in-account-results). Check 1: `GET https://api.itsag1t7.com/health` 200 at 18:31:01 UTC. Check 11: a signed-in app request through CloudFront 200 at 18:33:25 UTC, and an unsigned one refused by the authorizer at 18:32:12 UTC. |
| Core-audit triggers are on (5 Nov) | Reported by the team. Workloads plan from `main` (`ab50df0`) with `event_sources_enabled = true`, `schedules_enabled = true` and the `lifecycle-repair` override kept: **0 to add, 4 to change, 0 to destroy**; applied with `scripts/deploy.sh apply` (image reused, foundation no changes). The four changed resources were not pasted. |
| Audit events reach B10 (5 Nov) | Reported by the team: objects appear in `g4t1-crm-prod-audit-s3-426909276917` under `audit/2026/11/`. Object keys, version IDs and the `audit_deliveries` hash comparison were not recorded, so check 8 is still open as evidence. DLQ and publisher-log state not recorded. |
| imports slice deployed and importing (5 Nov) | Reported by the team, with pasted apply output and queue counts: applied with `--slices core-audit,imports` (20 to add, 6 to change, 0 to destroy), two runs for 2026-11-04 Completed (2 accepted, 0 rejected each), Agent A sees both demo accounts' transactions and balances, Admin sees the overview only, all four relevant queues at 0, `import-fetch` enabled (0/1/0). Details: [aws-imports/README.md](slices/imports/README.md#rollout-record-5-november-2026). |
| Anything else about the live account | **Not verified.** The AWS credentials in the session that wrote this file had expired (`InvalidClientTokenId`), so no `tofu state list` or `describe-*` call was made. Run the checks in section 2.1 with a fresh deploy-role session. |

Of the 12 in-account checks in `docs/aws/slices/core-audit/README.md`, checks 1 and 11 are recorded there (5 November). The other ten are not yet recorded; the rest of this file is status, not acceptance evidence.

## 1. What is provisioned

Region `ap-southeast-1` (CloudFront, WAF and its certificate in `us-east-1`). Account `426909276917`. Names are `g4t1-crm-prod-*`. Every resource the stacks create is tagged `g4t1`.

### Created outside OpenTofu (by hand, never touched by apply or destroy)

- Remote state bucket `g4t1-crm-tfstate-426909276917-ap-southeast-1-an` (M3)
- IAM deployer group `g4t1-crm-deployers`, and role `g4t1-crm-tofu-deploy` (M2)
- Route 53 hosted zone `itsag1t7.com` and the domain registration (M4)
- SES domain identity `itsag1t7.com` with its DKIM records (M5). The SES sandbox is still on. *(Superseded 7 Nov: production access is granted.)*
- The SPA build in B01 and the CloudFront invalidation (`scripts/deploy.sh --spa`)
- Aurora schema from `backend/migrations/` (`0001_baseline.sql`, `0002_cloud_identity.sql`), first applied by `scripts/migrate-aurora.sh`; later migrations run through the Deploy pipeline before images
- The Root administrator: a Cognito user, its TOTP enrolment, and, per the runbook, the matching Root staff record from `scripts/seed-cloud.sh --bootstrap-root` (M9). Reported done; see the verification table.

### Foundation stack (`tofu/`)

| Area | Resources |
|---|---|
| Network | VPC `10.20.0.0/16`, two private subnets (`ap-southeast-1a/b`), private route table, database security group |
| Database | Aurora PostgreSQL 16.15 Serverless v2 cluster (Data API on), a writer and a reader instance, DB subnet group. 0.5 to 4 ACU. Deletion protection on. *(Superseded 7 Nov: four instances and 1.0 to 8.0 ACU were read live, see Current status.)* |
| Identity | Cognito user pool, SPA app client, hosted-UI domain `g4t1-crm-prod-426909276917` |
| Encryption | KMS key and alias for the buckets |
| Storage | 11 buckets: `spa` B01, `source-s3` B02, `raw` B03, `quarantine` B04, `mime` B05, `audio` B06, `transcript` B07, `evidence` B08, `trail-s3` B09, `audit-s3` B10 (Object Lock, Governance), `artifacts` B11 |
| Queues | 13 work queues, 13 consumer DLQs, 3 delivery-failure queues (29) |
| Edge | CloudFront distribution with OAC, response-headers policy and `spa_routing` function; WAF web ACL; ACM certificates (CloudFront and API) with their Route 53 validation records |
| DNS | Records in the existing zone for the SPA (A and AAAA) and `api.` |
| Containers | ECR repository `g4t1-crm-prod` with a lifecycle policy |
| Observability | SNS alerts topic with the email subscription, queue-depth alarms on the DLQs and failure queues, CloudTrail trail, USD 400 monthly budget alert *(Superseded 7 Nov: the project's alert budget is USD 300, set under the USD 400 ceiling.)* |
| Email and OCR plumbing | SES configuration set with event destination; Textract SNS topic and its queue subscription |

### Workloads stack (`tofu/workloads/`), as recorded on 5 November with slices `core-audit` and `imports` (superseded by Current status)

`deploy/slices.txt` is now the default slice list for `scripts/deploy.sh` and the Deploy workflow. Keep every deployed slice in it: a slice left out is planned for removal.

| Area | Resources |
|---|---|
| Lambda functions (8 of 21) | core-audit: `core`, `publisher`, `capture`, `audit-writer`, `auth-worker`. imports (5 November): `manifest`, `fetch`, `processor`. All on the image built from `feat/imports-slice` at `8f5a68c` (backend tree `29ddd6e…`), arm64; before 5 November the core-audit functions ran `backend-edd8efd...`. One IAM role and one log group each. |
| Source API (imports) | HTTP API `g4t1-crm-prod-source`, IAM (SigV4) only, backed by `manifest`; only `fetch` may invoke it. `https://t4qrbtetjk.execute-api.ap-southeast-1.amazonaws.com` |
| API | API Gateway REST API `crm` with the Cognito authorizer, `/health` and a proxy route to `core`, the `api.itsag1t7.com` custom domain and base-path mapping, stage settings (150 rps, burst 300) |
| Queue triggers | Mappings for `audit-q` (audit-writer) and `auth-q` (auth-worker). **On since 5 November** (`event_sources_enabled = true`). Nothing feeds `auth-q` yet, and `auth-worker` only acknowledges (KNOWN-GAPS.md gap 2). `ingestion` (processor), on since 5 November. |
| Schedules | `outbox-publish`, `audit-repair`, `lifecycle-repair`, plus the scheduler role. `outbox-publish` and `audit-repair` **on since 5 November** (`schedules_enabled = true`). `lifecycle-repair` **still off** (override) until acceptance check 7 passes. `import-fetch` (daily 02:00 Singapore, target `fetch`) **on since 5 November**. |
| Publisher job kinds | `enabled_job_kinds = ["AUDIT", "IMPORT"]` since 5 November. |
| Async capture | Event-invoke config on `capture` (failure destination `capture-failure`) |

On 5 November, not yet created because their slices were not enabled: the other 13 Lambda functions and their roles and log groups, the `channel_signing` secret (exists only with `wa-adapter`), and the schedules and queue triggers that belong to them.

## 2. Steps from here

### 2.1 Confirm the current state (needs a fresh deploy-role session)

1. `aws sts get-caller-identity` shows `g4t1-crm-tofu-deploy` in account `426909276917`.
2. `tofu -chdir=tofu state list` and `tofu -chdir=tofu/workloads state list` match section 1.
3. `scripts/migrate-aurora.sh` (plan only) reports nothing pending. This is the cheapest proof the migration landed.
4. M13: the SNS confirmation email has been clicked. Until then no alarm or budget alert is delivered.

### 2.2 Root administrator (M9): done

Done on 4 November 2026 (reported by the team; the audit rows were also seen in a pasted query):

- Cognito user created, TOTP enrolled, sign-in through `https://itsag1t7.com` works and the CRM loads.
- Root staff record exists in Aurora (actor `Root Administrator`, role `ROOT`).
- Root's sign-in is recorded in `audit_events` (`LOGIN_COMPLETE`), and Root's page loads are recorded as `GET_USERS`.
- Root can open the CRM's Audit log and sees every event (changed after this note was written; the Admin view hides Root activity). Audit rows can also be read through Aurora with the Data API.
- The B10 object for each event appears only after the queue triggers are on (section 2.4). They have been on since 5 November and objects appear (reported); recording check 8's hash comparison is still open.

Left to do from here:

1. ~~Root creates an Admin, and the Admin creates an Agent~~ Done 5 November (reported): an Admin and Agent A. Create Agent B for check 4. Recording the full check 6 (new user signs in, enrols TOTP, `REAUTH_REQUIRED` after 5 minutes) is still open.
2. ~~Demo data~~ Done 5 November (reported): `--demo-data` with Agent A as owner.
3. Keep the Root password and TOTP secret in the team password manager. If Root's address has no inbox (for example `root@itsag1t7.com`), recovery is by an operator running `aws cognito-idp admin-set-user-password --permanent`, because "Forgot your password?" goes to the dead address, and a lost TOTP secret needs an operator reset of Root's MFA.

### 2.3 Run the core-audit acceptance checks

`docs/aws/slices/core-audit/README.md` lists 12. Record each with a timestamp, request IDs, B10 object version IDs (not contents), the image digest and the commit SHA. Order that matters:

1. ~~Checks 1 and 11~~ Recorded 5 November (see aws-core-audit/README.md). Together they prove the edge and the authorizer.
2. Checks 2 to 8: sign-in, client create and edit, 409 on a stale save, Agent B denied, Admin has no financials, staff create and disable, audit row and B10 object match.
3. Checks 9 and 10: audit sink outage and recovery, idle and absolute expiry.
4. Check 12: `pytest`, frontend lint and build, and local Compose still pass.
5. Run the live Aurora contract tests, `backend/tests/live/test_dataapi_live.py`. The migrated database makes this possible for the first time. The 6 tests are opt-in and have never run.

### 2.4 Switch the triggers on: done 5 November (except `lifecycle-repair`)

Applied on 5 November from `main` (reported by the team; plan 0 to add, 4 to change, 0 to destroy), and audit objects appear in B10. Checks 1 and 11 had not been recorded as evidence first. Still to do: checks 8 and 9, then, once check 7 passes, remove the `lifecycle-repair` override and apply again.

Operator notes from this apply: the workloads var file (`tofu/workloads/prod.tfvars`) must hold the workloads settings, including `foundation_state`, not a copy of the foundation's; `tofu/workloads/backend.hcl` must use the workloads state key, never the foundation's; and `scripts/deploy.sh` runs `tofu fmt -check` over both var files, so format them after editing (`tofu -chdir=tofu fmt prod.tfvars workloads/prod.tfvars`).

Original instructions: only after checks 1 and 11 pass. In `tofu/workloads/prod.tfvars`:

```hcl
event_sources_enabled    = true
schedules_enabled        = true
schedule_state_overrides = { "lifecycle-repair" = false }
```

Run `scripts/deploy.sh apply --slices core-audit`. Then run checks 8 and 9, which depend on the audit queue being consumed. Once check 7 passes, delete the `lifecycle-repair` override and apply again.

### 2.5 Housekeeping

- ~~Run `.github/workflows/deploy.yml` once as plan-only~~ Done: Deploy has planned and applied through its OIDC roles since 5 November (see the run history in Actions).
- ~~Fix the two foundation `tofu test` failures~~ Resolved: on 5 November the foundation `tofu test` gave 39 passed, 0 failed, including `every_work_queue_redrives_to_its_own_dlq` and `audio_processing_prefix_is_write_protected` (checked on `feat/imports-slice`, whose foundation files equal `main`'s).
- ~~Update `docs/aws/AWS-MIGRATION.md` and `docs/aws/slices/core-audit/README.md` from "nothing applied" to the real state~~ Done; acceptance results remain to be recorded.
- Price the running stack against the USD 400 budget. Aurora (two Serverless v2 instances, 0.5 ACU minimum; four instances at 1.0 ACU minimum were read on 7 Nov), WAF, CloudFront and the KMS key are standing costs that have not been priced.
- Teardown (`docs/aws/AWS-APPLY-AND-TEARDOWN.md` section 4) is for the end of the project and needs an explicit request and the approval in M14.

### 2.6 Known gaps inside core-audit (recorded, not fixed)

Decided 5 November 2026: these are recorded rather than fixed for now. On 7 November 2026 the first and third rows below were **built but not deployed** (PROPOSED on `feat/audit-async-capture-and-source-ip`, based on main `04d5350`, implementation commit `8c44266`; not deployed); the live account is unchanged until the rollout in the 7 November entry of [AWS-MIGRATION.md](AWS-MIGRATION.md) is approved and run. Fix designs, checked against the diagram, manifest and code, and what each fix must not break: [aws-core-audit/KNOWN-GAPS.md](slices/core-audit/KNOWN-GAPS.md).

| Gap | Where |
|---|---|
| The asynchronous `REVISION` capture invoke path is built on the task branch (not deployed); on the live account Capture still runs in-process in Core and the `capture` Lambda only does scheduled repair. `AUTH_CHECKPOINT` is not built. | `main.py`, `audit.py`, `AUDIT_CAPTURE_FUNCTION_ARN` |
| Failed sign-ins are not audited. Nothing feeds `auth-q`, and `auth-worker` only acknowledges. | `lambda_handlers/auth_worker.py` |
| Client IP is `NOT_CAPTURED` on the live account, because through CloudFront the source IP is the edge. The edge-key fix is built on the task branch (not deployed). | `client_ip.py`, `tofu/workloads/edge.tofu` |
| Root/Admin-initiated password reset (`AdminResetUserPassword`) is not implemented. Staff use "Forgot your password?". | `aws/cognito_admin.py` |
| Unbounded reads: staff list, the provisioning duplicate check, client list in departure, `GET /clients?riskBand=`. Fine at demo scale. Use the `dataApiCalls` metric before adding keyset pagination. | `records.py`, `core.py` |

## 3. Slice handlers and prerequisites

The manifest has six slices, and all 21 handlers are on `main` (`documents-audio` is selected through the `transcribe` and `textract` aliases). The table keeps each slice's resources and prerequisites; deployment and activation state is in Current status above.

| Slice | Functions (handler status) | Queues (consumer) | Schedules | Provider and account prerequisites |
|---|---|---|---|---|
| **imports** (merged PR #5) | `manifest`, `fetch`, `processor` (implemented) | `ingestion` (processor) | `import-fetch` (daily 02:00) | The `source` HTTP API (IAM only, backed by `manifest`) appears with this slice; `fetch` needs `source_api_invoke`; B02, B03, B04. |
| **channels** (merged PR #6) | `email-adapter`, `wa-adapter` (implemented) | `mime-q` (email-adapter) | none | Foundation `inbound_email_enabled` (MX `inbox.<domain>`, active SES receipt rule set, B05 → `mime-q`); signing key in `channel_signing` (M10, value set by hand); public webhook `/api/v1/channels/whatsapp`. Order and checks: [aws-channels/README.md](slices/channels/README.md). |
| **documents-audio** (merged PRs #13 and #19) | `doc-start`, `doc-result`, `audio-start`, `audio-result` (implemented) | `doc-q`, `doc-result-q`, `audio-q`, `audio-result-q` | `doc-start-repair`, `doc-result-repair`, `audio-start-repair`, `audio-result-repair` (15 min) | Textract and Transcribe; service quotas (M7); B06, B07, B08; Textract SNS topic already exists. Exact-version S3 reads, result pagination, saved provider jobs that outlive an invocation. |
| **ai** (merged PR #16; [README](slices/ai/README.md)) | `ai-worker` (implemented) | `ai-q` (ai-worker, at most 2 at once) | none | A model that needs no AWS Marketplace subscription (Nova Pro through an APAC profile, proposed); that model in `APPROVED_BEDROCK_MODELS` (code) and `bedrock_model_arn` (both environments; the slice requires it). `AI` is on through `WORKLOADS_TFVARS`, and by the user's decision the Phase 2 quality run no longer gates it, though live quality is not accepted until it passes. Output stays a human-reviewed proposal. |
| **reminders-kyc-notify** (merged PR #9; [README](slices/reminders-kyc-notify/README.md)) | `reminder-due`, `reminder-worker`, `due-sweep`, `kyc-worker`, `notify-worker`, `feedback-worker` (implemented) | `reminder-q`, `kyc-q`, `notify-q`, `feedback-q` | `reminder-due`, `kyc-due` (daily 00:00) | SES production access, because the sandbox is on (M5); `notify-worker` needs `ses_send`; SES feedback arrives through the configuration-set event destination. |

The process each slice followed, kept for any later slice change:

1. Implement the handlers in `backend/app/lambda_handlers/` on top of the existing shared domain modules (`jobs.py`, `imports.py`, `media.py`, `ai.py`, `reconciliation.py` and so on). Keep the exact-payload rule: a browser body must never select a Scheduler mode.
2. Add offline tests: malformed and duplicate events, partial-batch failures, stale or out-of-order messages, and the Lambda image under the Runtime Interface Emulator.
3. Add the slice's job kind to `QUEUE_ENV` in `backend/app/lambda_handlers/publisher.py` (all eight job kinds are mapped today) and to `enabled_job_kinds` in the workloads tfvars, so the publisher starts sending it. Neither may happen before the consumer is deployed.
4. Add the slice to `enabled_slices`, leaving `event_sources_enabled` and `schedules_enabled` as they were, and release a new image. One slice at a time.
5. Apply, then smoke-test by invoking the function directly, and only then rely on the queue trigger. Schedules stay disabled until the slice's repair path is checked.
6. Run the slice's stage-6 gate: duplicate, out-of-order and stale events, result pagination, timeouts, recovery, DLQ replay.
7. Update `docs/aws/AWS-MIGRATION.md` (map, worklist, resource table) in the same change, as `AGENTS.md` requires.

### Stage 7 and 8 work after the slices

- **Acceptance (stage 7):** mixed load against 1,000 monthly Agents, 100 concurrent users, 30,000 to 40,000 clients and a bounded 100 rps stress run. Aurora failover and point-in-time restore. Original-object recovery. Worker crash and replay. Provider failure. Notification `UNKNOWN` handling. Audit sink outage. PII and log-redaction checks. Reserved concurrency set from measurements, once the Lambda quota is raised (M7).
- **Cost:** reprice in the AWS Calculator against USD 400, weeks 5 to 12, no credits.
- **Cleanup (stage 8):** the runbook in `docs/aws/AWS-APPLY-AND-TEARDOWN.md`, only on an explicit request. The Governance bypass of B10 needs approval (M14).

## 4. Pointers

- Apply, teardown and rebuild: `docs/aws/AWS-APPLY-AND-TEARDOWN.md`
- What each stack defines, and the manual items M1 to M14: `docs/aws/OPENTOFU.md`
- What the core-audit code does, offline evidence and the 12 acceptance checks: `docs/aws/slices/core-audit/README.md`
- Migration stages and gates: `docs/aws/AWS-MIGRATION.md`
- Fixed allocation (21 functions, 11 buckets, 29 queues, 2 APIs, 10 schedules): `architecture/Fixed-Resource-Manifest.md`
