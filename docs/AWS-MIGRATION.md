# Cloud account Security page — 4 November 2026 (PROPOSED)

The signed-in Security implementation and ordered AWS release are in [cloud-security/README.md](cloud-security/README.md), with [scoped verification](cloud-security/VERIFICATION.md). Proposed course branch `keane/security-release` adds own-account password/MFA operations, cloud session management, the self-service OAuth scope and migration 0003. Deployment has not been performed. The cloud route restrictions in the older snapshot below describe its pre-fix code. As of 5 November, approved `scripts/deploy.sh apply` runs pending database migrations after foundation and before images/workloads, stopping the release on SQL failure; plan-only mode lists local filenames/hashes without a SQL connection. GitHub Apply installs pinned migration dependencies. Verify the deployment role's Data API/secret permissions, SQL DDL privileges and production approval gate before running it. Then release the Cognito-mode SPA. Keep the existing hosted-login branding and local Docker/auth flows.

# Earlier core-audit cloud slice — 3 November 2026 (based on `096951e`)

Code for the first cloud slice; **applied to AWS on 4 November 2026 with triggers and schedules off, acceptance checks not complete** (see [AWS-STATUS-AND-NEXT-STEPS.md](AWS-STATUS-AND-NEXT-STEPS.md)). [What changed, design choices, offline evidence and in-account acceptance checks](aws-core-audit/README.md).

- **Runtime:** `APP_ENV=aws` selects Aurora Data API (`db_dataapi.DataApiConnection`, `?`→`:pN`), Cognito bearer identity (`auth_cloud`) and fails closed on any local adapter, provider or fixture file (`runtime.assert_runtime`). Local Compose/SQLite behaviour is unchanged.
- **Tables (migrations, not `db.initialize`):** `staff_identities`, `cloud_sessions`, `audit_deliveries`, `schema_migrations`; `outbox.lease_until`, `outbox.attempts`. Runner `scripts/migrate.py` (plan by default), run through `scripts/migrate-aurora.sh`.
- **Endpoints on cloud:** session/activity/logout backed by `cloud_sessions`. Login, password, MFA, recovery, session list/revoke and `/users/{id}/password-recovery` → 404 `MANAGED_BY_IDENTITY_PROVIDER`. Staff provision/departure call Cognito admin APIs.
- **Workers:** Lambda entries for `core` (HTTP + `LIFECYCLE_REPAIR`), `publisher` (`PUBLISH`, AUDIT only), `capture` (`REPAIR`), `audit-writer` (`audit-q` → B10), `auth-worker` (acknowledge only). The other 16 refuse. Audit capture stays **in-process** in Core; the asynchronous capture invoke path is not built.
- **Configuration:** `ENABLED_JOB_KINDS`, `AWS_KMS_KEY_ARN`, `DATA_API_MAX_RESPONSE_BYTES` (backend); `VITE_AUTH_MODE`, `VITE_COGNITO_DOMAIN`, `VITE_COGNITO_CLIENT_ID` (public, frontend); `CLOUD_DEV_ORIGIN` (dev server only, Origin rewrite).
- **OpenTofu:** `enabled_job_kinds`, `schedule_state_overrides` (e.g. keep `lifecycle-repair` DISABLED until staff disable is verified in the account), KMS key env. Resource counts are unchanged (21 functions, 11 buckets, 29 queues, 2 APIs, 10 schedules).
- **Open:** in-account acceptance checks not run; live Aurora contract tests (`tests/live`) not run; client IP not captured on cloud; failed sign-ins not audited on cloud (auth-worker only acknowledges). Two foundation `tofu test` runs fail on the base infra commit `096951e` as well.

# AI summary recovery contract - 17 October 2026

[Same-model reliability increment](ai-quality/IMPLEMENTATION.md) adds the guarded summary-jobs route, private diagnostic metadata, original-quote mapping and transcription review notice. Keep source/client/proposal/owner/job fencing, saved edits, explicit approval and independent audit when wiring cloud consumers. The prepared Bedrock adapter shares claim/source-draft checks but rejects multi-chunk inputs under its two-call contract; native-schema capability, chunk orchestration, provider deadline/cost and live quality remain cloud gates. Local CPU models and planned resource allocations are unchanged; no deployment.

# Review action hierarchy - 17 October 2026

The [review-action simplification](uiux-cleanup/REVIEW-ACTIONS.md) changes presentation only. Keep existing APPROVE/REJECT/CLARIFY HTTP compatibility, guarded decisions and post-outcome audit. CLARIFY records status/feedback/lineage; it does not dispatch contact, assignment or model regeneration. Routine UI exposes Save draft and approval, plus secondary confirmed rejection. No endpoint/schema/provider/worker/configuration or resource-allocation change; no new cloud acceptance claim.

# How this local build moves to AWS

## Task status filters — 15 October 2026

Presentation-only status/search/shortcut filtering uses the existing list/update task APIs, versions and role/owner enforcement. No new endpoints, tables, adapters, Lambda functions or resource allocations. Reminder suppression and human approval remain unchanged. [Scoped local verification](task-filters/README.md).

## Dated follow-up coverage — 15 October 2026

The shared AI assembly now recovers bounded, exact source-grounded English dated actions omitted by model output. Optional `extractionMethod` and proposal `coverageNotice` distinguish source checks from model extraction and disclose output limits. Frontend recommendations prefill visibly and remain editable; tasks still require explicit selection and approval. Preserve these optional JSON fields in the job/proposal path. Reuse the same guards for local Ollama and prepared Bedrock adapters; rerun cloud-provider contract tests with the shared assembly changes. See [dated correction and actual evidence](f4-dated-followups/README.md). Existing proposals are unchanged until a new draft is generated. No API route/table/queue/resource allocation or deployed service changes; live model quality remains unaccepted.

## Adapter preparation — 14 October 2026

