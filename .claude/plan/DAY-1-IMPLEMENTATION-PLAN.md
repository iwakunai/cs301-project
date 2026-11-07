# Day 1 implementation plan: first cloud slice

Written 2026-11-03; revised the same day after review against the code (see the review notes in §§2–10). Status: **PLAN ONLY**. Nothing has been applied to AWS.
Parent plan: `.claude/plan/AWS-3-DAY-MIGRATION-PLAN.md` (§5 Day 1, Gate 1).

**Day 1 outcome:** a staff member opens the CloudFront URL, signs in through Cognito with TOTP, and does every *synchronous* CRM operation in the browser:
- Agent: clients, accounts, tasks, notes.
- Admin: staff management, audit view.
- Root: admin management.

All of it runs on one Core Lambda → Aurora via the Data API. Each outcome is captured independently and written to the protected audit bucket (B10). Asynchronous features (imports, OCR, audio, AI, email, reminders, KYC sweeps) are **Day 2**. On Day 1 their jobs are saved as PENDING outbox rows and nothing consumes them.

Code inspected: `main` @ `8955fad` (equal to `keane-and-srikar` content) and `origin/infra/opentofu-aws-2026-10-29` @ `096951e`.

---

## 0. Scope

### In scope (OpenTofu slice `core-audit`)

| Function | Day 1 responsibility |
|---|---|
| `core` | All existing FastAPI routes via Mangum; Cognito bearer auth; trusted Scheduler entry (`LIFECYCLE_REPAIR`) present but its schedule stays DISABLED |
| `capture` | Day 1: scheduled `REPAIR` → `audit.reconcile` only. Core keeps capturing in-process (§6.4); async `REVISION` invokes move to Day 2 |
| `publisher` | Scheduled `PUBLISH`: claim PENDING outbox rows for **AUDIT** jobs only → `SQSJobs.send` → mark PUBLISHED |
| `audit-writer` | `audit-q` consumer: load `audit_events` row → conditional PUT to B10 → record delivery |
| `auth-worker` | Minimal: Cognito sign-in events → checkpoint → capture. **Stretch goal.** If it isn't done, the handler acks and logs, and this is recorded as open. |

### Out of scope today

Everything in the `imports`, `channels`, `documents-audio`, `ai` and `reminders-kyc-notify` slices; S3 uploads (the upload UI will show a safe error on cloud); load testing.

### Gate 1 acceptance (must pass at about 21:00)

| # | Check |
|---|---|
| G1 | Cognito managed login + TOTP → dashboard for Agent A, Agent B, Admin, Root |
| G2 | Agent A creates, edits and manually verifies a client; creates an account. A stale edit returns **409**. |
| G3 | Agent B reading or editing Agent A's client is **denied** (403/404) |
| G4 | Admin's client view omits financial facts; Admin can't read balances/transactions |
| G5 | Root creates an Admin; Admin creates an Agent. The new user receives the Cognito temporary password, enrols TOTP and lands in the CRM. |
| G6 | Admin disables an Agent with reassignment → the Agent's **next API call fails** (403), and refresh is revoked |
| G7 | Each mutation produces an `audit_events` row **and** an object in B10 with a matching SHA-256 |
| G8 | With audit-writer denied `s3:PutObject` on B10 for 5 min, client edits still succeed; the backlog drains after restore |
| G9 | Idle 15 min → session expires; 1 h absolute → forced re-login |
| G10 | Cloud guard: Core refuses to start if any fixture credential, SQLite/`DATABASE_URL`, local storage or Ollama config is present (unit test + one deliberate bad deploy in a scratch alias, optional) |
| G11 | Backend `pytest` and frontend `lint`/`build` stay green; local Docker still works unchanged |

---

## 1. Team assignment and timeline

| Time | A: Infra/Release | B: Data | C: Identity/Frontend | D: Handlers |
|---|---|---|---|---|
| Day before | **Domain decision (M4/D7).** If D7, write the D7 tofu patch (§3.1) before Day 1 | | | |
| 08:30–09:00 | Kick-off. Branch + baseline (§2) | | | |
| 09:00–11:00 | §3.1 long-lead requests; `tofu plan` foundation; **plan review → explicit go** | §4.1 Data API connection shim | §5.1 backend Cognito context | §6.1 handler package + Dockerfile |
| 11:00–13:00 | §3.2 apply foundation | §4.2 error mapping; §4.3 migrations runner | §5.2 auth routes on cloud; §5.3 staff provisioning | §6.2 Core handler + scheduler entry; §6.3 cloud guard |
| 13:00–13:30 | Stand-up: interface check (env var names, table names) | | | |
| 13:30–14:30 | §3.3 image build/push script; **§3.5 early smoke deploy** (with D) | §4.4 contract tests **against real Aurora** | §5.4 frontend PKCE + transport | Support the §3.5 smoke deploy |
| 14:30–16:30 | Fix whatever §3.5 found; full image | §4.4 continues; §4.5 cloud seed | §5.4 continues | §6.5 publisher, §6.6 audit-writer, §6.4 repair entry |
| 16:30–18:00 | §3.4 workloads apply (`core-audit`, full image) | §7 bootstrap Root user (with C) | §5.5 SPA release | §6.4 repair entry if not done; §6.7 auth-worker (stretch) |
| 18:00–19:00 | Enable `audit-q` trigger + `outbox-publish` and `audit-repair` schedules | Instrument Data API calls per request | Fix browser issues | Fix handler issues |
| 19:00–21:00 | **Gate 1 run (§8)** together. Fix, redeploy, rerun failed checks. | | | |
| 21:00–21:30 | Update docs (§9), commit, push task branch. Go/no-go for Day 2, including the D5 fallback decision. | | | |

**Interfaces fixed at 09:00** so streams don't block each other:
- `APP_ENV=aws` selects the cloud adapters. The OpenTofu `backend_env` already sets `APP_ENV=aws` and `AWS_ADAPTERS_ENABLED=1`.
- Env vars: `AURORA_CLUSTER_ARN`, `AURORA_SECRET_ARN`, `AURORA_DATABASE`, `COGNITO_USER_POOL_ID`, `COGNITO_CLIENT_ID`, `AUTH_ALLOWED_ORIGINS`, `STAFF_APP_ORIGIN`, `AWS_BUCKET_AUDIT_S3`, `AWS_QUEUE_URL_AUDIT_Q`, `ENABLED_JOB_KINDS`. `AUDIT_CAPTURE_FUNCTION_ARN` is **not needed on Day 1**, because capture stays in-process (§6.4). It's added on Day 2 with the async capture path.
- New tables: `staff_identities`, `cloud_sessions`, `audit_deliveries`, `schema_migrations` (§4.3). All identifier columns are `TEXT` (no `UUID` columns; see §4.3).
- The browser calls the API through CloudFront on the **same origin** (`/api/*`, see `tofu/workloads/edge.tofu`). The SPA uses relative `/api` URLs; there is no `VITE_API_BASE_URL` and no CORS.
- Handler contract: `app.lambda_handlers.<fn>.handler(event, context)`.

