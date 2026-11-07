# Status log

The dated status banners and sections below were moved verbatim from `README.md` on 7 November 2026 when the README was rewritten as a standard project README. They keep their original dates and scope. Current deployment status: [AWS-STATUS-AND-NEXT-STEPS.md](../aws/AWS-STATUS-AND-NEXT-STEPS.md).

---

**Current status — 6 November 2026.** This repository runs locally through Docker Compose and also has a cloud deployment: see [AWS status](../aws/AWS-STATUS-AND-NEXT-STEPS.md). **Merging a change to a deploy path into `main` applies it to AWS automatically** ([how](../aws/OPENTOFU.md)). All data remains synthetic. The local instructions below are unaffected.

**Custom cloud sign-in — 5 November 2026, merged through PR #12 at `db682a9`.** The existing local sign-in design now has a Cognito SRP/MFA connection, with hosted OAuth as a rollback. Read [implementation, rollout and previews](../auth/custom-sign-in/README.md).

Staff authentication update: [split sign-in, authenticator setup, recovery and session controls](../auth/auth-2fa/IMPLEMENTATION.md). Enter email/password, then the six-digit code. New staff enroll their own authenticator; all roles can open Sign-in & security. Local sessions end after15 idle minutes or1 hour overall. Existing published demo accounts remain local fixtures.

AI reliability update: [same-model summary recovery and validation](../changes/ai-quality/IMPLEMENTATION.md). Qwen2.5 3B is unchanged; summary-only retry preserves task choices and source-based drafts remain subject to Agent review.

Agent UI/UX cleanup: [17 October review-action simplification](../changes/uiux-cleanup/REVIEW-ACTIONS.md) gives the panel two main actions, Save draft and Approve summary, with confirmed rejection under More actions. See the [26-issue implementation and validation](../changes/uiux-cleanup/IMPLEMENTATION.md) and [original investigation](../changes/uiux-cleanup/PLAN.md).

The [transcript and task review workspace](../changes/interaction-review/TRANSCRIPT-WORKSPACE.md) provides audio navigation, an immutable transcript, explicit draft saves and separate approval. Its initial implementation merged through PR #9 at `b1948ca`; the cleanup above records subsequent improvements and scoped verification.

# Scrooge Global Bank CRM — local integration build

> Course repository: https://github.com/cs301-itsa/project-2026-27T1-g4-t1. The runnable application and original contributor history are on the default branch `main`. Read [team setup instructions](../project/TEAM-DEVELOPMENT.md). OpenTofu definitions for the AWS allocation are in `tofu/`; running the application locally creates no AWS resources.

**Task filters — 15 October 2026.** Search, five status choices and unfinished-work shortcuts replace the completed/dismissed checkbox. [Walkthrough, scoped tests and screenshots](../changes/task-filters/README.md).

**Dated follow-ups — 15 October 2026.** Clear dated actions omitted by model extraction receive a bounded source check, with visible editable date recommendations and human approval preserved. Read [the correction, screenshots and remaining limits](../changes/f4-dated-followups/README.md). Existing saved proposals are not silently rewritten.

**AWS adapter preparation — 14 October 2026.** Real Data API, Cognito token, private S3, Bedrock/Textract/Transcribe and SQS/SES/audit-dispatch adapters now have offline contract tests. Read [what is built and how to integrate it](../aws/AWS-ADAPTERS.md). The local app remains the default and does not use them. Since then, the cloud runtime (`APP_ENV=aws`, `backend/app/lambda_handlers`) has been built on these adapters.