Real AWS service clients and offline contract tests now exist under `backend/app/aws`; see [the adapter inventory and integration sequence](AWS-ADAPTERS.md). This supersedes earlier statements that no adapter code exists, **not** the live-service acceptance gates. The current local FastAPI/database/storage/auth/workers still use their existing integrations. Cloud startup remains blocked; no env toggle makes the app deployable.

Data API named SQL/repositories/schema migration, Cognito PKCE/current-staff context, exact-version S3 registration/required headers, provider job/completion binding, durable SQS outbox/partial failures, SES feedback/reconciliation and audit receipts require application wiring. Do not feed the failure-swallowing local `worker.tick` directly into a queue callback. Transcribe input immutability and OCR trusted page dimensions need explicit implementation. Lambda handlers/images, IaC/IAM/events/CORS/concurrency and actual cloud security/load/recovery/cost/teardown tests remain open. Existing feature rules/resource counts and local Docker operation are unchanged.

The backend Docker image includes AWS SDK/JWT libraries for development; it remains a Uvicorn image. The course delivery includes this adapter preparation on `keane-and-srikar`; default main remains unchanged pending reviewed integration. No real AWS calls, deployment, shared demo reset or teardown is part of this change.

**Maintained plan — 9 October 2026.** Reviewed against the actual application files and Compose configuration. This supersedes descriptions of the current runtime as fixture-only. It does not change the planned resource allocation or authorize deployment. Start with the dated implementation map below, then follow the numbered migration stages.

The aim is to keep the feature rules and frontend while replacing local identity, database, object, queue and provider adapters. This is a concrete migration plan, not a claim that AWS deployment configuration is complete. No deployment is requested or performed now. The current seven-tab Draw.io and fixed resource manifest remain the target; counts alone do not settle every permission or policy.


## Current local implementation: what actually moves

### Frontend build and local branding

File capture uses shared selectors/recorders, client-scoped in-memory drafts and sequential document batches over existing registrations. The upload adapter has a two-minute transfer timeout and preserves uncertain acknowledgement outcomes. Recovery checks authorized original access, retries the same single-use registration and renews only explicitly expired unaccepted capabilities. Optional channel message IDs reuse the existing server deduplication contract. Cognito expiry/current-owner denials must override draft navigation warnings. Keep byte acceptance separate from processing and human approval when replacing local storage with S3; resumable transfer, durable drafts and new provider retry endpoints are not implemented. See [capture behavior and bounded verification](upload-experience/README.md).

The staff SPA includes role navigation, Client 360, proposal/evidence/KYC presentation, shared accessible feedback, local brand assets and lazy-loaded routes/sections. The frontend changes preserve the existing integration boundary: API endpoints/DTO meanings, backend source, schema, authentication and session logic, role/current-owner enforcement, versions, human decisions, audit semantics, workers, schedules and resource allocations are unchanged. No cloud deployment was performed or authorized.

The default build uses the original geometric bank monogram and emits no user-supplied character derivatives. Explicit `dev:demo`/`build:demo` modes serve/bundle files prepared by `frontend/scripts/prepare-mascot.py` in the ignored `frontend/.local-mascot` directory. Original artwork and raw browser/session/runtime artifacts are excluded from source control; selected synthetic screenshots are explicit review evidence. This local demo setup is not a licensed commercial asset package; Icons8 attribution does not resolve underlying character rights. Use the default monogram configuration for the migration artifact unless a separately approved licensed asset set replaces it.

The existing migration target remains an S3/CloudFront-hosted SPA with deployed API configuration and a real Cognito adapter. Local Vite demo middleware is development tooling, not a new AWS API, worker, bucket or runtime identity service. Preserve the current frontend's authorization-aware navigation while retaining authoritative server checks. Existing Cognito, IAM, Data API, S3/KMS/Object Lock, provider, load, failover and measured-cost gates remain outstanding. UI tests or screenshots do not satisfy them. See [design rationale](frontend-redesign/Design-and-Research.md) and the separate dated verification receipts for actual evidence.

### Role UI and directory corrections — 9 October 2026

The frontend now uses one shared role route map for navigation and explicit denied/not-found screens. Agent owns the seven client sections; Admin gets read-only client overview and operational audit/import screens; Root gets Admin management. Preserve both this UX and the server's exclusive role/current-owner enforcement when replacing local sessions with Cognito. Role UI guards do not replace backend authorization.

Admin GET /users now returns current non-deleted assigned-client counts; Root does not load client records to compute these counts. GET /clients risk-band filtering applies the current client projection's risk-confirmation/freshness rules before pagination and total counting. No new endpoint, table, worker or AWS resource was introduced. Port the query behavior to the Aurora/Data API adapter and preserve isolated creation/reassignment/unconfirmed-risk tests. The current risk filter computes all scoped matching profiles; test the required workload and use a persisted/indexed current-risk projection if necessary before accepting cloud performance.

Audit UI now supplies its existing offset cursor on page change, resets on filters and prevents stale responses from replacing newer results. New audit events can shift offset pages, so this is not an immutable export/snapshot. Stable audit pagination under concurrent writes remains an acceptance task. Staff last-sign-in metadata is not currently persisted by the local login adapter; the UI says Not recorded instead of Never. Implement an authoritative timestamp feed before presenting actual sign-in history after migration.

Responsive staff cards, transaction selectors/filters, disabled-state styling and tab descriptions move with the frontend. Actual three-role/phone browser checks and scoped40-test regression evidence are in [Role-UI-Review.md](local-acceptance/Role-UI-Review.md). They do not certify live Cognito provisioning/recovery, full physical-device/accessibility coverage, every mutation workflow, full project load, provider semantic quality or AWS security.

### Integrated corrections — 8 October 2026

Core API client detail/list projections now omit approved financial evidence facts from Admin responses; only the current owning Agent can access these private facts through the authorized feature paths. Preserve this restriction in the Cognito/API adapter and test both collection and individual-resource responses.

Import audit capture now includes safe processing status, start/end timestamps, accepted/rejected/processed counts and bounded row-index rejection reasons. Actual worker completion/failure emits this projection after business commit. Retained worker revision context allows independent repair after capture failure. Cloud capture/repair must preserve these facts without copying raw source rows, customer text or provider errors.