---

## 2. Branch and baseline (A, 30 min)

```sh
git fetch origin
git switch -c aws/day1-core-audit main
git merge --no-ff origin/infra/opentofu-aws-2026-10-29   # keep ancestry; no squash/rebase
cd tofu && tofu fmt -check -recursive && tofu init -backend=false && tofu validate && tofu test
cd workloads && tofu init -backend=false && tofu validate && tofu test
cd ../../backend && python -m pytest tests -q
cd ../frontend && npm ci && npm run lint && npm run build
```

Record the pass/fail counts as the Day 1 baseline in the commit message.

Notes:
- `docs/project/TEAM-DEVELOPMENT.md` names `keane-and-srikar` as the delivery baseline. Branching from `main` is equivalent: `main` @ `8955fad` is the merge of `keane-and-srikar` @ `724f4b2`, and the two trees are identical (empty `git diff`). State this in the commit message.
- The infra branch descends from `8955fad`, so the merge should have **no conflicts**. If any appear, someone has pushed to one of the branches since this plan was written: stop and re-inspect before resolving.

---

## 3. Infrastructure (Stream A)

### 3.1 Long-lead requests (first hour, in parallel)
- Raise Lambda concurrent executions to 1,000 (ap-southeast-1).
- Request SES production access (needed Day 2; DKIM records come from the foundation).
- Enable access to the chosen Bedrock model (needed Day 2).
- Set Budget alarms (USD 50/100/200) and turn on Cost Anomaly Detection.
- Create the remote state bucket (M3): versioned, SSE, public access blocked. Then `cp tofu/backend.hcl.example tofu/backend.hcl`.
- Domain: confirm one is available (M4). **Decide the day before, or at the latest before the 09:00 foundation plan**, not mid-morning. If no domain is ready, use fallback D7 (default CloudFront/API GW hostnames). D7 is a real tofu change, not just a callback edit, because these all use `var.domain_name` directly:
  - CloudFront `aliases` and `viewer_certificate` (`edge.tofu`) → no aliases, default certificate.
  - The CloudFront `api` origin (`api.<domain>`) → the `execute-api` regional hostname with `origin_path = "/live"`.
  - The API Gateway custom domain and base-path mapping (`apis.tofu`), the ACM certificates and the Route 53 records → behind a `count` conditional.
  - The Cognito callback/logout URLs (`identity.tofu`) → the CloudFront default domain, which only exists after the first workloads apply, so it needs a second foundation apply.

  If D7 is likely, write and `tofu test` this patch before Day 1.

### 3.2 Foundation apply
Create a git-ignored `tofu/day1.tfvars` with `environment`, `owner`, `allowed_account_id`, `domain_name` and `alert_email`. Add `local_dev_callback_urls = ["http://localhost:3000/auth/callback"]` so Stream C can test PKCE locally against the real pool.

```sh
cd tofu
tofu init -backend-config=backend.hcl
tofu plan -var-file=day1.tfvars -out=foundation.tfplan   # review in the team: counts, IAM, Aurora min/max ACU, deletion protection
tofu apply foundation.tfplan                              # only after explicit "go"
tofu output -json > ../.local/foundation-outputs.json     # git-ignored; contains ARNs, no secrets
```

Before applying, confirm:
- Aurora Serverless v2 is set to min 0.5 / max 4 ACU for Day 1 (raise to 8 on Day 3).
- Data API (`enable_http_endpoint`) is on.
- `db_engine_version` is **pinned** in `day1.tfvars`, to an Aurora PostgreSQL version that supports the Data API on Serverless v2. The default is `null` ("AWS picks"), and `tofu/variables.tofu` itself says to pin it and confirm Data API support before any apply.
- `db_deletion_protection = true`.
- The B10 Object Lock has **no** default retention.
- Then confirm the SNS alert subscription (M13).

### 3.3 Image build and push: `scripts/release-images.sh` (new)
- Build `backend/Dockerfile.lambda` (written by Stream D) for `linux/arm64` with `docker buildx`.
- Push to the foundation `ecr_repository_url` with tag = git SHA. Read the digest.
- Write a git-ignored `tofu/workloads/images.auto.tfvars` with `image_digests = { core = "sha256:…", publisher = "sha256:…", … }` (same digest for all five functions). Use one image, with a different command per function.
- The script refuses to run with a dirty tree, so every digest maps to a commit.

### 3.4 Workloads apply (`core-audit` only)
**During plan review, before the apply**, read the rendered IAM and env in `wl.tfplan`. Changing tofu after the apply means another plan, review and apply cycle. The manifest already gives `core` `provider = ["cognito_admin"]` and `invokes = ["capture"]`. Check that:
- `core` has `cognito-idp:AdminCreateUser`, `AdminDisableUser`, `AdminEnableUser`, `AdminUserGlobalSignOut` and `AdminGetUser` on the pool ARN only. Add whatever is missing **before** applying.
- `publisher` and `audit-writer` have Data API + secret access, and `audit-writer` has `s3:PutObject`/`GetObject` on B10 plus its KMS key.

```sh
cd tofu/workloads
tofu init -backend-config=../backend.hcl -backend-config="key=workloads.tfstate"
tofu plan -var-file=../day1.tfvars -var='enabled_slices=["core-audit"]' \
          -var=event_sources_enabled=false -var=schedules_enabled=false -out=wl.tfplan
tofu apply wl.tfplan
```
Then:
1. Smoke-test `GET /health` via the API URL.
2. Set `event_sources_enabled=true` for **audit-q only**. If the variable is global, accept that, because only `core-audit` functions exist.
3. Enable the `outbox-publish` and `audit-repair` schedules. Keep `lifecycle-repair` disabled until G6 passes. `schedules_enabled` is global, so on Day 1 that means the remaining schedule needs an override (e.g. a per-schedule `state` map), or `lifecycle-repair` stays enabled with its handler returning a no-op until G6 passes. Decide which during plan review.

