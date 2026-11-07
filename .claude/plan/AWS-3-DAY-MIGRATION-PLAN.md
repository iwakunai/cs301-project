# Scrooge Bank CRM — 3-day AWS migration, full feature wiring and load test plan

Written 2026-11-03. Status: **PLAN ONLY**. Nothing in this file has been run against AWS.

## 0. What this plan is based on

| Item | Value |
|---|---|
| Checkout | `~/Projects/cs301-project/project-2026-27T1-g4-t1` |
| Branch inspected | `main` at `8955fad` (merge of PR #2). `main` is 1 commit ahead / 0 behind `origin/keane-and-srikar`, so the application code is the `keane-and-srikar` delivery (`724f4b2`). |
| Unmerged infra | `origin/infra/opentofu-aws-2026-10-29` at `096951e` (15 commits, not in main). It adopts **OpenTofu** as the IaC owner and defines the full manifest: foundation stack (KMS, VPC, Aurora Serverless v2 + Data API, Cognito, 11 buckets, 29 queues, ECR, Route 53/ACM/SES, Textract SNS, EventBridge, CloudTrail, alarms, budget) and workloads stack (21 Lambdas + roles, SQS triggers, 10 schedules, 2 APIs, CloudFront/OAC/WAF). Offline tests only; never planned/applied. |
| Docs read | `AGENTS.md`, `README.md`, `docs/project/TEAM-DEVELOPMENT.md`, `docs/aws/AWS-MIGRATION.md`, `docs/aws/AWS-ADAPTERS.md`, `architecture/Fixed-Resource-Manifest.md`, `docs/aws/OPENTOFU.md` (infra branch). |
| Not read | Original course Word/Excel brief (not in repo); `docs/archive/plans/2026-10-29-opentofu-aws-integration.md` on the infra branch (skim it on Day 0). |

Assumption given by the user: the AWS account is fully working and ready. That still leaves account-level items that take **hours to days** (quotas, SES sandbox exit, Bedrock model access). Those are requested in the first hour.

### Governance reminders from AGENTS.md

- Deploying needs an explicit request plus a reviewable resource/permission/cost plan. This document is meant to be that plan. **Someone still has to say "go" before the first `tofu apply`.**
- Work happens on a task branch (e.g. `aws/3-day-migration`). Don't push to main, no PR until the user asks for one, and no force pushes.
- Remove the published local fixture credentials (`LocalOnly!301`, TOTP `JBSWY3DPEHPK3PXP`) from the cloud path. Don't copy local DB rows, sessions, TOTP seeds, `AUTH_KEY_FILE` or model caches to AWS.
- Keep the `main.py` startup guard until the cloud adapters really exist. Then replace it with a guard that refuses to start if any local adapter is selected.
- Update `docs/aws/AWS-MIGRATION.md` and `docs/project/TEST-EVIDENCE.md` in the same change as each slice, and keep them honest.

---

## 1. Honest scope check

Three days is very tight for the full design: 21 functions, 6 provider integrations, Cognito, and Data API conversion of about 140 direct SQL call sites. The plan only works if:

1. **4–5 people work in parallel streams** from hour 0 (see §3). One person cannot do this in 3 days.
2. Infra comes from the existing OpenTofu branch, not new IaC.
3. Code changes go through **shims, not rewrites**. That means a psycopg-compatible Data API connection, one Lambda image with 21 handler commands, and Mangum wrapping the existing FastAPI app for Core.
4. Cut lines are agreed in advance (§8). Features that are placeholders in the design (real WhatsApp transport C11, SES inbound receipt) get demo-grade wiring or are explicitly deferred.

"Done" means: every CRM feature in the README walkthrough works in the browser on AWS with real Cognito MFA, Aurora, S3, SQS, Textract, Transcribe, Bedrock and SES. In addition, the load, failover and restore receipts in §6 exist. It does **not** mean bank-grade or cost-proven for Weeks 5–12.

---

## 2. Key decisions (fix these in the Day 0 kickoff, ≤ 1 h)

| # | Decision | Recommendation | Why |
|---|---|---|---|
| D1 | IaC owner | **OpenTofu**, branch off `infra/opentofu-aws-2026-10-29` merged with main into `aws/3-day-migration` | Already allocates all manifest resources, with tests. Only one tool may own the resources. |
| D2 | Region | `ap-southeast-1` everywhere (plus the `us-east-1` ACM cert for CloudFront) | Matches adapters' region guard. |
| D3 | Lambda packaging | **One** Linux container image (`public.ecr.aws/lambda/python:3.12`, arm64), 21 functions differing only in `image_config.command` = `app.lambda_handlers.<fn>.handler` | One build, one push, digests reused. This is the contract proposed in `tofu/workloads/functions.tofu`. |
| D4 | Core HTTP adapter | `Mangum` wrapping the existing FastAPI `app` | No route rewrites. API Gateway REST → ASGI. |
| D5 | DB access | `DataApiConnection` shim implementing the subset of the psycopg API used by `db.py`/`records.py`/modules (`execute`, `fetchone/all`, `transaction()`), translating `%s`/`%(name)s` → `:pN` named params, built on `app/aws/data_api.py` | Converts about 140 call sites without touching domain logic. **Fallback at the end of Day 1 if the shim fails its contract tests:** move Core and workers into the VPC with psycopg + RDS Proxy. That deviates from the architecture and needs team sign-off, plus VPC endpoints for S3/SQS/etc. |
| D6 | Bedrock model | Choose on Day 0 from models invokable **in-region** in ap-southeast-1 (check console, request access immediately). Prefer a small, cheap Claude or Nova model with a JSON-schema-capable output. | `BedrockProposals` refuses cross-region profiles. |
| D7 | Domain | Use an existing Route 53 domain if the team has one. If not, register one in hour 0, because DNS/ACM validation can take hours. Fallback: CloudFront default domain + API Gateway default URL; skip custom DNS. | ACM/DNS delays can block everything. |
| D8 | Load tool | **k6** (HTTP scenarios) run from an EC2 `c7g.xlarge` in ap-southeast-1, plus **Playwright** for rendered-latency sampling | Generating load from a laptop over home internet measures the internet, not AWS. |
| D9 | Aurora capacity | Serverless v2, min 0.5 ACU / max 8 ACU during load tests, writer + reader | Cheap idle, enough headroom for 100 rps. Lower the max after testing. |
| D10 | WhatsApp transport | Keep the existing **signed mock webhook** on API Gateway (`/api/v1/channels/whatsapp`). No Meta Business integration. | C11 remains open per the design. |

---

## 3. Team streams

| Stream | Owner | Scope |
|---|---|---|
| **A — Infra/Release** | 1 person | Account prep, OpenTofu foundation + workloads apply, ECR, image build/push script, SPA release, alarms, budget, teardown |
| **B — Data** | 1 person | Data API shim, versioned schema migrations runner, Aurora seed (synthetic, 40k clients / 1k staff), repository contract tests against real Aurora |
| **C — Identity + Frontend** | 1 person | Cognito pool config (TOTP required), frontend PKCE (Hosted UI or `amazon-cognito-identity-js`/`oidc-client-ts`), backend token context → current SQL staff row, remove local login on cloud, CSP/CORS for exact origins |
| **D — Async/Workers** | 1–2 people | `app/lambda_handlers/*` for the 20 non-Core functions, SQS publisher/outbox, partial-batch failures, Scheduler entry (trusted envelope only), S3 upload registration with exact version, Textract/Transcribe/Bedrock/SES wiring |
| **E — Load/QA** | 1 person (can be shared with A from Day 2) | k6/Playwright scripts, test data, users/tokens, dashboards, receipts, failover/restore drills |

Daily stand-ups at 09:00, 14:00 and 20:00. Each slice has a go/no-go gate (§5). If a gate fails, apply the cut lines in §8 instead of letting the slip carry into the next day.

---

## 4. Day 0 — Hour 0 to 2 (start of Day 1 morning): long-lead items first

Do these **before any code**. Each one can block later work.

1. **Service quotas** (Service Quotas console, ap-southeast-1). Request:
   - Lambda concurrent executions → **1,000** (new accounts can be as low as 10; `reserved_concurrency` fails to apply below this).
   - Textract `StartDocumentAnalysis` TPS and concurrent jobs, Transcribe concurrent jobs. Check the defaults are enough for the §6 media load (~20 concurrent).
   - Bedrock on-demand tokens/min for the chosen model.
2. **SES**: verify the domain identity (OpenTofu creates DKIM records) and **file the production-access (sandbox exit) request now**. Until it's approved, verify every synthetic recipient address in the sandbox.
3. **Bedrock model access**: enable the D6 model in ap-southeast-1 and accept any Marketplace terms.
4. **Billing guardrails**: Budgets alarms at USD 50 / 100 / 200 for the 3-day window (separate from the USD 400 Weeks 5–12 budget). Cost Anomaly Detection on. Remember that an alarm is not a spending cap.
5. **Access**: IAM Identity Center users for each stream owner. The deploy role is used only by Stream A. Nobody uses the root account.
6. **Remote state** (manual item M3): versioned, encrypted S3 state bucket; copy `tofu/backend.hcl.example` → `backend.hcl` (git-ignored).
7. **Branch**: `git switch -c aws/3-day-migration main && git merge --no-ff origin/infra/opentofu-aws-2026-10-29`. Resolve conflicts in the docs, run the offline `tofu test` for both stacks, and run backend pytest + frontend build to confirm the baseline.

---

## 5. Day-by-day schedule

### Day 1 — Foundation live, first vertical slice (Cognito → Core → Data API → audit → browser)

| Time | A Infra | B Data | C Identity/FE | D Async |
|---|---|---|---|---|
| 09–11 | §4 items; `tofu plan` foundation; **review plan output with team**; get explicit "go" | Write `DataApiConnection` shim + unit tests (Stubber) | Cognito app client: auth-code + PKCE, callback/logout URLs, TOTP MFA required, no self sign-up | Create `app/lambda_handlers/` package skeleton: `core.py` (Mangum), 20 stub handlers that raise `NotImplementedError` |
| 11–13 | `tofu apply` foundation (Aurora takes ~15–20 min) | Schema migration runner (`backend/migrations/NNN_*.sql`, applied via Data API, tracked in `schema_migrations`). Port the current schema v2 DDL. | Frontend auth module: PKCE login, token storage in memory, refresh, attach `Authorization: Bearer` header. Keep local mode behind build flag; **cloud build must not contain the local login** | Lambda Dockerfile `backend/Dockerfile.lambda` (arm64, `requirements.txt` + `requirements-aws.txt` + `mangum`). Local test: `docker run` + Lambda RIE with sample API GW event |
| 13–14 | Lunch / stand-up |
| 14–17 | Build+push image script `scripts/release-images.sh` → records digests into git-ignored `images.auto.tfvars` | Run migrations on Aurora; contract tests for Decimal, JSONB, timestamptz, NULL, transactions, rollback, UNKNOWN commit | Backend `CognitoContext`: verify token (existing `CognitoAccessTokenValidator`), map `sub` → active SQL staff row, re-check role/owner as today | Cloud adapter selection: `APP_ENV=aws` selects Data API / Cognito / S3 / SQS adapters. **Replace the startup guard** with fail-closed checks: refuse to start if any local adapter, fixture password/TOTP or Ollama URL is configured |
| 17–20 | Workloads apply with `enabled_slices = ["core-audit"]`, triggers disabled, schedules DISABLED | Synthetic bootstrap: first Root in Cognito (`admin-create-user`, TOTP enrolled by human) + matching SQL staff row (M9) | SPA build → B01 sync → CloudFront invalidation (M12) | Audit Capture + Audit Writer handlers; publisher handler for `audit-q` |
| 20–22 | **Gate 1** (all) | | | |

**Gate 1 (end of Day 1), go/no-go:**
- Browser at the CloudFront URL → Cognito login with TOTP → Agent creates, edits and verifies a client. A stale edit returns 409. Agent B gets a cross-owner denial.
- Admin cannot read financial facts. Disabling an Agent revokes access on the next call.
- The audit event reaches B10 with a digest. Killing the audit writer does not roll back the client edit.
- If the Data API shim fails its contract tests, take the D5 fallback decision **now**.

### Day 2 — All asynchronous slices

Turn on one slice at a time: `enabled_slices += [...]`, then set `event_sources_enabled`/`schedules_enabled` true **after** the slice's smoke test passes.

| Time | Slice | Work | Smoke test |
|---|---|---|---|
| 09–11 | **imports** | Manifest Lambda on source HTTP API (AWS_IAM), Fetch (SigV4 client, exact version, hash), Processor (bounded batch, checkpoint); seed B02 fixtures | Admin starts an import run. Transactions and balances appear for the Agent. A corrupt fixture goes to B04 quarantine. |
| 09–12 (parallel) | **documents** (Stream D-1) | Upload registration → presigned PUT with required headers (frontend maps headers) → S3 event → finalize exact version → Doc Start (`StartDocumentAnalysis` with `S3Object.Version`) → SNS → doc-result-q → Doc Result (all pages) → existing F5 reconciliation | Upload PDF/PNG from the demo pack. Candidates appear with lineage. A duplicate upload is detected. |
| 11–14 | **audio** | Copy accepted original → immutable `processing/<sha256>` (bucket policy denies overwrite), Audio Start (stable job name, STARTING saved first), EventBridge completion → audio-result-q → Result (exact output version) | Upload the 4-min demo meeting; the transcript appears. Re-delivering the completion event produces no duplicate. |
| 14–16 | **ai** | AI Worker: load authorized source → `BedrockProposals.propose()` (2 calls max, token caps) → save proposal; human approval unchanged | Proposal appears, editable. Zero-task approval works. An injected prompt in the transcript is not acted on. |
| 14–17 (parallel) | **reminders-kyc-notify** | Reminder Due/Worker, KYC DueSweep/Worker, Notification Worker (SES; SEND_REQUESTED persisted before send; ACCEPTED/UNKNOWN), Feedback Worker (SES config set → EventBridge → feedback-q), STAFF_SECURITY_NOTICE via notify | A due task creates an in-app reminder. A KYC contact sends an email to a verified sandbox address. A bounce is correlated. UNKNOWN does not resend. |
| 16–18 | **channels** | Email Adapter (MIME from B05: **upload a test .eml to B05 directly** if SES receipt isn't defined), signed mock WhatsApp webhook | Signed message → interaction source. A replayed message is deduped. A bad signature returns 401. |
| 18–20 | **schedules** | Enable all 10 schedules with conservative rates (publisher 1 min, repairs 15 min, sweeps hourly). Test a schedule-only event; confirm an HTTP body containing `mode: REPAIR_*` is rejected. | Schedule-failure queue stays empty. |
| 20–22 | **Gate 2** | Full README walkthrough steps 1–6 on AWS with three roles; DLQ replay drill on one queue; CloudWatch dashboards (Lambda errors/throttles/duration, SQS age/depth, DLQ depth, Aurora ACU/CPU/connections, API GW 4xx/5xx/latency) | Every feature works end to end in the browser. |

Stream E runs during Day 2: write the k6 scripts against the Day 1 slice, build the load seed, create the load-test users (§6.2) and provision the EC2 load generator.

### Day 3 — Load, resilience, cost, docs, freeze

| Time | Activity |
|---|---|
| 08–09 | Seed load dataset (§6.2); warm-up run; confirm dashboards |
| 09–10 | L1 smoke + L2 baseline (§6.3) |
| 10–12 | L3 target-load (100 concurrent users, 30 min) + rendered latency sampling (L7) |
| 12–13 | Analyse results; tune memory/concurrency/Aurora max ACU; fix the top 1–2 hotspots (expected: Data API round-trips per request, `GET /clients` risk filter) |
| 13–14 | L4 stress (100 rps → find the knee) and L5 spike |
| 14–15 | L6 async pipeline load (bounded media volume) |
| 15–16 | Resilience: Aurora failover during L3-lite; worker crash/replay; audit-sink outage; provider failure; SES UNKNOWN |
| 16–17 | Recovery: Aurora PITR restore to a new cluster + object-version restore; record RPO/RTO measured |
| 17–18 | Short soak (60 min at 50% target) while docs are written |
| 18–20 | Write receipts into `docs/project/TEST-EVIDENCE.md`; update `docs/aws/AWS-MIGRATION.md` and `docs/aws/OPENTOFU.md` (mark deployed slices with commit); repricing input for AWS Calculator from measured usage |
| 20–21 | Scale down: Aurora max ACU back to 2, schedules to normal rates, stop the EC2 load generator. Decide whether to keep or tear down (§9). Commit, then push the task branch only. |

---

## 6. Full load-testing plan

### 6.1 Targets (from the project requirements in AWS-MIGRATION.md §6)

| Requirement | Pass criterion |
|---|---|
| 1,000 monthly Agents, 100 concurrent users | L3 sustains 100 VUs mixed workload for 30 min: **error rate < 1 %**, no DLQ growth, no Lambda throttles on Core |
| 30,000–40,000 clients | Dataset loaded before all runs; list/search/filter p95 measured on it |
| Browser response ≤ 5 s | L7 Playwright: p95 input → rendered result **< 5 s** for each listed journey; async jobs show a saved pending state < 5 s |
| ~100 rps bounded stress | L4 reaches 100 rps on the read-heavy mix with p95 API latency < 1.5 s and error rate < 1 %. Report where it breaks if above 100 |
| Async workloads | L6: backlog drains, `ApproximateAgeOfOldestMessage` returns to ~0 within 10 min after load stops, zero duplicates in results |

Record API latency targets as p50/p95/p99 per endpoint. Use **p95 < 800 ms reads / < 1.5 s writes** as working thresholds and adjust if the team's brief says otherwise.

### 6.2 Test data and identities

- **Dataset**: a migration-runner seed job (Data API `BatchExecuteStatement`, chunks ≤ 1,000 rows) creates 40,000 synthetic clients, 1,000 staff, ~80,000 accounts, ~400,000 transactions and a few thousand interactions/tasks/KYC reviews. Reuse the generator logic from `scripts/local/local-load-check.py`. All data is synthetic and tagged `seed=load-2026-11`.
- **Identities**: 120 Cognito load users (100 Agents, 15 Admins, 5 spare), each with a matching SQL staff row, owning ~400 clients each. Enrol TOTP via `AssociateSoftwareToken`/`VerifySoftwareToken` in a setup script that stores the TOTP secrets **only in a git-ignored local file / SSM SecureString**, never in Git.
- **Tokens**: a pre-run script logs in each user (SRP + TOTP) and writes access/refresh tokens for k6 to read. k6 refreshes on 401. This avoids measuring Cognito auth rate limits as CRM latency. Run a separate small L8 scenario for login itself.
- **Teardown of test data**: delete the load users and drop seeded rows by tag after the run (or delete the whole environment).

### 6.3 Scenarios

| ID | Name | Shape | Mix | Duration |
|---|---|---|---|---|
| L1 | Smoke | 5 VUs | All endpoints once per iteration | 5 min |
| L2 | Baseline | 25 VUs constant | Agent mix (below) | 10 min |
| L3 | **Target load** | ramp 0→100 VUs over 5 min, hold 100 | 85 Agents / 15 Admins; think time 3–8 s | 30 min hold |
| L4 | Stress | `constant-arrival-rate` steps 25→50→75→100→150 rps, 5 min each | Read-heavy (80 % read / 20 % write) | 25 min |
| L5 | Spike | 10 → 150 VUs in 30 s, hold 3 min, back to 10 | Agent mix | 6 min |
| L6 | Async pipeline | 20 doc uploads + 10 short audio uploads + 30 AI jobs over 10 min, plus 2 import runs, 200 reminders due, 50 KYC sweeps, 100 notifications to SES **mailbox simulator** (`success@simulator.amazonses.com`, `bounce@…`) | Bounded to control Textract/Transcribe/Bedrock cost | 10 min + drain |
| L7 | Rendered latency | Playwright, 3 parallel browsers during L3 | Journeys: login→dashboard, open Client 360, search clients, edit+save client, upload document → pending visible, approve proposal | 20 samples per journey |
| L8 | Auth | 2 logins/s SRP+TOTP for 5 min | Cognito login only | 5 min |
| L9 | Soak | 50 VUs | Agent mix | 60 min |

**Agent mix per iteration**: dashboard (GET tasks/commitments) 20 %, client list/search with filters 20 %, Client 360 detail 15 %, accounts/transactions 15 %, interactions list 10 %, client edit (with version) 7 %, task create/update 6 %, note interaction create 5 %, audit/import list (Admin) 2 %.
**Write collisions**: 2 % of edits deliberately reuse a stale version and **expect 409**. Those count as passes, not errors.
**Negative traffic**: 1 % cross-owner reads, which **must return 403/404**. Any 200 is a test failure, regardless of latency.

### 6.4 Measurement and evidence

- k6 → JSON summary + `--out cloud`/InfluxDB optional. Tag each request with `endpoint` and `scenario`.
- CloudWatch for each run: Lambda Duration p95, ConcurrentExecutions, Throttles, Errors, InitDuration (cold starts); API GW Latency/IntegrationLatency/5XX; Aurora ServerlessDatabaseCapacity, CPU, Data API call count/latency (CloudTrail data events off; use custom metric from shim); SQS depth/age; DLQ depth.
- Shim instrumentation: count Data API calls per HTTP request. If a common request makes > 15 calls, that is the first optimisation target, either batching or `executeStatement` with multiple results.
- Write one receipt per run to `docs/load-aws/<scenario>-receipt.json`: commit SHA, image digest, Lambda memory/concurrency, Aurora min/max ACU, dataset counts, VUs/rps, p50/p95/p99, error breakdown, cost of the run window from Cost Explorer (next day).
- Report what was not proven, e.g. Weeks 5–12 cost, multi-AZ disaster recovery beyond failover, or real WhatsApp.

### 6.5 Resilience drills (Day 3, 15:00–17:00)

| Drill | How | Pass |
|---|---|---|
| Aurora failover | `aws rds failover-db-cluster` during 30 VU load | Errors only during the failover window (< 60 s); no lost committed writes; UNKNOWN commits reconciled |
| Worker crash/replay | Force a handler exception on 10 % of AI jobs via env flag, then remove it and redrive the DLQ | No duplicate proposals; redriven jobs complete |
| Audit sink outage | Deny `s3:PutObject` on B10 for the audit writer for 5 min | Business ops succeed; audit backlog drains after restore; repair schedule fills gaps |
| Provider failure | Invalid Textract input / Bedrock throttling (low token quota) | Visible FAILED/retry state; manual path available |
| SES UNKNOWN | Short SDK timeout on one notify invocation | Attempt UNKNOWN, no resend |
| PITR restore | Restore cluster to T-10 min as new cluster, run row-count/digest checks | Measured RTO and RPO recorded |
| Object recovery | Delete the current version of an evidence object; restore the previous version | Original lineage digest matches |

---

## 7. Code change checklist (what actually gets written)

- `backend/app/lambda_handlers/` — `core.py` (Mangum + trusted Scheduler envelope for `LIFECYCLE_REPAIR`), plus one module per worker function. Each SQS handler goes through `process_sqs_batch()` with a callback that **raises** on failure. Do not reuse `worker.tick`.
- `backend/app/db_dataapi.py` — psycopg-compatible shim plus metrics.
- `backend/migrations/` + `scripts/migrate.py` — versioned DDL via Data API.
- `backend/app/runtime.py` — adapter selection by `APP_ENV`; new fail-closed guard in `main.py`.
- `backend/app/aws/storage.py` — per-purpose buckets (`AWS_BUCKET_EVIDENCE`, `AWS_BUCKET_AUDIO`, …) instead of the single `AWS_PRIVATE_BUCKET`.
- Outbox publisher → `SQSJobs.send()`. Narrow the publisher IAM to the destinations actually used (open question: 6 vs 8).
- Frontend `src/auth/` Cognito PKCE; API base URL from build env; S3 presigned upload with required headers; cloud build excludes the local login and demo tools.
- `backend/Dockerfile.lambda`, `scripts/release-images.sh`, `scripts/release-spa.sh`.
- `loadtest/` — k6 scripts, `seed_load.py`, `make_load_users.py` (outputs git-ignored), Playwright journeys.
- Docs: `AWS-MIGRATION.md`, `OPENTOFU.md`, `TEST-EVIDENCE.md`, `AWS-ADAPTERS.md` changelog entries with commit SHAs.
- Tests: Data API shim contract tests; handler envelope tests (an HTTP body cannot select the Scheduler mode); a cloud guard test that fails if a fixture credential or local adapter is present. Existing backend pytest and frontend lint/build must stay green.

---

## 8. Risks and cut lines

| Risk | Likelihood | Mitigation / cut line |
|---|---|---|
| Lambda concurrency quota not raised in time | Med | L3/L4 run at whatever quota allows; document the limit. Do not set reserved concurrency above quota. |
| SES sandbox not lifted | High | Verified recipients + SES mailbox simulator only. Feature still proven. |
| Data API latency × many queries per request → slow pages | **High** | Instrument on Day 1; batch hot paths on Day 3 midday; fallback D5 decided at Gate 1, not Day 3 |
| Bedrock model not available in-region / quality poor | Med | Keep manual proposal path. AI slice is cut first if late. |
| Cognito PKCE + MFA integration slips | Med | Use Cognito Hosted UI (managed login) instead of a custom screen. Losing the split-screen UX is acceptable for the migration. |
| ACM/DNS delay | Med | D7 fallback: default CloudFront/API GW domains |
| Textract/Transcribe async wiring slips | Med | Ship documents first; audio second. If audio misses Gate 2, mark it deferred. |
| Cost overrun during load | Low–Med | L6 bounded media counts; Aurora max ACU 8; budget alarms; scale down at 20:00 Day 3 |
| Email receipt (SES inbound) undefined | Certain | Cut: test MIME adapter by direct B05 upload; document C11/receipt as open |

**Priority if behind** (cut from the bottom): Core CRUD + Cognito + audit → imports → documents → notifications/KYC/reminders → AI → audio → channels → soak test.

---

## 9. Cost and teardown

- Expected 3-day spend: mostly Aurora Serverless v2 (2 instances × ACU-hours), CloudFront/WAF, NAT-free Lambda/SQS (cents), Textract/Transcribe/Bedrock for bounded L6 (single-digit to low tens of USD), and the EC2 load generator (a few USD). Plan for **≤ USD 100**. Verify in Cost Explorer on Day 4; don't assume it.
- After Day 3, either keep the environment at minimum (Aurora min ACU, schedules at low rates, load users deleted) for the demo, or run the `docs/aws/OPENTOFU.md` teardown runbook. Teardown order: disable schedules/triggers → drain queues → empty versioned buckets incl. delete markers (B10 Governance bypass) → `tofu destroy` workloads → foundation → residual inspection (ECR, log groups, snapshots, secrets, KMS, DNS, certs). **Teardown needs its own explicit approval.**
- Reprice in the AWS Calculator using the measured usage against the USD 400 Weeks 5–12 budget (no Free Tier/credits). The 3-day spend says nothing about whether that budget holds.

---

## 10. Definition of done (Day 3, 21:00)

- [ ] README walkthrough steps 1–6 pass in the browser on AWS for Agent, Admin and Root, with Cognito TOTP
- [ ] No fixture credentials, local login or local adapters reachable in the cloud build/runtime (guard test passes)
- [ ] 21 functions, 11 buckets, 29 queues, 2 APIs, 10 schedules deployed and tagged, per `tofu state list` vs manifest
- [ ] L1–L8 receipts recorded (L9 if time); pass/fail stated honestly against §6.1
- [ ] Failover, replay, audit outage, PITR and object restore drills recorded
- [ ] Docs updated with commit SHAs; task branch pushed; **no PR** unless requested
- [ ] Scale-down or teardown decision made and executed