Local AI now defaults to Qwen2.5 3B. Actual model trials improved coverage but did not pass autonomous semantic classification quality. Optional undated follow-up candidates require Agent clarification, editing and dates before approval; do not map them directly to live tasks. Clarification advances the guarded control source version while retaining `generatedSourceVersion` and before/after decision lineage; changed source content remains stale. Unsaved proposal edits cannot be approved. Bedrock model choice, equivalent output quality and token cost remain separate migration gates.

Onboarding now supports typed financial/date/profile candidates and source-specific wealth declarations, with candidate-level human decisions and provenance. Risk policy LOCAL-PROTOTYPE-2026.2 requires explicit reviewed factors and checks input fingerprints; unknown or stale inputs cannot silently become confirmed LOW. Cloud schemas and DTOs must retain these fields, versions and dates. These are implementation corrections within the existing resource topology.

Your laptop is a rehearsal environment. The business rules can move; the laptop's service connectors cannot simply be renamed to AWS services. **Docker Compose is not the AWS deployment plan.** Uploading an image to ECR stores it; it does not create APIs, queues, permissions or database transactions.

| Actual file/service | Built locally now | Retain | Replace or add before AWS |
|---|---|---|---|
| `frontend/src`, frontend container | TypeScript HTTP UI, human decisions and original/result views | Screens, DTOs and pending/error workflows | Cognito PKCE/token handling, deployed API URL, S3/CloudFront asset hosting; never ship fixture identity switching |
| `backend/app/main.py`, `auth.py`, `staff_recovery.py` | FastAPI routing, current staff authorization, password/TOTP cookies, one-use recovery and session revocation | Role/current-staff decisions and authorization cases | API Gateway Lambda handler, Cognito issuer/audience/signature validation, provider lifecycle/recovery; remove local credentials and recovery delivery adapter |
| `core.py`, `features.py`, `reconciliation.py` | Profiles/accounts, F4 proposals/tasks, F5 candidate-specific human review, F6 risk/contact/response states | Domain rules, versions, ownership, money checks and explicit approval | Keep ordinary CRUD inside one Core deployment; expose trusted scheduled entry separately from HTTP dispatch |
| `db.py`, `records.py`, PostgreSQL container | Direct psycopg bounded pool, record/revision store, SQL filters/indexes and transactions | Logical transactional/optimistic-version semantics | Versioned schema migrations and repository boundary plus real Data API adapter; translate parameter/result types, transaction IDs and bounded queries |
| `jobs.py`, `worker.py`, general/media worker containers | Durable local SQL jobs/outbox, leases, fenced results, independent fast/media lanes | Stable identities, current-source checks, retries and suppression decisions | Real publisher acknowledgement and SQS handlers, per-function IAM/concurrency, partial batches, DLQs and failure destinations |
| `storage.py`, private object volume | Registered real uploaded bytes, hashes, authorization and original lineage | Accepted-source contract and read authorization | S3 exact versions, IAM/KMS policies, signed upload/read capabilities, event envelopes and lifecycle |
| `media.py` | Real Tesseract/PDFium and CPU faster-whisper with bounded child processes | Recognized/transcript result schema, provenance and human review | Textract/Transcribe Start/Result adapters, stable provider identifiers, asynchronous completion and scheduled reconciliation |
| `ai.py`, Ollama container | Real Qwen extraction, source minimization, schema/quote grounding, explicit proposal review | Grounding, unsupported-claim rejection and approval separation | Bedrock request/response adapter, independent model evaluation and token/cost limits; do not assume Qwen prompts behave identically |
| `imports.py`, `source.py`, source container | Separate manifest/bytes HTTP source, digest validation and synthetic transactions | Source separation, rejection/idempotency semantics | Independent source API/IAM/Manifest/private S3; SigV4 rather than public laptop URLs; checkpointed bounded importer |
| `channel_demo.py`, channel routes | Protected synthetic EMAIL/MIME and signed mock WhatsApp intake with bounded attachments | Normalization, dedupe, current-owner and attachment registration | SES receipt flow, selected real channel transport/signature validation; local sender is a demo, not WhatsApp Business integration |
| Mailpit, notification worker | Real captured SMTP sends and ACCEPTED/UNKNOWN separation | Saved attempts, no blind ambiguous resend, actual response distinction | SES verified identity/sandbox handling and correlated feedback worker |
| `audit.py`, independent audit jobs/files | Post-operation capture/repair, SQL events and original digest receipts | Business success survives audit failure; critical-field allowlist | Independent capture event adapter, protected S3 permissions/receipts, operational logs and CloudTrail |

There are **eight Compose services**, not eight deployed Lambdas. The current target is the manifest's **21 functions, 11 buckets, 29 queues, two APIs and ten schedules**. Several functions are tested locally as ordinary Python routines in a worker process. Use [the fixed resource manifest](../architecture/Fixed-Resource-Manifest.md) for the allocation; its historical statement that no application exists is superseded by this local build. Its AWS resources remain planned.

### Evidence already available, and its limits

- [Media HTTP receipt](Local-Media-HTTP-Receipt.json): genuine private upload → OCR/transcription → saved result. OCR never silently updates approved profile data. See [local media setup](LOCAL-MEDIA.md) for first model download/cache and supported formats.
- [Local load receipt](Local-HTTP-Load-Receipt.json): isolated PostgreSQL/native API, 40,000 clients, 1,000 staff, 100 authenticated active identities, 1,000 directory reads over ten seconds; 99.83 requests/second, zero errors, HTTP p95 65.42 ms. This is **not** sustained mixed-workload, browser-rendered five-second or Lambda/Aurora scaling acceptance.
- [Local recovery receipt](Local-Recovery-Receipt.json): isolated synthetic SQL/original/job/outbox backup and restoration with digest matching. This is **not** full live recovery, Aurora PITR, failover or an RPO/RTO guarantee.
- Browser receipts under `frontend/qa/` record scoped UI workflows. [Test evidence](TEST-EVIDENCE.md) records the actual checks; passing one receipt never marks every requirement complete.