### 3.5 Early smoke deploy, 13:30–14:30
Don't wait until 16:30 to try the full path. Once §6.1–6.3 can build an image, deploy a `core` image (plus stub images for the other `core-audit` functions) that serves `/health` and one authenticated route (`GET /api/v1/auth/session` is enough). This **is** the first §3.4 apply, using the smoke image digests and with event sources and schedules off. The 16:30 slot re-applies the same plan with the full image digests. Then check:
1. `curl https://api.<domain>/health` (direct to API Gateway) returns 200.
2. Sign in with a test Cognito user (CLI or hosted UI), then `curl -H "Authorization: Bearer <access>" https://<domain>/api/v1/auth/session` **through CloudFront**. This proves two things that have not been verified:
   - CloudFront forwards `Authorization` with the `AllViewerExceptHostHeader` origin request policy + `CachingDisabled` cache policy (`edge.tofu`).
   - The REST API's Cognito authorizer accepts **access** tokens with `authorization_scopes = ["openid"]` (`apis.tofu:6` marks this "needs live acceptance").
3. Both failing modes return 401 from API Gateway before Core runs: check `x-amzn-ErrorType` and Core's logs to tell them apart.

If either check fails, fix it now, while there is still afternoon left.

---

## 4. Data layer (Stream B)

### Key facts from the code
- All SQL goes through `db.tx()`, which yields `Connection.execute(sql, params)` with **`?` placeholders**. Callers use `.fetchone()`, `.fetchall()`, `.rowcount`, dict-style rows (`row["data"]`), `dict(row)` and `conn.postgres`.
- `aws/data_api.py` already provides `DataAPI.transaction()` → `Transaction.execute(sql, dict)`. `Result` has `fetchone`/`fetchall`/`rowcount`; rows are dicts; `Transaction.postgres = True`. **But** it rejects `?`/`%s`, rejects DDL, and caps responses at 1,000 rows / 512 KiB.
- There are about 140 `execute(` call sites across 14 modules. There is Postgres-specific SQL behind `c.postgres` (`FOR UPDATE`, `data::jsonb->>`, `pg_advisory_xact_lock`). JSON payloads are stored as `TEXT`.

### 4.1 `backend/app/db_dataapi.py` (new), 09:00–11:00
```python
class DataApiConnection:
    postgres = True
    def __init__(self, tx): self.tx = tx; self.calls = 0
    def execute(self, sql, parameters=()):
        named_sql, params = to_named(sql, parameters)   # '?' -> :p0..:pN, outside quoted literals
        self.calls += 1
        return self.tx.execute(named_sql, params)
```
- `to_named`: a small tokenizer that skips `'…'` literals, `"…"` identifiers and `--` comments, and replaces each bare `?` with `:pN`. Raise if the placeholder count ≠ `len(parameters)`. Unit-test it with every SQL string in the repo by collecting all `execute(` string literals with a quick AST scan (`tests/test_dataapi_sql_inventory.py`), so a new query can't silently break. The AST scan only sees literals and misses SQL built with f-strings or concatenation, so the **runtime count check is the real safety net**; keep it strict. The existing Postgres path already does a naive `replace("?", "%s")` (`db.py:47`), which suggests there are no literal `?` characters in the SQL today.
- Strings are sent as `stringValue` with no type hint (`data_api.py:_parameter`). Any `?` compared against a non-text column (`UUID`, `TIMESTAMPTZ`, `JSONB`) will fail with `operator does not exist`. Keep new columns `TEXT`/`BIGINT` like the existing schema, or cast explicitly in SQL (`CAST(? AS uuid)`).
- `db.tx()`: if `APP_ENV == "aws"`, use `with DATA_API.transaction() as t: yield DataApiConnection(t)`. The module-level `DATA_API = DataAPI.from_env()` is created lazily and reused across warm invocations. The local branches stay unchanged.
- Per-request metric: put the `calls` count in the request context and log `{"dataApiCalls": n, "path": template}` in JSON at request end. This is needed on Day 3.
- Response limits: raise `max_response_bytes` to 1 MiB (the Data API hard cap) via env. Write down the **unbounded queries**. Inspection already shows `records.list_records(c,"client")` inside `core.departure`; also check `GET /clients` and `GET /users` counts. With the demo seed (4 clients) they pass today. Log them as Day 3 load risks to fix with keyset pagination. **Do not** fix them today unless G-checks fail.

### 4.2 Error mapping, 11:00–12:00
- `main.py` maps `psycopg.errors.UniqueViolation` / `sqlite3.IntegrityError` → 409 `DUPLICATE_IDENTITY`. The Data API returns `BadRequestException` whose message contains `duplicate key value violates unique constraint`, but `_safe_sdk_error` drops the message.
- Change `_safe_sdk_error` to set `error.sqlstate_class = "UNIQUE_VIOLATION"` when the original message matches that phrase, **without** keeping the message text. Then raise `DuplicateKey(DataAPIError)` from `Transaction.execute`. Register a `DuplicateKey` handler in `main.py` → the same 409 body. Add a Stubber test.
- `CommitOutcomeUnknown` → HTTP 503 `{"code":"OUTCOME_UNKNOWN"}` with `Retry-After`. The frontend already treats uncertain 5xx mutations as "check before retrying". **Do not retry the commit.**
- `DataAPIError` with code `DatabaseResumingException` → 503 + `Retry-After: 5`. This only happens when Aurora auto-pauses at **0** ACU. At min 0.5 ACU it shouldn't happen, so add the mapping (it's cheap) but don't spend Gate time testing for it.

### 4.3 Versioned migrations: `backend/migrations/` + `scripts/migrate.py` (new), 11:30–13:00
- `0001_baseline.sql`: Postgres DDL equal to `db.SCHEMA` + `migrate_auth` (schema v2), so existing code finds every table it reads. Local-auth tables (`credentials`, `sessions`, `auth_*`, `password_resets`) are created **empty** and never seeded on cloud.
- `0002_cloud_identity.sql`:
  ```sql
  -- sub is TEXT, not UUID: the Data API sends Python strings untyped, and `uuid = varchar` fails (§4.1).
  CREATE TABLE staff_identities (sub TEXT PRIMARY KEY, user_id TEXT NOT NULL UNIQUE, created_at BIGINT NOT NULL);
  CREATE TABLE cloud_sessions (id TEXT PRIMARY KEY,          -- Cognito origin_jti (one per sign-in / refresh family)
      user_id TEXT NOT NULL, sub TEXT NOT NULL, public_id TEXT NOT NULL UNIQUE,
      created_at BIGINT NOT NULL, last_activity BIGINT NOT NULL, auth_time BIGINT NOT NULL,
      revoked_at BIGINT);
  CREATE INDEX cloud_sessions_user ON cloud_sessions(user_id);
  CREATE TABLE audit_deliveries (event_id TEXT PRIMARY KEY, bucket TEXT NOT NULL, object_key TEXT NOT NULL,
      version_id TEXT NOT NULL, sha256 TEXT NOT NULL, delivered_at BIGINT NOT NULL);
  ALTER TABLE outbox ADD COLUMN lease_until BIGINT;          -- publisher lease (§6.5)
  ALTER TABLE outbox ADD COLUMN attempts INT NOT NULL DEFAULT 0;
  ```
  Timestamps are BIGINT epoch seconds, like the existing auth tables, so no typed binding is needed.
