# Scrooge Global Bank CRM

A staff-facing CRM for a private bank, built for CS301 (ITSA) by Group 4, Team 1. Relationship managers (Agents) manage clients, capture meetings and messages, review AI-drafted summaries and tasks, onboard clients from uploaded documents, and run KYC reviews. Administrators and a Root administrator manage staff and oversight.

The system runs on AWS in `ap-southeast-1` and is defined with OpenTofu. The same code also runs locally through Docker Compose for development.

> **All data is synthetic.** This is a course prototype. It has not been accepted for banking use, and load, failover and cost acceptance are still open (see [Status and limitations](#status-and-limitations)).

- Staff web app: https://itsag1t7.com (sign-in through Amazon Cognito with an authenticator code)
- API health: https://api.itsag1t7.com/health

## Features

- **Client 360, accounts and transactions.** Role-aware views of clients, accounts, balances and transactions. Admins cannot read balances or transactions. [Role and tab walkthrough](docs/demo/ROLE-AND-TAB-WALKTHROUGH.md).
- **Interaction capture.** Notes, email, simulated WhatsApp, meeting audio and documents become interaction sources with the original file kept and linked.
- **AI-assisted review.** Transcription (Amazon Transcribe) and extraction (Amazon Bedrock) propose a summary, facts and dated follow-up tasks. Nothing is applied until an Agent edits and approves it.
- **Onboarding and KYC.** Document OCR (Amazon Textract) produces candidates with source lineage that a person resolves. Six-factor risk review, client contact and response are recorded separately.
- **Daily banking import.** A separate source API feeds transactions and balance snapshots, verified by manifest and hash.
- **Reminders and email.** Due-task reminders and KYC notices, sent through Amazon SES with delivery feedback kept separate from a client's actual response.
- **Independent audit trail.** Audit events are captured after the business outcome, delivered to an S3 bucket with Object Lock (Governance mode), and survive audit-path failures.
- **Access control.** Roles are Agent, Admin and Root. Every call re-checks that the staff member is active and owns the client, and edits use optimistic versions (stale saves return 409).

## Architecture

```
Browser ── CloudFront (OAC, WAF) ── S3 SPA bucket
   │
   └── API Gateway (Cognito authorizer) ── core Lambda ── Aurora PostgreSQL (Data API)
                                              │
                                              └── outbox ── publisher ── SQS queues ── worker Lambdas ── Textract / Transcribe / Bedrock / SES
Source API (IAM/SigV4) ── manifest ── fetch ── processor ──► Aurora
audit capture ── audit-q ── audit-writer ──► S3 audit bucket (Object Lock)
```

| Concern | AWS service | Code |
|---|---|---|
| SPA hosting | S3 + CloudFront with Origin Access Control, WAF | `frontend/` |
| HTTP API | API Gateway REST API with a Cognito authorizer, one `core` Lambda (FastAPI through Mangum) | `backend/app/main.py`, `backend/app/lambda_handlers/core.py` |
| Database | Aurora PostgreSQL Serverless v2 (writer and reader) accessed with the RDS Data API | `backend/app/db_dataapi.py`, `backend/migrations/` |
| Identity | Cognito user pool, SRP sign-in, mandatory TOTP | `backend/app/auth_cloud.py`, `frontend/src/auth/` |
| Async work | Publisher Lambda, 13 SQS work queues with their DLQs, worker Lambdas | `backend/app/lambda_handlers/` |
| Documents, audio, AI | Textract, Transcribe, Bedrock | `backend/app/aws/`, `document_cloud.py`, `audio_cloud.py` |
| Imports | HTTP API (IAM only) backed by `manifest`; `fetch` and `processor` Lambdas; raw and quarantine buckets | `backend/app/imports.py`, `source_export.py` |
| Email | SES send, receive and feedback events | `lambda_handlers/notify_worker.py`, `email_adapter.py`, `feedback_worker.py` |
| Audit | Capture, audit-writer, S3 bucket with Object Lock | `backend/app/audit.py`, `lambda_handlers/audit_writer.py` |
| Infrastructure | OpenTofu: a foundation stack and a workloads stack | `tofu/`, `tofu/workloads/` |

One environment is **21 Lambda functions, 11 S3 buckets, 29 SQS queues (13 work, 13 DLQ, 3 delivery-failure), 2 APIs and 10 schedules**, all sharing one arm64 container image. The allocation is fixed in [architecture/Fixed-Resource-Manifest.md](architecture/Fixed-Resource-Manifest.md) and asserted by the OpenTofu tests. `deploy/slices.txt` selects which function groups ("slices") are deployed.

## Tech stack

- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS 4, `aws-amplify` for Cognito
- **Backend:** Python 3.12, FastAPI, boto3 AWS adapters; psycopg and PostgreSQL for local runs
- **Infrastructure:** OpenTofu, GitHub Actions (OIDC to AWS)
- **Local only:** Docker Compose, Tesseract, faster-whisper, Ollama (Qwen2.5 3B), Mailpit

## Repository layout

```
backend/            Python application (app/), SQL migrations, Lambda and local Dockerfiles, tests
  app/lambda_handlers/   one module per Lambda function
  app/aws/               AWS service adapters (Data API, Cognito, S3, SQS, SES, Textract, Transcribe, Bedrock)
frontend/           React/TypeScript SPA, browser and contract tests
tofu/               OpenTofu foundation stack (network, Aurora, Cognito, buckets, queues, edge, alarms)
tofu/workloads/     OpenTofu workloads stack (Lambdas, triggers, schedules, APIs, CloudFront, WAF)
deploy/slices.txt   Deployed function slices
architecture/       Fixed resource manifest and draw.io baseline
scripts/            Release and AWS tools at the root (deploy.sh, migrate.py, release-*.sh, seed-cloud.*);
                    local/ Compose checks and demo reset, demo/ demo-pack generators, channels/ SES and WhatsApp smoke tests
docs/               aws/ (plan, status, OpenTofu, slices/), auth/, changes/, demo/, project/, archive/; index in docs/README.md
Scrooge-CRM-Demo-Pack/   Synthetic demo inputs (documents, voice memos, meeting audio)
team-instructions/  Team handoff reader
compose.yaml        Local runtime
.github/workflows/  crm-checks.yml (CI) and deploy.yml (plan and apply)
```

## Getting started locally

The local stack rehearses the application with local stand-ins for AWS services: a SQL job queue, a private file volume, Tesseract, Whisper, Ollama and Mailpit. It creates no AWS resources and does not prove IAM, KMS, Object Lock or provider behaviour.

**Prerequisites:** Git, Docker Desktop with Linux containers, and 16-32 GB RAM with spare disk for images and models.

```sh
git clone https://github.com/cs301-itsa/project-2026-27T1-g4-t1.git
cd project-2026-27T1-g4-t1
docker compose up --build -d
docker compose exec ollama ollama pull qwen2.5:3b   # about 1.9 GB, once
```

| Service | URL |
|---|---|
| App | http://localhost:3000 |
| Mail inbox (Mailpit) | http://localhost:8025 |
| API docs | http://localhost:8000/docs |
| Health | http://localhost:8000/health |

Local services: `frontend`, `api`, `worker`, `worker-media`, `postgres`, `source` (mock banking source), `mailpit` and `ollama`. All ports are bound to localhost.

**Local sign-in (synthetic fixtures, never for AWS).** Password `LocalOnly!301`. Authenticator secret `JBSWY3DPEHPK3PXP`, or print the current code with `docker compose exec api python -m app.auth` (a code works once per account; wait for the next 30-second code to sign in again).

| Role | Email |
|---|---|
| Agent A | weiming.tan@staff.scroogebank.internal |
| Agent B | sarah.jenkins@staff.scroogebank.internal |
| Administrator | marcus.lee@staff.scroogebank.internal |
| Root Administrator | jane.root@staff.scroogebank.internal |

Use Agent B to test cross-owner denial. The AI model is not approved for autonomous decisions, so review and edit every proposal.

```sh
docker compose stop      # pause
docker compose start     # resume
docker compose down      # remove containers, keep data
```

**Reset demo data** (clears interactions, proposals, tasks, documents, KYC decisions, jobs, audit history, sessions and Mailpit; keeps source code and model caches):

```sh
python scripts/local/reset-demo-data.py                 # dry check, deletes nothing
python scripts/local/reset-demo-data.py --execute-local-reset
```

Details: [demo data reset](docs/demo/DEMO-DATA-RESET.md). To walk through the workflows with the supplied inputs, use the [demo runbook](docs/demo/DEMO-RUNBOOK.md), the [15-minute demo plan](docs/demo/PROJECT-DEMO-PLAN-15-MINUTES.md) and the [input and KYC test matrix](docs/demo/INPUTS-AND-KYC-TEST-MATRIX.md). For frontend-only development see [frontend/README.md](frontend/README.md).

## Deploying to AWS

OpenTofu owns all infrastructure. `scripts/deploy.sh` and `.github/workflows/deploy.yml` are the only deployment automation, and nothing automates `destroy`.

- **Pull request into `main`:** the Deploy workflow runs a plan, and the `plan-gate` check fails if it does not succeed.
- **Merge to `main`:** a change under `tofu/`, `backend/`, `frontend/`, `deploy/` or the deploy scripts **applies to AWS automatically**, with no approval wait. The reviewed pull request and its plan are the approval. Pending database migrations run before any image update, and a frontend change releases the SPA last. Documentation-only changes do not deploy.
- **Destroy guard:** an unattended apply refuses any plan that destroys or replaces a resource.
- **Manual runs** (Actions, Deploy): `plan`, `apply`, `rollback` and `rollback-spa`. Rollback does not roll the database back.

From a workstation with deploy-role credentials:

```sh
scripts/deploy.sh check                 # offline fmt, validate and tests for every stack and module
scripts/deploy.sh plan                  # check the account, plan foundation and workloads
scripts/deploy.sh apply [--spa]         # plan, typed approval, apply; builds the image if backend/ changed
```

`deploy/slices.txt` must list exactly the deployed slices (`core-audit`, `imports`, `channels`, `transcribe`, `reminders-kyc-notify`, `ai`, `textract`); one left out is planned for removal. A change that adds a slice's handlers must add the slice to this file in the same change. Migrations are in `backend/migrations/` and run with `scripts/migrate.py` (plan by default) or `scripts/migrate-aurora.sh`.

Some resources are created by hand and never touched by the stacks: the remote state bucket, the IAM deploy role, the Route 53 zone `itsag1t7.com` and its registration, and the SES domain identity. The one-time setup, GitHub environments and variables, and rollback details are in [docs/aws/OPENTOFU.md](docs/aws/OPENTOFU.md) and [docs/aws/AWS-STATE-BUCKET-AND-DEPLOY-ROLE.md](docs/aws/AWS-STATE-BUCKET-AND-DEPLOY-ROLE.md). Teardown is for the end of the project and needs an explicit request: [docs/aws/AWS-APPLY-AND-TEARDOWN.md](docs/aws/AWS-APPLY-AND-TEARDOWN.md).

## Configuration

No credentials are committed. `*.tfvars`, `backend.hcl`, state files and `.env` files are git-ignored; `backend/.env.example` and `frontend/.env.example` hold reference values. Frontend `VITE_*` variables are public.

| Group | Variables |
|---|---|
| Runtime | `APP_ENV=aws` (cloud) or `local`; `ENABLED_JOB_KINDS` |
| Database | `AURORA_CLUSTER_ARN`, `AURORA_SECRET_ARN`, `AURORA_DATABASE` |
| Identity | `COGNITO_USER_POOL_ID`, `COGNITO_CLIENT_ID` |
| Storage and encryption | `AWS_BUCKET_*` (audit, evidence, audio, transcript, mime, raw, quarantine, source), `AWS_KMS_KEY_ARN` |
| Queues | `AWS_QUEUE_URL_*` (ingestion, audit, doc, audio, ai, notify, reminder, kyc, mime, feedback and result queues) |
| Providers | `BEDROCK_MODEL_ARN`, `SES_FROM_ADDRESS`, `SOURCE_API_URL` |
| SPA build | `VITE_COGNITO_DOMAIN`, `VITE_COGNITO_USER_POOL_ID`, `VITE_COGNITO_CLIENT_ID` |

OpenTofu generates the cloud values and sets them on each Lambda. In `APP_ENV=aws` the application refuses to start while any local adapter or published fixture credential is selected. Read [docs/aws/AWS-ADAPTERS.md](docs/aws/AWS-ADAPTERS.md) before changing a provider adapter.

## Testing

```sh
python scripts/check-repository.py && python scripts/test-repository-check.py   # tracked-file safety scan

cd backend && python -m pytest tests -q          # Python 3.12 venv with requirements-dev.txt
cd frontend && npm ci && npm run lint && npm run build && npm run test:uploads    # Node 22.12+
scripts/deploy.sh check                          # OpenTofu, no AWS credentials needed
```

CI (`.github/workflows/crm-checks.yml`) runs the safety scan, backend tests with native OCR, the frontend build and contract tests, browser regressions and Compose validation. Tests use isolated synthetic stores and never point at a shared database. They make no live AWS calls. Do not use `apply` for validation. Evidence and its limits: [docs/project/TEST-EVIDENCE.md](docs/project/TEST-EVIDENCE.md).

## Status and limitations

At 7 November 2026 on `origin/main` `79d0860`: 21 `g4t1-crm-prod-*` Lambda functions exist in account `426909276917`, all 13 queue consumers are enabled, `https://api.itsag1t7.com/health` reports `environment: aws` on the Aurora Data API, and the SPA at https://itsag1t7.com responds. These were read-only checks at 06:40 UTC. A deployed function is not necessarily taking useful work, so per-slice activation, the Deploy history and what was not verified are in [docs/aws/AWS-STATUS-AND-NEXT-STEPS.md](docs/aws/AWS-STATUS-AND-NEXT-STEPS.md).

Known open items:

- **Document dead-letter queue:** `dlq-doc-q` holds one message from about 06:10 UTC on 6 November and its alarm is firing; the cause is not known. It expires on its own around 20 November if nothing is done.
- **Aurora:** four instances exist where two are expected, which probably adds standing cost. The team intends to remove the two extra ones, pending a team decision.
- **Email:** SES has production access, inbound receiving is set up, the email consumer was switched on at 04:30 UTC and Agent-facing availability (`EMAIL_INTAKE_AVAILABLE`) at 06:07 UTC. An operator reported a plain-text email and an email with a PDF being received and processed; duplicate, refusal, authentication-negative, other-role and audio cases and the KYC-only reply-to are not accepted.
- **AI drafting** uses Amazon Nova Pro; draft quality is not accepted. A test email's draft returned no model tasks before PR #38, which has since been deployed and not re-tested.
- **Not verified:** the applied database migrations were not read, and mixed load (1,000 monthly Agents, 100 concurrent users), Aurora failover and restore, and pricing against the USD 400 ceiling (the project alert budget is USD 300, set under it) are not tested.
- Real WhatsApp is not integrated; the channel is a signed test webhook.
- Local OCR, Whisper and Ollama results do not establish Textract, Transcribe or Bedrock behaviour.

Earlier dated status notes are kept in [docs/archive/STATUS-LOG.md](docs/archive/STATUS-LOG.md).

## Documentation

| Topic | Document |
|---|---|
| Full documentation and script indexes | [docs/README.md](docs/README.md), [scripts/README.md](scripts/README.md) |
| Working rules for contributors and coding assistants | [AGENTS.md](AGENTS.md), [docs/project/TEAM-DEVELOPMENT.md](docs/project/TEAM-DEVELOPMENT.md) |
| Local-to-AWS mapping and maintained plan | [docs/aws/AWS-MIGRATION.md](docs/aws/AWS-MIGRATION.md) |
| Current deployment state | [docs/aws/AWS-STATUS-AND-NEXT-STEPS.md](docs/aws/AWS-STATUS-AND-NEXT-STEPS.md) |
| Infrastructure, pipeline, rollback | [docs/aws/OPENTOFU.md](docs/aws/OPENTOFU.md) |
| Slice runbooks | [core-audit](docs/aws/slices/core-audit/README.md), [imports](docs/aws/slices/imports/README.md), [channels](docs/aws/slices/channels/README.md), [transcribe](docs/aws/slices/transcribe/IMPLEMENTATION.md), [textract](docs/aws/slices/textract/README.md), [ai](docs/aws/slices/ai/README.md), [reminders, KYC, notify](docs/aws/slices/reminders-kyc-notify/README.md) |
| Authentication | [custom sign-in](docs/auth/custom-sign-in/README.md), [staff 2FA](docs/auth/auth-2fa/IMPLEMENTATION.md), [account security](docs/auth/cloud-security/README.md) |
| Change records | [AI quality](docs/changes/ai-quality/IMPLEMENTATION.md), [interaction review](docs/changes/interaction-review/README.md), [upload experience](docs/changes/upload-experience/README.md), [task filters](docs/changes/task-filters/README.md), [dated follow-ups](docs/changes/f4-dated-followups/README.md), [UI/UX cleanup](docs/changes/uiux-cleanup/IMPLEMENTATION.md) |
| Plans, reviews, evidence | [implementation plan](docs/project/IMPLEMENTATION-PLAN.md), [review register](docs/project/REVIEW-REGISTER.md), [test evidence](docs/project/TEST-EVIDENCE.md) |
| Team handoff | [team-instructions/00-START-HERE.md](team-instructions/00-START-HERE.md) |

## Contributing

Work on a task branch off `main`; do not push to `main` or open a pull request unless asked. Keep documentation, tests and [docs/aws/AWS-MIGRATION.md](docs/aws/AWS-MIGRATION.md) current with any change to an endpoint, table, worker kind, provider, schedule, permission or resource. Preserve the original Git history: integrate with normal merges, never squash or rebase over authors or dates. Remember that merging a deploy-path change to `main` deploys it to AWS.

Contributor history is in `git log`.

## License

No license file is included in this repository.