The Compose SQL/object volumes are not bank-grade encryption or Object Lock. All current data must remain synthetic. Minimizing prompt text does not anonymize original documents/voice. Ten-minute audio, ten-page OCR and 20 MiB direct upload limits are prototype bounds, not a promise to process arbitrary documents in five seconds. Long jobs must promptly show saved pending/error states; final processing latency needs its own requirement interpretation and measurements.

### Local work to finish before paying for cloud tests

1. Build and exercise a repeatable synthetic demo: clean client onboarding, real original documents, recorded meeting, source import, human proposal approval, reminders and KYC contact/response. Keep expected outcomes separate from actual OCR/model output; disagreement cases should visibly require a person.
2. Expand negative tests: reassignment/disable during processing, stale source versions, duplicate channel messages, corrupted bytes, failed model/provider attempts and ambiguous email acceptance. Verify no unauthorized originals or monetary details leak to Admin/Root.
3. Add repeatable schema migrations and bounded repository interfaces around `db.py`/`records.py`. Avoid rewriting domain logic merely to hide SQL; explicitly inventory direct queries needing Data API conversion.
4. Measure sustained mixed reads/writes, concurrent media queues and input-to-rendered browser transitions. Add restart/replay and full synthetic backup/restore exercises. CPU/model downloads and warm caches must be stated in performance evidence.
5. Turn provider-quality/PII cases into a reusable acceptance set for both local and AWS adapters. Preserve manual fallback; a successful JSON response is not proof of safe AI quality.

## 1. Finish the local acceptance gate

The frontend must exercise the same HTTP contracts as the backend. Test each feature with current-owner checks, optimistic versions, real SQL persistence, real uploaded bytes, pending/result/error states and explicit human decisions. Stop/restart the worker around saved jobs and verify duplicate-safe progress. Keep original source lineage and actual contact-response evidence. Do not accept an instantaneous browser mock as job integration.

Current local builds use strict Python schemas, a generic versioned SQL record/revision store, a SQL queue and a private filesystem. This is a foundation. Before load tests, migrate important entities and searchable/scheduled fields to explicit indexed domain tables in line with the existing table mapping. The current indexed/filter-pushed-down JSON queries have a scoped 40,000-client HTTP read receipt. This does not prove arbitrary JSON queries, mixed writes or the cloud schema. Record schema migrations and backfills; do not silently treat the prototype store as the final Aurora schema.

Compose now runs real local Tesseract OCR, faster-whisper speech recognition and Ollama/Qwen interaction extraction without a paid cloud API or required GPU. Deterministic providers remain in isolated tests. Actual media checks exist, but local provider quality and semantics do not certify Textract, Transcribe or Bedrock. Evaluate each replacement separately using the same synthetic sources, expected outcomes, injection/PII cases and allowed Singapore model availability.

## 2. Freeze the contracts that stay

Keep React/TypeScript screens, typed HTTP DTOs, role/owner/verification checks, decimal money handling, optimistic versions, state machines, candidate/human separation, lineage and business intent semantics. Core remains one function with ordinary methods for users, clients, accounts, interactions, onboarding and KYC. An HTTP request never selects a privileged scheduled mode from its body.

Durable job/notification intents share the relevant business transaction. Audit capture happens independently after the outcome, then uses its own outbox/publication/delivery. A successful business change must survive audit failure. Capture accepted or queue published does not mean protected audit delivered or email delivered. Repair is limited to actual retained facts; reads/auth may be lost before accepted capture.

## 3. Replace the adapters deliberately

| Local component | AWS target | What must change and be tested |
|---|---|---|
| Password/TOTP/session-cookie fixture | Cognito OAuth2/OIDC + TOTP | Remove all seed credentials and local login. Implement browser PKCE/managed identity and validated token issuer/audience/signature/expiry. Resolve subject to current active SQL staff row. A valid token cannot override revoked role/ownership. |
| psycopg transaction adapter | Aurora PostgreSQL writer through RDS Data API | Implement BeginTransaction/ExecuteStatement/Commit/Rollback, typed parameter/result serialization, decimal and timestamp handling, payload bounds and retry/idempotency. This is not a connection-string replacement. Avoid adding RDS Proxy by default when using Data API. |
| Local SQL queue/polling process | Publisher + SQS + purpose-specific workers | Implement stable ID envelopes, transactional intent claims, SendMessage then mark publication, duplicate receipts, leases, visibility, max receives, partial-batch failures, DLQ alarms and controlled replay. SQL processing receipts carry forward as consumer idempotency semantics. |
| Mounted private objects | Registered versioned private S3 buckets | Issue short-lived capabilities after current authorization. Bind one accepted exact version, verify size/hash/type, separate original audio from immutable processing inputs, scope IAM/KMS. Implement bucket policies, encryption, lifecycle and exact-version original reads. Browser must not write processing prefixes. |
| Ollama/Qwen grounded proposal provider | Allowed-region Bedrock model | Mask/minimize source text, preserve source claims, validate output schema/evidence, block unsupported suggestions, evaluate quality/cost. No automatic approval. Pattern masking does not remove identity from original voice. |
| faster-whisper CPU transcription | Transcribe Start + Result | Persist stable job name and STARTING state, exact immutable processing input, completion event routing, bounded result handling and scheduled start/result recovery. Never wait for full transcription inside one invocation. |
| Tesseract/PDFium recognition | Textract Start + Result | Exact original version, stable provider token/job receipt, SNS/completion queue, pagination and current-source conditional results. OCR candidates do not prove authenticity and never automatically update approved client fields. |
| Independent local HTTP source | Source HTTP API + Manifest Lambda + private source S3 | Implement AWS_IAM/SigV4, exact manifest/schema/hash/version, scoped URL and timeouts/retries. Source remains outside CRM trust but inside Singapore AWS. It never gets CRM SQL permission. |
| Mailpit SMTP | SES + feedback worker | Approved destination/template, saved send attempt before request, ACCEPTED/UNKNOWN/FAILED semantics and feedback correlation. UNKNOWN must not blindly resend. SES delivery is not an actual client response. |
| Local worker sweeps | Ten Scheduler responsibilities on existing targets | Import, reminders, KYC, publisher, audit repair, Core lifecycle repair and four provider start/result repair modes. Configure bounded queries, time windows, state checks and controlled invocation permissions. |
| Local audit files/digests | Audit Capture + Publisher + Audit Writer + protected S3/receipts | Stable identities and filtered critical changes, exact sink version/digest, restricted query/operator roles and privileged project-end cleanup. Local filesystem digests are not Object Lock/tamper resistance. |
| Vite/Nginx frontend | S3 SPA origin + CloudFront OAC | Upload compiled dist assets to the dedicated SPA bucket, configure caching/HTTPS/CSP and API endpoint/auth. Build artifact bucket is separate from SPA origin. |