- Runner: uses the boto3 `rds-data` client directly, because `Transaction` intentionally rejects DDL.
  1. `BeginTransaction`, then `SELECT pg_advisory_xact_lock(30120261017)`.
  2. Create `schema_migrations(version, sha256, applied_at)`.
  3. Apply each unapplied file statement by statement (split on a `-- statement` marker, never by regex on `;`), then record its sha256 and commit.
  4. Refuse a modified, already-applied file.
- Run it from a developer machine with the deploy role, or as a one-off `migrate` mode in the Core image invoked with `aws lambda invoke`. Prefer the **laptop** today: fewer IAM changes. Core has no DDL path.
- `main.py`'s `lifespan` calls `seed.initialize()` → `db.initialize()` (DDL + fixture credentials). On cloud this **must not run**. The `lifespan` becomes `if APP_ENV == "local": seed.initialize()`.

### 4.4 Contract tests against real Aurora, 13:30–15:30
`backend/tests/live/test_dataapi_live.py`. Skipped unless `LIVE_AURORA=1`; never in CI. Run against a throwaway schema such as `test_<sha>` that is dropped afterwards, or a separate database. It covers:
- `records.save`/`load` round trip.
- Optimistic version conflict → 409.
- `FOR UPDATE` inside a transaction.
- `ON CONFLICT DO NOTHING` with `rowcount` 0/1.
- Unique violation → `DuplicateKey`.
- An exception inside `tx()` → rollback leaves no row.
- BIGINT epoch, TEXT JSON with unicode, NULLs.
- The `data::jsonb->>'action'` filter used by `/api/v1/audit-events`.
- `LIMIT ? OFFSET ?`.
- A 200 KB JSON record.

**If more than about 2 of these fail by 15:30 without a clear fix, raise the D5 fallback** (psycopg + RDS Proxy in the VPC) at the 16:30 stand-up. Don't fight it past Day 1.

### 4.5 Cloud seed: `scripts/seed-cloud.py` (new), 15:30–16:30
- Reads `backend/fixtures/demo-seed.json` and calls `records.save()` through `DataApiConnection`, using the same KINDS mapping as `seed.initialize`.
- **Skips `INITIAL_USERS` credentials entirely**, so no `LOCAL_PASSWORD`/`LOCAL_TOTP` ever reaches the cloud.
- Staff records are created only for users that Stream C provisions in Cognito (§7), so each SQL `user` row has a `staff_identities` mapping. Use **new synthetic emails** on a domain you control (e.g. `agent.a@<domain>`), not the published `*.scroogebank.internal` fixtures, so Cognito can deliver temporary passwords.
- Idempotent: it skips records that already exist.

---

## 5. Identity and frontend (Stream C)

### Design (keeps the existing frontend session contract)
The frontend `AuthContext` expects `GET /api/v1/auth/session` → `AuthSession` with `idleExpiresAt`/`absoluteExpiresAt`, `POST /api/v1/auth/activity`, and logout. **Keep those endpoints on cloud**, backed by `cloud_sessions`. Then the idle and absolute timers, the expiry UX and the cross-tab broadcast keep working unchanged. Cognito handles the password and TOTP. The CRM SQL remains the authority for role, active status and ownership.

- Access token: 15 min. Refresh token: 1 h (already in `tofu/identity.tofu`). That gives a 1 h absolute limit.
- Idle 15 min is enforced server-side: `cloud_sessions.last_activity + 900 > now`, keyed by the token's `origin_jti`. Refreshed tokens keep the same `origin_jti`, so the session follows the sign-in rather than the token.
- No cookies → **no CSRF token** on cloud. `Authorization: Bearer` can't be sent cross-site by the browser. Keep the existing Origin allowlist check.

### 5.1 Backend Cognito context: `backend/app/auth_cloud.py` (new), 09:00–11:00
- Extend `aws/identity.py` `VerifiedIdentity` with `auth_time`, `origin_jti` and `jti`. Read them from claims (`require` adds `origin_jti` and `auth_time`). Update `test_aws_identity.py`.
- `current_user_cloud(request)`:
  1. Read the `Authorization: Bearer` header and run `VERIFIER.verify()`. On failure → 401 `SESSION_EXPIRED`.
  2. `SELECT user_id FROM staff_identities WHERE sub=?`. Missing → 403 `STAFF_NOT_PROVISIONED`.
  3. `records.load(c,"user",user_id)`. Status ≠ ACTIVE → 403 `STAFF_DISABLED`. This is what makes G6 immediate.
  4. Insert into `cloud_sessions` on first sight of an `origin_jti`, with `created_at = auth_time` (the sign-in time from the token, not the time of the first API call) and `last_activity = now`. If the row is revoked, or `last_activity + 900 <= now`, or `auth_time + 3600 <= now` → 401.
     - **Only `POST /auth/activity` updates `last_activity`**, the same as local mode (`auth.py:338-343`). Ordinary API calls, `GET /auth/session` and token refreshes don't. Otherwise the session poll every 60 s (`AuthContext.tsx:72`) and other background pollers (e.g. `ImportRunsView`, every 2 s) would keep the session alive forever and G9 would fail. This also avoids a Data API write on every request.
  5. `actor_context(request, actor)` exactly as today, so ownership checks and revision context stay unchanged.
- In `auth.py`, `current_user` dispatches: `if APP_ENV == "aws": return auth_cloud.current_user_cloud(request)`. Every `Depends(current_user)` in `core.py`/`features.py`/`main.py` keeps working.
- `recent_user` on cloud: allowed if `identity.auth_time + RECENT_SECONDS > now`; otherwise 403 `REAUTH_REQUIRED`. The frontend handles that code by redirecting to the managed login with `prompt=login`. **Verify `prompt=login` on Cognito managed login during 5.4.** If it isn't supported, fall back to `logout → login` and record it.
- Do not log tokens. The 401 body stays generic.