**Current demo build — 8 October 2026.** Start with [the 15-minute presentation plan](../demo/PROJECT-DEMO-PLAN-15-MINUTES.md), [input/KYC test matrix](../demo/INPUTS-AND-KYC-TEST-MATRIX.md), [demo pack](../../Scrooge-CRM-Demo-Pack/INDEX.html) and [maintained AWS migration plan](../aws/AWS-MIGRATION.md). Compose selects four clean demo clients and eight local services, with real Tesseract OCR, Whisper transcription and Ollama model proposals. The published staff credentials remain local fixtures. The optional client chat simulator requires the [demo build and server capability](../changes/uiux-cleanup/IMPLEMENTATION.md#optional-local-demo-tools); it is not a live Meta connection.

This is the first application implementation using the supplied TypeScript frontend and the selected Python modular backend. The Compose build described here runs locally and all data is **synthetic only**. The cloud deployment uses separate Lambda entry points, not this Compose stack; read [the migration plan](../aws/AWS-MIGRATION.md) for how they relate.

## Staff frontend

The interaction review panel now leads with the original filename, summary and compact task cards. See [the cleanup and scoped verification](../changes/interaction-review/README.md).

See [file selection and interaction capture](../changes/upload-experience/README.md) for recording, previews, document batches, draft protection and upload recovery.

The staff CRM provides role-specific navigation, a commitment-led dashboard, Client 360, accounts/transactions, staff operations, imports/audit, interaction proposals, evidence and KYC review. The navy/warm/emerald design system, responsive layouts, shared dialogs/feedback and lazy-loaded feature sections preserve the real backend integration and guarded decisions. See [design decisions and researched references](../changes/frontend-redesign/Design-and-Research.md) and [the scoped mascot review](../changes/frontend-redesign/Mascot-Review.md). See the [dated verification record](../changes/frontend-redesign/Verification.md) for the tested code snapshot, results and remaining limitations.

Normal frontend builds now include the reviewed Scrooge runtime artwork, themed waiting/recovery states and one workspace credit area. The user approved project use on 15 October; see [theme behavior, provenance and verification](../changes/scrooge-theme/README.md). Original GIF/ZIP packs, temporary derivatives and raw browser/session/runtime artifacts remain outside source control. [Selected synthetic screenshots](../changes/frontend-redesign/screenshots/README.md) provide actual review evidence. Visible Icons8 attribution and an About & credits disclosure are included; the recorded project approval is not an independently inspected rights certificate. This frontend change creates no AWS resources and does not establish cloud, provider, performance or banking acceptance.

## Start here

Open the [team handoff reader](../../team-instructions/index.html) or [ordered setup and migration instructions](../../team-instructions/00-START-HERE.md).

Use the [course application repository](https://github.com/cs301-itsa/project-2026-27T1-g4-t1) and [team setup guide](../project/TEAM-DEVELOPMENT.md). Clone the repository and start from the default branch `main` before starting Docker. Give your coding assistant this repository's `AGENTS.md`, the migration guide and a concrete task. Changes use reviewed task branches off `main`. No pull request is created unless the user explicitly requests one. Synthetic banking demo inputs are included; model downloads and runtime state are not.

Read [the role and tab walkthrough](../demo/ROLE-AND-TAB-WALKTHROUGH.md) for Agent/Admin/Root responsibilities and why Accounts differs from Transactions. The [13 October frontend verification](../changes/frontend-redesign/Verification.md) records the redesign checks; the [9 October UI review](local-acceptance/Role-UI-Review.md) preserves earlier three-role evidence.

Install Docker Desktop with Linux containers, then open a terminal in this folder:

```sh
docker compose up --build -d
docker compose ps
```

Download the current local model once (about 1.9 GB; the model volume persists):

```sh
docker compose exec ollama ollama pull qwen2.5:3b
```

Compose defaults to `qwen2.5:3b`; set `OLLAMA_MODEL` before startup only when intentionally testing another installed model. The larger model improved extraction coverage, but actual trials still found categorization mistakes. Review and edit every proposal; the model is not approved for autonomous decisions.

Open **http://localhost:3000**. The local mail inbox is **http://localhost:8025**. API documentation is **http://localhost:8000/docs** and health is **http://localhost:8000/health**. Every host port is bound to localhost.

Use a synthetic staff account:

| Role | Email |
|---|---|
| Agent A | weiming.tan@staff.scroogebank.internal |
| Agent B | sarah.jenkins@staff.scroogebank.internal |
| Administrator | marcus.lee@staff.scroogebank.internal |
| Root Administrator | jane.root@staff.scroogebank.internal |

The **local fixture** password is `LocalOnly!301`. Add the **local fixture** authenticator secret `JBSWY3DPEHPK3PXP` to an authenticator app, or generate its current six-digit code:

```sh
docker compose exec api python -m app.auth
```

A code is single-use per account. Wait for the next 30-second code when signing into the same account again. These published synthetic credentials are deliberately unsuitable for deployment. Cloud startup is blocked while fixture identity/providers remain.

## December voice inputs and editable follow-up dates

Use the revised recordings in `Scrooge-CRM-Demo-Pack/03-voice-memos` and `03-meeting-audio`. Explicit deadlines are in December 2026. Previously uploaded October recordings keep their original bytes/transcripts; upload the revised file as a new source.

AI suggestions are optional and start unselected. Expand **Make this a follow-up task** to review its recommended date, edit the date/action, and save a task proposal. Dismiss needs no date. You can approve a reviewed summary with zero tasks.

## Try the integrated workflows

1. Sign in as an Agent. Open My Clients, create a synthetic client, and verify it manually. New unverified clients are INACTIVE but visible for follow-up. Create an account from Accounts; monetary changes remain the external source's responsibility.
2. Edit a client. The SQL commit saves a revision and a notification job together. The separate worker sends a synthetic email to Mailpit. A stale form gets a 409 instead of overwriting another update.
3. Sign in as Administrator. Open Ingestion Runs and start an import. The worker calls a separate HTTP banking source, validates manifest/hash and imports synthetic transactions and balance snapshots. Administrators cannot read balances or transactions through the staff API.
4. In a client's Interactions tab, save a note, receive a simulated client chat, or upload a meeting recording. Actual Whisper reads audio bytes; actual Ollama proposes grounded information from the saved text. Wait for background results and inspect errors. Only an Agent's explicit approval creates an approved interaction. Use the supplied four-minute meeting or short voice notes; do not treat the reference transcript as a provider result.
5. Upload synthetic PDF/TIFF/JPEG/PNG files in Documents / Onboarding. Actual files are registered, checked and saved privately with a digest. Tesseract creates typed profile, date and financial candidates with source lineage. Declare the client's wealth sources, inspect originals and mismatch/duplicate/low-confidence findings, then resolve each candidate before approval. OCR can require manual corrections; it does not establish document authenticity or sanctions clearance.
6. In KYC, explicitly record and review all six risk factors before confirming the prototype suggestion. Unknown inputs remain awaiting review. Record contact and actual response, handle HOLD and complete a review only when required evidence/state permits. Existing approved onboarding evidence can be reused for periodic review. Email acceptance is separate from actual response. The worker sweeps due tasks and reviews; these alter CRM workflow only.

Use Agent B to test cross-owner denial. Root manages Administrators; Administrators manage Agents. Disabling an Agent with clients requires reassignment and immediately revokes local sessions. All protected API calls recheck active staff/current ownership.

## What is running

| Container | Responsibility |
|---|---|
| frontend | Compiled React/TypeScript UI, Nginx, same-origin API proxy |
| api | Python FastAPI Core HTTP entry and ordinary feature methods |
| worker | Durable SQL-backed publication, claims, notifications, imports and scheduled work |
| worker-media | Bounded real OCR, transcription and AI work, separate from mail/schedules |
| postgres | Persistent local PostgreSQL database |
| source | Independent synthetic banking HTTP source, no CRM database access |
| mailpit | Captures local test emails; no real email delivery |
| ollama | Local Qwen model server; downloaded model persists in a separate volume |

SQL is the local queue adapter; it does **not** emulate SQS. Private mounted files are the local object adapter; they do **not** prove S3 IAM, KMS, Object Lock or versioning. The AWS allocation is 21 Lambda deployments, 11 buckets, 29 queues, 2 APIs and 10 schedules for one environment, defined in `tofu/`. The local Compose build does not use those resources.

## Persistence, tests and stopping

PostgreSQL and uploaded objects use named Docker volumes. Refreshing a browser or recreating API/worker containers retains data. To pause:

```sh
docker compose stop
```

To resume:

```sh
docker compose start
```

To remove containers but retain data:

```sh
docker compose down
```

## Reset all local demo data

With Docker Desktop running and Python installed, sign out of the CRM and run these commands from this project folder. First check the target without deleting anything:

```sh
python scripts/local/reset-demo-data.py
```

To intentionally erase all local demo progress and restore the clean demo seed:

```sh
python scripts/local/reset-demo-data.py --execute-local-reset
```

**This clears interactions, AI proposals, tasks, uploaded documents, onboarding/KYC decisions, jobs, audit history, sessions and Mailpit emails.** It restores four unverified, inactive clients, four demo staff accounts and two seeded accounts. Your source code, demo input files and downloaded Whisper/Ollama model caches are preserved. AWS and unrelated Docker projects are untouched.

The script verifies its local Compose/database/object targets, stops writers, clears the runtime data, reseeds and restarts the application. Wait for it to finish, refresh http://localhost:3000 and sign in again with the published local credentials and a current authenticator code. Background schedules can populate fresh synthetic imports after the reset; cleared interaction/document/KYC workflows stay empty until you use them.

See [the full reset guide](../demo/DEMO-DATA-RESET.md) and [latest reset receipt](receipts/Demo-Reset-Receipt.json) for scope and verification.

## Run tests

For backend checks, create a Python 3.12 virtual environment, install `backend/requirements-dev.txt`, then run `python -m pytest tests -q` from `backend/`. Frontend checks are `npm ci`, `npm run lint`, `npm run build` from `frontend/`. Tests use isolated synthetic stores; PostgreSQL integration has separate explicit configuration.

See [implementation plan](../project/IMPLEMENTATION-PLAN.md), [review register](../project/REVIEW-REGISTER.md) and [test evidence](../project/TEST-EVIDENCE.md) for exact implemented scope and remaining work. Local tests do not establish the 1,000 monthly Agents/100 concurrent users requirement, five-second browser response, AWS failover, bank compliance or the USD400 ceiling.

## Maintained AWS migration plan — 8 October 2026

Read [AWS-MIGRATION.md](../aws/AWS-MIGRATION.md) for the actual eight-service local-to-AWS mapping, ordered implementation/test gates and change-maintenance rule. Real local OCR, transcription and Ollama processing do not establish cloud acceptance. Update that plan whenever implementation changes affect an adapter, API/event, data store, permission, schedule or resource.