## 4. Define infrastructure with one owner

**PROPOSED at `bad9871` (branch `infra/opentofu-aws-2026-10-29`, not merged):** OpenTofu is the single IaC owner, replacing the earlier SAM/CloudFormation recommendation (SAM/CloudFormation is not selected). Do not let two tools manage the same resources. The definitions in `tofu/` are not deployed; the workloads stack deploys nothing until a slice is enabled, and triggers and schedules start disabled. See [OPENTOFU.md](OPENTOFU.md) for the layout, the manual (non-OpenTofu) items, open decisions and the offline checks. Offline tests are not deployment, IAM, cost or provider acceptance.

Allocate the planned **21 functions** to their actual responsibilities: Core, Publisher, AuditCapture/Reconciler, independent Manifest, import Fetch/Processor, Email/WhatsApp adapters, AudioStart/Result, AIWorker, ReminderDue/Worker, DocumentStart/Result, KYCDue/Worker, Notification/Feedback, AuthAudit and AuditWriter. Several local worker functions currently run in one development process. Split their deployment/event adapters and IAM permissions during migration; do not split ordinary client CRUD into separate deployments.

Define 11 purpose-specific buckets, 13 work queues/13 consumer DLQs/3 delivery-failure queues, Aurora writer/reader across two Singapore private subnets, two APIs, Cognito, CloudFront/OAC, WAF, schedules, certificates, logs, alarms, ECR and selected release tooling. Regional managed services are outside database subnets. Use least-privilege per-function roles and resolve outstanding SQL/KMS/secrets allocations. Keep a resource inventory and stack outputs for teardown.

## 5. Package and migrate in small slices

First build Linux Lambda-compatible Core and worker images; upload them to Singapore ECR. The current local Dockerfile runs Uvicorn and is **not a deployable Lambda image**. Lambda needs its runtime interface/client and a tested API Gateway or event handler. Select architecture consistently (arm64 or x86_64); do not upload a Windows/macOS native virtual environment.

Start with Cognito-authorized client create/read/update → Data API → independently delivered audit → browser. Then migrate imports, documents/audio, AI approval, reminders/KYC and notifications with real provider completions. Test each API/event adapter before enabling its queues/schedules. The 15-minute Lambda maximum constrains each bounded request/job stage; saved provider jobs outlive an invocation. Lambda scales execution environments of the same function, rather than needing a function for every CRUD operation.

Create a new cloud database schema through migrations. Seed only synthetic fixtures. Do not copy local session rows, passwords, TOTP seeds, private upload capabilities or workstation runtime directories to AWS. Cloud initial Root setup is a separate controlled bootstrap. Cloud ingress permissions cannot be inferred from local Docker networking.

## 6. Prove operation and control cost

Run actual Cognito MFA/revocation, IAM/SigV4, Data API transaction/ambiguity, S3 version/KMS/policy, real provider pagination/completions, queue replay, PII/log-redaction and negative authorization tests. Measure full input/internal event to browser-rendered pending/error/final changes, not API acknowledgement alone. Load targets are 1,000 monthly Agents, 100 concurrent users, 30,000–40,000 clients and a bounded approximately100rps stress scenario. Record actual configuration and measured limits.

Demonstrate Aurora failover and restore, original-object recovery, worker crash/replay, provider failure, notification UNKNOWN and audit sink outage. Set explicit reserved concurrency/timeouts/memory based on downstream limits and measurement. No provisioned concurrency or 24/7 compute should be assumed. Aurora storage, retained files, logs and other standing resources can still cost money while idle.

Reprice the current resource/usage configuration in the AWS Calculator using **USD400, Weeks5–12, no Free Tier/credits**. The previous USD349.15 service estimate is historical planning evidence; this application build does not prove the same cost. Measure new repair/staging/notification/audit workload before deployment. Start with a small controlled cloud test and budget/usage alarms; an alarm is not a hard spending cap.

## 7. Make teardown verifiable

Tag every resource with project/environment/owner and manage it through one stack or documented dependencies. A teardown runbook must pause schedules/ingress, drain or deliberately discard synthetic work, delete exact object versions/delete markers, handle approved Governance-lock bypass, remove DB/backup/snapshot resources under the no-retention project decision, delete stack resources and then inspect residual ECR images, logs, buckets, snapshots, secrets, keys, DNS/certificates and queues. Do not configure irreversible Compliance retention in a disposable prototype.

IAM generally is not the principal running cost, but dangling charged resources matter. Stack deletion alone does not prove no residual charge. Preserve a pre-delete inventory and a post-delete residual check; no wildcard account-wide deletion. Writing this plan does not authorize actual cloud deletion.

## References checked for this build