### 5.2 Auth routes on cloud, 11:00–12:00
| Route group | Cloud behaviour |
|---|---|
| `GET /auth/session`, `POST /auth/activity` | Served from `cloud_sessions` (same DTO shape: `user`, `expiresAt`, `idleExpiresAt`, `absoluteExpiresAt`, `serverTime`, `capabilities`, `environment`) |
| `POST /auth/logout` | Mark the `cloud_sessions` row revoked. The frontend also calls the Cognito `/oauth2/revoke` endpoint with the refresh token and then `/logout` |
| `GET /auth/sessions`, `DELETE /auth/sessions/{id}`, `POST /auth/sessions/revoke-others` | **Stretch** (not needed for any Gate 1 check). List and revoke `cloud_sessions` rows; revoking others also calls `AdminUserGlobalSignOut`. If not done, return 404 `MANAGED_BY_IDENTITY_PROVIDER` and record it as open |
| `login/*`, `reauthenticate`, `change-password`, `mfa/*`, `recovery-codes`, `forgot-password`, `reset-password`, `/users/{id}/password-recovery` | **404 `MANAGED_BY_IDENTITY_PROVIDER`** on cloud. Password, MFA and recovery belong to Cognito. Root/Admin recovery for staff uses `AdminResetUserPassword` (**stretch**; otherwise record as open) |

Implement this as a router guard in `auth.py`, not by deleting code. Local mode stays identical. In `main.py`'s middleware, skip `auth_security.auth_ingress` on cloud, and keep the 4 KB auth body limit.

### 5.3 Staff provisioning and disable through Cognito, 12:00–13:00
`backend/app/aws/cognito_admin.py` (new), `CognitoStaffAdmin`, with these methods:
- `create(email, name)` → `AdminCreateUser` (email attribute, `email_verified=true`, `DesiredDeliveryMediums=["EMAIL"]`) → returns `sub`.
- `disable(sub)` → `AdminDisableUser` + `AdminUserGlobalSignOut`.
- `enable(sub)`.

In `core.py`, on cloud:
- `provision`: create the SQL user + `staff_identities` row inside the transaction, **after** the Cognito call succeeds. If the SQL commit fails after Cognito succeeded, the next attempt finds the existing Cognito user (`UsernameExistsException`). Handle that by `AdminGetUser` → reuse the `sub` only if the email matches and there is no mapping row. This keeps retries idempotent.
- Duplicate email: check `records` users by email instead of the `credentials` table.
- `departure`: keep the existing reassignment transaction. Replace the `credentials`/`auth_security.lock_state` lines with a cloud branch:
  - `UPDATE cloud_sessions SET revoked_at=? WHERE user_id=?` in the transaction.
  - After commit, `CognitoStaffAdmin.disable(sub)`.
  - If the Cognito call fails, the SQL status DISABLED already blocks every API call, because the check runs on each request. Log the failure, and make `LIFECYCLE_REPAIR` retry the Cognito disable for DISABLED users whose Cognito user is still enabled. That is the scheduled repair Core already owns.
- `auth.user_email()` reads `credentials`; on cloud, read the user record's email.
- Unit tests use a Stubber for create/disable/idempotent retry.

### 5.4 Frontend PKCE and transport, 13:30–16:30
Files: `frontend/src/auth/cognito.ts` (new), `AuthContext.tsx`, `LoginPage.tsx`, `SecurityPage.tsx`, `api/httpClient.ts`, and a new `src/auth/Callback.tsx` route at `/auth/callback`.
- Build-time config: `VITE_AUTH_MODE=cognito|local` (default `local`), `VITE_COGNITO_DOMAIN`, `VITE_COGNITO_CLIENT_ID`. These are public values only. There is **no `VITE_API_BASE_URL`**: the API is served from the same origin at `/api/*` through CloudFront (`edge.tofu`), so the SPA keeps relative `/api/v1/...` URLs.
- `cognito.ts`, with no new dependency (WebCrypto is enough):
  - `login()` generates `code_verifier`, the S256 challenge and `state`, keeps them in `sessionStorage`, and redirects to `/oauth2/authorize?response_type=code&client_id&redirect_uri&scope=openid+email+profile&code_challenge…`.
  - `Callback.tsx` checks `state`, POSTs `/oauth2/token` (`grant_type=authorization_code`, `code_verifier`) and keeps the access and refresh tokens **in memory**. Store the refresh token in `sessionStorage` only if tab reloads must survive, which is a deliberate trade-off. Then it calls `authApi.session()` → `acceptSession(value, true)`.
  - `refresh()` uses `grant_type=refresh_token` and runs from a timer about 60 s before access expiry, and on a 401 retry **once** for GET only. Mutations are never auto-retried; that matches the existing uncertain-mutation rule.
  - `logout()` calls `/oauth2/revoke`, then redirects to `/logout?client_id&logout_uri`.
- `httpClient.ts`: in Cognito mode, add the `Authorization: Bearer <access>` header, drop `credentials: 'include'` and drop the CSRF header. The upload XHR path also gets the bearer. Uploads will fail with a safe message on Day 1, which is expected.
- `LoginPage.tsx`: in Cognito mode, render a single "Sign in with Scrooge staff account" button → `login()`. The email/password/TOTP form and the fixture hint are **not rendered**, and are tree-shaken out. Add a bundle check, similar to `test:demo-bundle`, that greps `dist/` for `LocalOnly!301` and `JBSWY3DPEHPK3PXP` and fails if they're found.
- `SecurityPage.tsx`: in Cognito mode, show a "Change password / authenticator" link to managed login and hide the local MFA and recovery-code forms. The session list + revoke is **stretch** (§5.2); hide it if the routes aren't done.
- `REAUTH_REQUIRED` handler → `login({ prompt: 'login' })`, then return to the same hash route.
- CSP: `edge.tofu` already has a CloudFront response-headers policy that mirrors `nginx.conf`, with `connect-src 'self' <cognito-domain> <upload buckets>`. **No change needed**, since the API is `'self'`. Don't add `api.<domain>`. Check that the token POST to `<cognito-domain>/oauth2/token` and `/oauth2/revoke` are covered by that Cognito entry.
- Local test: `npm run dev` with `VITE_AUTH_MODE=cognito` against the real pool, using the `localhost:3000/auth/callback` URL from §3.2. **Don't call the deployed API cross-origin from the browser.** API Gateway has no CORS layer, and `ANY /api/v1/{proxy+}` is behind the Cognito authorizer, so the browser's `OPTIONS` preflight gets a 401 with no CORS headers. Instead, add a **Vite dev-server proxy** for `/api` → `https://<domain>` (server-side, so no CORS):
  - The proxy forwards the browser's `Origin: http://localhost:3000`, which Core's Origin check rejects on mutations, and §6.3 only allows `https://` origins. Have the proxy **rewrite `Origin` to `https://<domain>`** (a `configure`/`proxyReq` hook). Don't loosen the cloud allowlist.
  - This is dev-only config in `vite.config.ts`, only active when `VITE_AUTH_MODE=cognito` and in `serve` mode. It doesn't ship in the build.
  - Remove the `local_dev_callback_urls` entry at the end of the Gate (§9).

### 5.5 SPA release: `scripts/release-spa.sh` (new), 16:30–17:30
`npm ci && VITE_AUTH_MODE=cognito … npm run build` → bundle credential check → `aws s3 sync dist/ s3://<B01> --delete` (cache headers: `index.html` no-cache, hashed assets 1 year immutable) → `aws cloudfront create-invalidation --paths /index.html /`. **SPA fallback already exists**: the `spa_routing` CloudFront Function on the default behavior rewrites extensionless paths such as `/auth/callback` to `/index.html`. **Don't add a CloudFront custom error response (403/404 → `/index.html`).** It applies to the whole distribution, so it would also replace the API's own 403/404 JSON on `/api/*`, which would break G3 and G4 (`edge.tofu:5-6` explains this).

---

## 6. Lambda handlers (Stream D)

### 6.1 Package and image, 09:00–11:00
- `backend/app/lambda_handlers/__init__.py`, `core.py`, `publisher.py`, `capture.py`, `audit_writer.py`, `auth_worker.py`. Also add stub modules for the other 16 functions that raise `NotImplementedError("slice not enabled")`, so the image command contract holds.
- `backend/requirements-lambda.txt` = `requirements.txt` **minus** `faster-whisper`, `psycopg[binary,pool]` (optional; keep it if import-time references remain) and `uvicorn`, **plus** `requirements-aws.txt` + `mangum`. Check `features.py`/`media.py` for import-time heavy dependencies. If `import app.main` pulls in `faster_whisper` at module import, make that import lazy.
- `backend/Dockerfile.lambda`:
  ```dockerfile
  FROM public.ecr.aws/lambda/python:3.12-arm64
  COPY requirements-lambda.txt .
  RUN pip install --no-cache-dir -r requirements-lambda.txt
  COPY app ${LAMBDA_TASK_ROOT}/app
  ENV APP_ENV=aws PYTHONUNBUFFERED=1
  # CMD is set per function by OpenTofu image_config.command
  ```
  Don't copy `fixtures/` (no fixture credentials in the cloud image); `seed-cloud.py` reads them from the laptop. Don't copy `migrations/` either: migrations run from the laptop (§4.3), and Core has no DDL path. Add it back only if a `migrate` mode is chosen later. No Tesseract or ffmpeg is needed on Day 1.
- Local check: the AWS base image already includes the Runtime Interface Emulator, so run `docker run -p 9000:8080 img app.lambda_handlers.core.handler`. Then POST sample API Gateway REST events (`tests/events/apigw-*.json`) to `http://localhost:9000/2015-03-31/functions/function/invocations`. (The `aws-lambda-rie` + `awslambdaric` entrypoint is only for non-AWS base images.)

### 6.2 Core handler, 11:00–12:30
```python
# app/lambda_handlers/core.py
from mangum import Mangum
from app.main import app
_http = Mangum(app, lifespan="off")   # never run local seed lifespan on cloud

SCHEDULER_KEYS = {"mode"}
def handler(event, context):
    if _is_apigw(event):                      # has requestContext + httpMethod/routeKey; body is NOT inspected first
        return _http(event, context)
    if _is_trusted_schedule(event):           # exact {"mode":"LIFECYCLE_REPAIR"}, invoked by Scheduler role
        return lifecycle_repair()
    raise ValueError("Unrecognised event")    # no fallthrough
```
- The envelope is classified **before** any body is read. An API Gateway event whose JSON body contains `{"mode":"LIFECYCLE_REPAIR"}` still goes to FastAPI, where no route accepts it. Write that as a test: `tests/test_lambda_entry.py`.
- `lifecycle_repair()` is bounded. It does what the local worker's lifecycle sweep does, plus the Cognito disable retry from §5.3. Its schedule stays DISABLED until G6 passes.
- Client IP: `main.py` sets `ipAddress: "LOCAL"` in audit. On cloud, take `requestContext.identity.sourceIp` from the Mangum scope only, never `X-Forwarded-For`. If that isn't done today, record it as open.
- `/health` on cloud reports `"environment":"aws"`, `"database":"aurora-data-api"`, `"awsReady":true`, and does `SELECT 1` through the shim.

### 6.3 Cloud startup guard, 12:30–13:00
Replace the `main.py` lines 12–13 guard with `app/runtime.py: assert_runtime()`:
- `APP_ENV == "local"` and no `AWS_LAMBDA_FUNCTION_NAME` → local path as today.
- `APP_ENV == "aws"` → **require** `AWS_ADAPTERS_ENABLED=1`, `AURORA_*`, `COGNITO_*` and `AUTH_ALLOWED_ORIGINS` with only `https://` origins. **Refuse** if `DATABASE_URL`, `SQLITE_PATH`, `OBJECT_ROOT`, `OLLAMA_URL`/`AI_PROVIDER` local values, `AUTH_KEY_FILE`, `SMTP_*` or `CRM_DEMO_TOOLS_ENABLED=1` are set.
- Any other combination (e.g. a Lambda with `APP_ENV=local`) → refuse.

Tests cover each refusal. This is the AGENTS.md requirement: "fails closed if a local adapter or seeded credential is present".

### 6.4 Capture (Day 1: in-process + repair only), 16:00–16:30
- **Day 1 choice:** Core keeps the existing in-process capture for **all** outcomes. `main.py:92-98` already calls `audit.capture_revisions(...)` for successful mutations and `audit.capture(...)` for everything else, each in its own transaction after the business transaction. `audit.capture_revisions` writes `audit_events` and enqueues the `AUDIT` job + outbox row (`audit.py:59`). That is the whole input G7 and G8 need. No Core code change is needed here beyond the Data API shim.
- Why not async `Invoke(Event)` today: it would need an `action` field added to `AuditCaptureDispatch`, the `AUDIT_CAPTURE_FUNCTION_ARN` env var, the invoke IAM, and the async retry/OnFailure path. It would also add two more hops to G7's path without helping any Gate check. Moved to Day 2.
- Record this as a PROPOSED deviation from the manifest's "Capture Lambda for everything", to be revisited with the auth-worker design.
- `capture.handler` on Day 1: `{"mode":"REPAIR"}` from Scheduler → `audit.reconcile(limit=50)`, which covers revisions whose in-process capture failed. Any other event → `ValueError` (no fallthrough). On failure, raise.