- [FastAPI container deployment](https://fastapi.tiangolo.com/deployment/docker/)
- [AWS Lambda container image requirements](https://docs.aws.amazon.com/lambda/latest/dg/images-create.html)
- [Psycopg transaction management](https://www.psycopg.org/psycopg3/docs/basic/transactions.html)

Project source-of-truth remains the current decision ledger, original brief/Q&A, API/data/event/audit mappings and seven-tab fixed-resource drawing. The current application is explicitly marked local-only until these cloud adapters and gates pass.

## Ordered implementation worklist and stop/go gates

| Stage | Concrete code/configuration work | Gate before proceeding |
|---|---|---|
| 1 — Freeze local contracts | Save OpenAPI/typed DTOs, domain tests, demo expectations and versioned schema; inventory environment variables | Repeatable local behavior, no frontend-only fake completion |
| 2 — Separate entry/adapters | Keep shared domain modules; add explicit HTTP, SQS, provider callback and trusted Scheduler entry points, plus database/object/identity/provider boundaries | Tests reject HTTP bodies pretending to be scheduled events; production config refuses local credentials/providers |
| 3 — One IaC owner | OpenTofu resource definitions (PROPOSED at `bad9871`): parameterized environment, tags, outputs and least-privilege policies in `tofu/` (foundation) and `tofu/workloads/`; see OPENTOFU.md. SAM/CloudFormation not selected | All manifest resources/dependencies allocated; security/retention/cost selections resolved; no duplicate ownership |
| 4 — Package | Separate Lambda-compatible Linux image/handler from Uvicorn development Dockerfile; build architecture consistently; add unit/build CI | Invoke actual API Gateway/event envelopes locally, test malformed events and failure responses |
| 5 — First cloud slice | Cognito → Core → Data API client CRUD → independent audit; S3/CloudFront frontend | MFA/revocation/owner denial, transaction rollback/ambiguity, actual browser and audit receipt pass |
| 6 — Async slices | SQS publisher/consumer → import; exact-version S3 → document/audio start/result; Bedrock → human proposal; reminders/KYC/notifications | Duplicate/out-of-order/stale events, result pagination, timeouts, recovery and DLQ replay pass for each slice |
| 7 — Acceptance | Mixed load, rendered latency, Aurora failover/PITR, original recovery, audit outage, PII/log checks and live usage measurements | Requirement-specific receipts with configuration and limits; paid budget rechecked |
| 8 — End-of-project cleanup | Scoped stack/object-version/backup cleanup runbook, inventory and residual-charge verification | Explicit teardown authorization and no-retention decision; no account-wide wildcard deletion |

Do not remove `main.py`'s current AWS startup guard merely to make deployment start. Remove/replace it only after a genuine cloud runtime selects cloud adapters and fails closed if a local adapter or seeded credential is present. Do not copy local SQL session/password/TOTP/reset capability rows, private runtime objects or model caches into a release bundle.

## Keeping this plan synchronized with code

**This is the maintained migration document.** Whenever a change adds/removes an endpoint, SQL query/table, worker kind, upload type, provider, schedule, permission, environment variable or resource:

1. Update the actual-local map and migration worklist in this file in the same change.
2. Record the cloud handler/event/permission/data mapping and test affected contracts. If not decided, mark it open rather than inventing an AWS integration.
3. Update `TEST-EVIDENCE.md` with real receipts and limits; add a dated changelog entry below.
4. If AWS resource count or usage changes, update the architecture/manifest and cost assumptions before cloud approval. A documentation update does not reprice the budget automatically.

### Change log

- **4 November 2026, one environment named `prod`; existing Route 53 zone (PROPOSED, no AWS change):** The account holds one environment, so the `environment` label is `prod` (resource names `g4t1-crm-prod-*`; examples and docs renamed from `dev`). New required foundation variable `hosted_zone_name`: the stack looks up the account's existing public hosted zone (`itsag1t7.com`) and manages only its own records in it. No hosted zone or Route 53 Domains resource exists in the code, so a `destroy` cannot delete the zone or the domain; `scripts/deploy.sh check` and CI fail if such a resource is added, and `deploy.sh` refuses a plan that would change one. The deploy role denies zone creation/deletion and all `route53domains:*` actions. `domain_name` must be that zone or a subdomain of it. The allocation is unchanged (21 functions, 11 buckets, 29 queues, 2 APIs, 10 schedules). Both stacks' `local.tags` gain `g4t1 = <project>`, applied to every taggable resource as a provider default tag, matching the `g4t1` tag on the bootstrap role and policies. Offline tests only.

- **3 November 2026, OpenTofu modules and deploy automation (PROPOSED, no AWS change):** The allocation is unchanged (21 functions, 11 buckets, 29 queues, 2 APIs, 10 schedules). Buckets, work queues with their DLQs, and image Lambdas are now built from `tofu/modules/{s3-bucket,sqs-work-queue,lambda-function}`, with the project name standardised on `g4t1-crm` in both stacks. New configuration: `function_scaling`, `account_concurrency_limit` (reservations may total at most that minus 100) and a per-queue cap on parallel invocations. Added `scripts/deploy.sh` (check, plan, approval-gated apply, image reuse while `backend/` is unchanged) and `.github/workflows/deploy.yml` (plan on pull request; manual apply behind the `production` environment's reviewers). Not yet run against a real account: only the offline checks and the script's argument and account guards have run. Setup and CI checks still never run `apply`.
- **29 October 2026, OpenTofu proposal:** Added offline-tested OpenTofu definitions for the fixed allocation (21 functions, 11 buckets, 29 queues, 2 APIs, 10 schedules, Aurora/Data API, Cognito, CloudFront/OAC/WAF) on branch `infra/opentofu-aws-2026-10-29`, PROPOSED at `bad9871`, plus [OPENTOFU.md](OPENTOFU.md) listing what stays manual. No AWS resources were created, no plan or apply was run, and no live acceptance, IAM, cost or provider claim is made. No endpoint, table, worker kind, schedule or resource count changed; PROPOSED environment-variable names and a Lambda handler contract are recorded there for later code.

- **8 October 2026, demo expansion:** Added explicit PAYSLIP and SOURCE_OF_WEALTH_DECLARATION upload/channel metadata categories. Preserve these categories through S3 upload registrations, document jobs and provider-result mapping. They reuse the existing document-processing path, add no planned Lambda or bucket, and do not substitute for mandatory photo ID/address evidence or prove financial claims. Compose now explicitly uses the clean demo seed/source profile; exclude all published local credentials and runtime records from AWS releases.

- **8 October 2026:** Reconciled this plan against the eight-service Compose runtime, direct pooled SQL, actual Tesseract/Whisper/Ollama providers, channel/recovery/domain modules and scoped load/recovery receipts. Added file-level migration worklist, ordered gates and maintenance rule. No AWS resources or IaC deployment were created. Demo reset is local-only; its scoped script clears runtime records/uploads/Mailpit and preserves model volumes/source demo assets. Re-run evidence after any reset when a receipt depends on specific demo records.

- **8 October 2026 — demo evidence categories:** Upload/channel/MIME contracts now include thirteen typed document categories, including payslip, wealth declaration and six UHNW supporting categories. Carry the category enum through API DTOs/event metadata; reuse existing storage/OCR functions. No new Lambda/bucket/queue allocation is implied. Financial-field extraction and authenticity/bank policy remain separate gaps; build/runtime evidence must be recorded after validation.


## 8 October follow-up and integrated review corrections

Proposal PATCH now carries `dismissedUndatedTaskQuotes`: only distinct quotes from the current proposal are accepted under version/source/owner guards. Retain machine suggestions separately from human ignored-state; removal of selected dated tasks uses the existing task proposal list. Saved task PATCH handles edits/cancellation/restoration, preserving linked interaction/history. Start preserves reminder preference; restored tasks remain off until explicit Edit enables reminders. Reminder workers must fence stale task versions/status/owner so already queued work cannot send for cancelled/completed tasks. Due processing uses the Singapore calendar day, not the host UTC date.

F5 approval must enroll every accepted current-cycle original only after persisted completed extraction bound to exact hash/version. Lock the cycle consistently for byte acceptance, approval and result enrollment; late results cannot mutate closed reviews. Incoming formal channel attachments to a closed cycle currently receive a visible local refusal; the AWS channel adapter must persist and expose reject/quarantine outcomes, not lose an upstream accepted message. F5 evidence approval preserves F2 client verification/status. Explicit manual verification is a separate command and audit outcome.

KYC completion calculates its next date from the server completion day and current confirmed policy. Complete only the exact task linked to that review cycle; do not match by title. Scheduled expiry and KYC worker state changes need retained SERVICE revision context and independent capture after business commit, with repair tests for audit outages. Closed review UI actions must agree with server guards. No resource allocations or diagrams changed in this correction.

Cloud acceptance still needs actual Cognito/DataAPI/S3KMS/SQS/Bedrock/Textract/Transcribe/SES/event adapters, Lambda packaging/IaC, end-to-end permission/replay/payload/provider tests, representative load/recovery and paid cost/teardown verification. Local receipts do not replace those tests.

F6 persisted link fields are `activeReviewTaskId` and `activeReviewCycleVersion`; propagate them through trusted due/task/completion adapters and preserve exact-cycle guards. SERVICE revision context for expiry/KYC/contact work must survive capture outages without inventing rolled-back revisions.


## F4 date recommendation contract — 8 October 2026

Keep the optional action filter and explicit-date parser in the Python AI result assembly used by the future Bedrock worker. Persist `suggestedDueDate`, supporting source text and year provenance on candidate proposals; never trust a model-generated calendar value without source validation. Capture timestamp is not the meeting timestamp. Core owns human edits and the existing approval transaction; the browser cannot autonomously create approved tasks. Existing old proposals are historical outputs, not silently reparsed records.

Rerun explicit/yearless/relative/invalid/conflicting dates, negation/general remarks, edit/dismiss, zero-task approval, ownership/version and exact-quote tests against the cloud adapter. Whisper does not diarize speakers; likewise a plain cloud transcript cannot prove an Agent commitment. This change adds no AWS services, deployment functions, queues or schedules and does not establish cloud model quality or cost acceptance.


Dismissal UI clarity update (8 October 2026): numbered cards, exact-source accessible buttons, Undo and dismissed-history Restore reuse the existing version-guarded proposal PATCH. No API/event/table/provider/IAM/resource changes. Human approval and original source retention remain unchanged.


9 October 2026: frontend decision validation mirrors existing Core feedback requirements, presents errors beside decision controls and names the actual decision in its success notice. Backend source/client/version/ownership/approval guards remain authoritative. No API, table, event, AWS allocation or provider change.


## Responsive frontend — 9 October 2026

Task cards, compact navigation and grouped decision/capture controls use the same frontend build and API adapters. No new endpoints, database tables, workers, resources or permissions. Ship the built static assets through the existing frontend deployment path. Browser acceptance must include mobile viewports and real device keyboards; see local-acceptance/Responsive-UI-Receipt.json.
# Shared source control — 13 October 2026

Application source: https://github.com/cs301-itsa/project-2026-27T1-g4-t1, delivery branch `keane-and-srikar`. Read [TEAM-DEVELOPMENT.md](TEAM-DEVELOPMENT.md) for branch setup and reviewed integration. Keep requirements, decisions, migration notes and dated test evidence with affected code. Publishing this branch creates no AWS resources and does not complete runtime wiring or live acceptance.

## Scrooge frontend feedback - 15 October 2026

Reviewed runtime art is part of the normal SPA build under public/scrooge. Its manifest/notices and visible credits travel with S3/CloudFront publication; original packs and dev test fixtures are not deployed. No extra AWS resources are introduced. Browser transport keeps its 15-second timeout, distinguishes network/unreadable response from actual HTTP status, carries Retry-After, and treats lost/invalid/5xx mutation results as uncertain rather than auto-retrying. Session/ownership events and explicit human decisions remain intact. Proxy/CDN cache, asset path and real Cognito/provider behavior still need cloud acceptance. See [local scope](scrooge-theme/README.md).
# Agent workspace contract increment — 16 October 2026

The [UI/UX cleanup](uiux-cleanup/IMPLEMENTATION.md) changes public contracts and inference preparation while preserving the one Core deployment and existing workers/resource allocation:

- Authorize before projecting client/profile, transaction, interaction/source/proposal/job/timeline, OCR/onboarding and upload receipts. Carry public allowlists into the cloud HTTP adapter, including create/update/no-op/verify/idempotency replay paths. Ownership, audit actors, object keys and source hashes remain internal; retain route IDs and concurrency/source tokens actually required by commands. Staff target IDs remain necessary for staff operations.
- Session/login responses now include trusted `capabilities.demoTools` and `environment.syntheticDataOnly`. `CRM_DEMO_TOOLS_ENABLED=1` permits only Agent simulator access; absent/unknown values fail closed. Frontend `CRM_UI_BUILD_MODE=demo` is a build opt-in, not authorization. Normal builds exclude simulator modules. Preserve signed-channel verification and the current cloud startup guard. A real release must supply its own explicit environment/capability policy; deleting a banner cannot authorize real data.
- New optional proposal JSON fields: `summaryStatus`, `summaryNotice`, `summaryStatements` with source-fact citations, `reviewIssues` and `reviewIssueResolutions`. No SQL schema migration is needed for current JSON storage. Staff summary edits clear machine citations. Final approval rejects missing/blank summaries. Legacy ambiguity-string validation stays enforced when typed issues are absent; new blocking issues require saved unique known issue dispositions/notes. Task uncertainty is conditional on selecting that source-linked task. Decision lineage retains resolutions internally.
- Ollama extraction and synthesis are separate bounded stages. The prepared Bedrock adapter shares source indexing, synthesis schema and result validation: at most 2,400+900 output tokens, bounded SDK timeouts/no SDK retries, no more than two calls within the existing 180-second process/240-second claim envelope. Exact quotes remain evidence, never a transcript-prefix summary fallback. Incomplete/unsupported synthesis leaves an honest manual/retry path. Reprice and measure both calls, input schemas and failure rates before cloud selection; no live Bedrock quality/cost acceptance is implied by offline tests.
- Cloud acceptance must repeat response minimization, mutation/replay, role/owner/source/version denial, disabled demo routes, typed/legacy decision compatibility, missing summary, provider truncation and source-citation failure cases. Test real S3/version binding, Cognito, durable jobs and audit separately. No new function, bucket, queue, API or schedule is introduced by this increment.

## Staff identity and session contract - 17 October 2026

The [local authentication implementation](auth-2fa/IMPLEMENTATION.md) replaces the combined browser form with a password-first, server-bound three-minute challenge and separate accessible code screen. Existing combined login remains a controlled local compatibility endpoint. New Core routes cover challenge start/status/setup/verify/cancel, explicit foreground activity, recent verification, session inventory/revocation, password change, authenticator replacement, recovery codes and public password recovery. All remain ordinary methods in the one Core deployment.

Schema version2 adds credential security/enrollment fields, session timing/public handles and auth_state/auth_challenges/auth_mfa_setup/auth_recovery_codes. Atomic account state serializes distributed counters, replay, recovery, setup and staff deactivation. Preserve these invariants when replacing local auth with Cognito; current SQL state is not a cloud identity store. New staff cannot authorize CRM access before verified authenticator enrollment. Password/factor changes and deactivation revoke appropriate outstanding capabilities, including reset links. Staff security mutations require recent verification while current SQL role/ACTIVE/ownership checks remain authoritative.

Compose persists AUTH_KEY_FILE on the existing private local volume and configures STAFF_APP_ORIGIN for fixed recovery-link origins. AUTH_ALLOWED_ORIGINS remains an exact allowlist. Never migrate that local key, shared demo credentials/TOTP seeds, session/challenge/reset rows or recovery-code digests to AWS. Local file encryption and Secure cookies on HTTPS do not establish Cognito/KMS/HTTPS infrastructure acceptance. Uvicorn ignores forwarded headers; deployment must explicitly validate trusted proxies/client IP instead of accepting arbitrary forwarded input. Nginx CSP allows current same-origin assets and blob previews; adapt and verify exact cloud API/S3/Cognito origins before release.

STAFF_SECURITY_NOTICE is an additional local job kind on the existing general worker; it uses the existing notification/SES migration seam, not a new function/queue/bucket/API/schedule. Its minimized fixed-category payload contains no credentials or setup/recovery material. Cleanup uses existing lifecycle work; no resource allocation changes. Auth status/heartbeat polling does not create business-audit spam; meaningful auth outcomes have distinct action names and request correlation. Preserve independent post-outcome audit and ambiguous-delivery handling.

Production remains the separately authorized Cognito OAuth2/OIDC+PKCE migration: sign-in/setup/recovery, subject-to-current-staff resolution, callback/state protection, refresh/revocation and actual MFA/passkey acceptance still need runtime wiring and live synthetic tests. The existing token validator and local tests do not complete this stage. Keep AWS startup refusal. Passkeys/security keys, remembered devices, production compromised-password screening, distributed edge limits/alerts, key rotation, full load and governed all-factor/Root recovery remain explicit acceptance gates. [Original source-backed research](auth-2fa/PLAN.md).
# Cloud account Security page — 4 November 2026 (PROPOSED)

The signed-in Cognito Security page now has a proposed self-service implementation, separate from hosted-login branding. Read [the implementation and ordered release steps](cloud-security/README.md) and [actual verification](cloud-security/VERIFICATION.md). New cloud-only password/MFA routes, own-session APIs, the allowed/requested `aws.cognito.signin.user.admin` scope and additive migration `0003_cloud_security.sql` travel together. Apply the migration before the new Core image, publish the frontend after its backend/configuration, and obtain fresh sign-ins. Keep the local Docker/auth baseline. No cloud change or deployment was performed by this increment; dated sections below retain their original scope.