### 6.5 Publisher, 14:30–15:30
- Today `jobs.enqueue` writes `jobs` + `outbox(PENDING)`, and the local worker polls `jobs`. On cloud, the publisher bridges outbox → SQS. It goes through the same `?` shim (`DataApiConnection`) as the rest of the code, so use **`?` placeholders only**.
- Row locks from `FOR UPDATE SKIP LOCKED` are released at commit, so they don't hold a claim across the SQS send. The **lease column** does that. The claim must both filter on the lease and set it, in one transaction:
  ```sql
  -- claim transaction (kinds come from the fixed ENABLED_JOB_KINDS allowlist; the adapter forbids array binds,
  -- so build "IN (?,?,…)" with one ? per allowlisted kind, never by interpolating values)
  SELECT o.id, o.job_id, j.kind FROM outbox o JOIN jobs j ON j.id = o.job_id
   WHERE o.status = 'PENDING' AND (o.lease_until IS NULL OR o.lease_until < ?)
     AND j.kind IN (?)
   ORDER BY o.created_at LIMIT 50
   FOR UPDATE OF o SKIP LOCKED;
  UPDATE outbox SET lease_until = ?, attempts = attempts + 1 WHERE id IN (?, ?, …);   -- now + 120 s
  -- commit
  ```
  Then `SQSJobs.send(purpose, job_id)` per row, then `UPDATE outbox SET status='PUBLISHED', published_at=? WHERE id=? AND status='PENDING'` per row. If a crash leaves a row leased but unsent, the next run after the lease expires sends it again. Consumers are idempotent, so that's safe.
  - `outbox` already has `created_at TEXT` and `published_at TEXT` (`db.py:158-160`). Write `published_at` in the same format `jobs.enqueue` uses for `created_at`.
- `ENABLED_JOB_KINDS=AUDIT` on Day 1, from env. Other kinds stay PENDING, which is correct: their consumers don't exist yet. Kind → queue map: `AUDIT → audit-q` (others are added Day 2). Narrowing the publisher IAM to `audit-q` today is optional; record it.
- Leasing columns `lease_until BIGINT` and `attempts INT` are added in `0002_cloud_identity.sql` (§4.3).
- Test: two concurrent `PUBLISH` invocations against a stubbed transaction never send the same row twice inside one lease window.

### 6.6 Audit writer, 15:30–16:30
- `audit-q` event → `process_sqs_batch(event, expected_queue_arn=…, allowed_kinds={"AUDIT"}, process=write_one)`. `write_one(job_id)` raises on any failure, so partial-batch failure reporting works. Don't reuse `worker.tick`.
- `write_one`:
  1. Load the `jobs` row → `eventId`.
  2. If `audit_deliveries` has the event → return (idempotent).
  3. Load `audit_events.data`.
  4. `S3PrivateObjects`/`write_once` to B10, key `audit/<yyyy>/<mm>/<eventId>.json`, `If-None-Match: *`, SSE-KMS, SHA-256 checksum.
  5. If S3 returns `PreconditionFailed`, HEAD and compare the digest. A mismatch → raise (`Audit sink digest conflict`, same as the local rule).
  6. Insert `audit_deliveries` with the version ID; mark the job COMPLETED.
- Configure `function_response_types = ["ReportBatchItemFailures"]` on the event source mapping (check `tofu/workloads/events.tofu`), batch size 10, and max receives → DLQ per the foundation's redrive policy.
- Admin's `/api/v1/audit-events` keeps reading SQL `audit_events`. B10 is the protected copy.

### 6.7 Auth worker (stretch), 16:30–18:00
Cognito sign-in success/failure events → a CloudTrail/EventBridge rule → `auth-q`. Check whether the foundation defines this rule. If it does, the handler dedupes by event ID into an `auth_checkpoints` row and calls `audit.capture` **in-process** (consistent with §6.4; the async `AUTH_CHECKPOINT` invoke of `capture` is Day 2) → `LOGIN_COMPLETE`/`LOGIN_FAILED` audit events. If the rule doesn't exist or time runs out, the handler acks and the gap is recorded: "login audit on cloud is not yet captured; session-start is captured by Core on the first `/auth/session` per `origin_jti`". Implement that Core fallback anyway (one `audit.capture(actor,"LOGIN_COMPLETE",…)` when a `cloud_sessions` row is created). It's 10 lines.

---

## 7. Bootstrap the first users (B + C, 16:30–17:30)

This is manual item M9, run by a human with the deploy role. Credentials must never be in Git or state.

1. `aws cognito-idp admin-create-user --user-pool-id … --username root@<domain> --user-attributes Name=email,Value=root@<domain> Name=email_verified,Value=true --desired-delivery-mediums EMAIL`.
2. Get the `sub` with `admin-get-user`, then run `scripts/seed-cloud.py --bootstrap-root --sub <sub> --email root@<domain> --name "…"`. That inserts the SQL `user` (role ROOT, ACTIVE) and the `staff_identities` row.
3. Root signs in via the CloudFront URL: temporary password → new password → TOTP enrolment (the managed login handles both) → CRM.
4. Root creates the Admin **through the CRM UI** (this tests G5 and §5.3). Admin creates Agent A and Agent B. Then run `seed-cloud.py --demo-data --owner-a <agentA-user-id>`, which loads the 4 demo clients + 2 accounts assigned to Agent A.
5. Synthetic email recipients: Cognito's default email sender works without SES production access (50 emails/day limit). Plenty for today.

---

## 8. Gate 1 test script (19:00–21:00, all)

Run in order. Record each result in `docs/aws-day1/Gate1-Receipt.json`: check ID, pass/fail, timestamp, request IDs, B10 object version IDs (not contents), image digest, commit SHA.

| Step | Who | Action | Expect |
|---|---|---|---|
| 1 | Any | `curl https://api…/health` | `environment: aws`, `database: aurora-data-api` |
| 2 | Agent A | Sign in (G1) | Dashboard; `cloud_sessions` row created; LOGIN_COMPLETE audit |
| 3 | Agent A | Create client → edit → verify; create account (G2) | 201/200; revisions; client ACTIVE after verify |
| 4 | Agent A | Two tabs: edit the same client in both, save tab 1 then tab 2 (G2) | Tab 2 gets the 409 VERSION_CONFLICT UI |
| 5 | Agent B | Open Agent A's client URL directly; try PATCH via devtools (G3) | Denied; audit outcome DENIED |
| 6 | Admin | Client list/detail; try the transactions endpoint (G4) | No financial facts; 403 on balances |
| 7 | Root → Admin → Agent | Provision new staff (G5) | Email with temporary password; new user enrols TOTP and signs in |
| 8 | Admin | Disable Agent C with reassignment to Agent A while Agent C has the app open (G6) | Agent C's next action → "account no longer active"; refresh fails; clients now Agent A's |
| 9 | Ops | Check B10 for steps 3–8 events (G7) | Each event has an object; SHA-256 equals `audit_deliveries.sha256` |
| 10 | Ops | Attach a deny `s3:PutObject` inline policy to the audit-writer role; Agent edits 3 clients; wait 5 min; remove the deny (G8) | Edits succeed; `audit-q` messages retry; all 3 objects appear **within about 7 min of removing the deny**; DLQ empty. Timing: `audit-q` visibility = 6 × 60 s = 360 s and `max_receive = 5`, so a 5-min deny uses only 1–2 receives (no DLQ), but each failed message only becomes visible again 6 min after its last attempt |
| 11 | Agent A | Idle 16 min with the tab open (G9) | Expiry screen; API returns 401. (Test the absolute 1 h in the background while doing other checks.) |
| 12 | Dev | `pytest`, frontend lint/build, bundle credential grep, guard tests (G10, G11) | Green |
| 13 | Dev | `docker compose up` locally, sign in with the local fixture | Unchanged local behaviour (G11) |

**Go/no-go for Day 2.** Go if G1–G8 and G10–G11 pass. G9 and the auth-worker may carry over with an owner. A Data API problem decides D5 tonight.

---

## 9. Documentation and commit (21:00–21:30)

- `docs/aws/AWS-MIGRATION.md`: dated entry "Day 1 core-audit slice — PROPOSED at <sha>". It records:
  - new tables and env vars (`ENABLED_JOB_KINDS`, `VITE_AUTH_MODE`, …);
  - cloud auth route behaviour, including which stretch routes (session list/revoke) are still 404;
  - the in-process capture deviation (all outcomes on Day 1; async capture deferred to Day 2);
  - the dev-only Vite proxy with `Origin` rewrite;
  - unbounded queries found;
  - what is and isn't proven.
- `docs/aws/OPENTOFU.md`: mark M1–M4, M9, M11–M13 done with owner and date. Record the actual applied resource counts (`tofu state list | wc -l` per type).
- `docs/aws/AWS-ADAPTERS.md`: `VerifiedIdentity` fields, the `DuplicateKey` mapping, and `CognitoStaffAdmin`. (The `AuditCaptureDispatch` action field is Day 2.)
- `docs/project/TEST-EVIDENCE.md`: the Gate 1 receipt with honest limits. **Not proven:** load, failover, cost, uploads/providers, SES, login audit via CloudTrail (if the stretch was missed).
- Stage only intended files. Check `git status` for `*.tfvars`, `backend.hcl`, `images.auto.tfvars` and `.local/` (all ignored). Run `python scripts/check-repository.py`. Commit, then `git push -u origin aws/day1-core-audit`. **No PR.**
- Scale down overnight: Aurora min ACU stays at 0.5 (keep it, since the Day 2 slices need it). Schedules stay enabled because they're cheap. Remove `http://localhost:3000/auth/callback` from `local_dev_callback_urls` and re-apply the foundation, unless Day 2 still needs local PKCE testing (record the decision).

---

## 10. Day 1 risks and pre-agreed responses

| Risk | Early signal | Response |
|---|---|---|
| `?` → `:pN` translation misses a dynamic SQL string | Inventory test or live test fails | Fix the call site to build SQL with `?` placeholders only; never interpolate values |
| Data API rejects JSON TEXT round-trips / big rows | 4.4 failures | Store as TEXT (not JSONB) as today; raise the byte cap to 1 MiB; paginate the specific query |
| Too many Data API calls per request (slow pages) | > 15 calls on common GETs in the 18:00 metrics | Note for Day 3. Acceptable on Day 1 if the page loads in under 5 s |
| Aurora cold resume → first request 503 | `DatabaseResumingException` | Only happens at 0 ACU (auto-pause). Keep min ACU 0.5 during the 3 days and it shouldn't appear; the 503 mapping stays as a safety net |
| Mangum + FastAPI middleware differences (Origin header, body size) | Smoke test 403 ORIGIN_DENIED | `AUTH_ALLOWED_ORIGINS` must contain the exact CloudFront origin `https://<domain>`. In local dev, the Vite proxy rewrites `Origin` (§5.4) |
| CloudFront doesn't forward `Authorization`, or the authorizer rejects access tokens | §3.5 step 2 returns 401 through CloudFront but works direct | Found at 13:30, not 18:00. Fix the origin request/cache policy or `authorization_scopes` in `edge.tofu`/`apis.tofu` and re-apply |
| Idle timer never fires | G9 fails; `last_activity` keeps moving with the tab idle | Only `POST /auth/activity` may update `last_activity` (§5.1 step 4) |
| UUID/typed column binding fails via Data API | `operator does not exist: uuid = character varying` | New columns are `TEXT`/`BIGINT` (§4.3); otherwise `CAST(? AS …)` |
| Publisher double-sends or stalls | Duplicate `audit-q` messages; rows stuck PENDING with a future lease | Lease filter + set in the claim transaction (§6.5); consumers are idempotent anyway |
| `lifecycle-repair` can't stay disabled separately | `schedules_enabled` is a single global switch | Per-schedule state override, or a no-op handler until G6 passes (§3.4 step 3) |
| Cognito managed login doesn't support `prompt=login` | 5.4 test | Recent-auth = sign out + sign in; record it |
| No domain / ACM pending | Foundation apply blocks on validation | Decide D7 before the 09:00 foundation plan, with the D7 tofu patch (§3.1) written in advance |
| Image too large / slow cold start | > 3 s InitDuration | Strip unused deps (Pillow and pdfium aren't needed until Day 2); 1024 MB memory for Core |
| Concurrency quota not raised | `reserved_concurrency` apply error | Leave reserved concurrency unset today (the default in the tofu vars) |
