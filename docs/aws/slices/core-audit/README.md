# core-audit cloud slice: code delivered (PROPOSED)

> **Status update, 6 November 2026 (checked at `main` `53750d6`):** merged through PR #3 at `ab50df0` and deployed. The text below keeps its original date and scope. Current deployment status: [AWS status](../../AWS-STATUS-AND-NEXT-STEPS.md).


Branch `aws/day1-core-audit`, based on `origin/infra/opentofu-aws-2026-10-29` @ `096951e` (which descends from `main` @ `8955fad`, tree-identical to `keane-and-srikar` @ `724f4b2`). Written 3 November 2026.

**Status (updated 4 November 2026): applied to AWS; acceptance checks not complete.** The foundation and workloads stacks are applied with `enabled_slices = ["core-audit"]` and triggers and schedules off, the Aurora migrations are applied, the SPA is released, and the Root administrator exists, has TOTP and signs in (all reported by the team; see [AWS-STATUS-AND-NEXT-STEPS.md](../../AWS-STATUS-AND-NEXT-STEPS.md)). Root's `LOGIN_COMPLETE` and `GET_USERS` events are in `audit_events`. The 12 in-account acceptance checks at the end have not been run and recorded. Everything in the evidence section below was checked offline on 3 November.

The slice puts the synchronous CRM in the cloud. Staff sign in through Cognito (password + TOTP) and use clients, accounts, tasks, notes, staff management and the audit view. All of this runs on one Core Lambda against Aurora through the Data API, and every outcome is copied to the protected audit bucket (B10). Imports, OCR, audio, AI, email, reminders and KYC sweeps still have no cloud handlers: their jobs are saved as PENDING outbox rows that nothing consumes yet.

## What the code now does

| Area | Change | Files |
|---|---|---|
| Runtime guard | `APP_ENV=local` outside Lambda keeps the local build unchanged. `APP_ENV=aws` requires `AWS_ADAPTERS_ENABLED=1`, `AURORA_*`, and for Core `COGNITO_*` + `https://` `AUTH_ALLOWED_ORIGINS`. It refuses `DATABASE_URL`, `SQLITE_PATH`, `OBJECT_ROOT`, Ollama/AI provider, `AUTH_KEY_FILE`, `SMTP_*`, demo tools, other local settings and fixture seed files in the image. Any other combination (e.g. a Lambda with `APP_ENV=local`) is refused. Error text names settings, never values. | `backend/app/runtime.py`, `main.py` |
| Data API | `db.tx()` on cloud yields `DataApiConnection` over the existing `aws.data_api` transaction. `?` becomes `:pN` outside literals/comments, `ident::type` becomes `CAST(ident AS type)`, and a placeholder-count mismatch fails before sending. Per-request JSON metric `{"dataApiCalls","path","status","requestId"}`. Response cap 1 MiB (`DATA_API_MAX_RESPONSE_BYTES`). | `backend/app/db_dataapi.py`, `db.py` |
| Errors | Unique violation → `DuplicateKey` → 409 `DUPLICATE_IDENTITY` (provider message dropped). `CommitOutcomeUnknown` → 503 `OUTCOME_UNKNOWN` + `Retry-After: 5`, never retried. `DatabaseResumingException` (Aurora resuming from 0 ACU) → 503 `DATABASE_RESUMING`. | `aws/data_api.py`, `main.py` |
| Schema | Versioned migrations: `0001_baseline.sql` (equal to `db.SCHEMA` + `migrate_auth`; local-auth tables exist but stay empty on cloud) and `0002_cloud_identity.sql` (`staff_identities`, `cloud_sessions`, `audit_deliveries`, outbox `lease_until`/`attempts`). TEXT/BIGINT columns only, because the Data API sends Python strings untyped. Runner: plan by default, `--apply` to change, one advisory-locked transaction per file, refuses a modified applied file. Core never runs DDL on cloud. | `backend/migrations/`, `scripts/migrate.py` |
| Identity | Bearer access token → `staff_identities` → SQL user (ACTIVE checked on every request, so disabling a user takes effect on their next call) → `cloud_sessions` keyed by the token's `origin_jti`, which survives refreshes. Idle 15 min, moved only by `POST /auth/activity` (background polling never extends a session). Absolute 1 h from the sign-in `auth_time`. `recent_user` requires a sign-in within 300 s, else 403 `REAUTH_REQUIRED`. The first request of each sign-in writes one `LOGIN_COMPLETE` audit event. | `backend/app/auth_cloud.py`, `auth.py`, `aws/identity.py` |
| Cloud auth routes | `GET /auth/session`, `POST /auth/activity`, `POST /auth/logout` are served from `cloud_sessions` with the same response shape as local. Login, reauthenticate, password, MFA, recovery codes, forgot/reset, `/users/{id}/password-recovery` **and the session list/revoke routes** return 404 `MANAGED_BY_IDENTITY_PROVIDER`. No cookies, so no CSRF token. `auth_ingress` is skipped on cloud; the 4 KB auth body limit and the Origin allowlist stay. | `auth_cloud.py`, `main.py` |
| Staff lifecycle | Provision: Cognito `AdminCreateUser` (Cognito emails the temporary password), then SQL user + mapping. A retry after a failed SQL commit reuses the existing Cognito user only if the email matches and it has no mapping. Departure: same reassignment transaction, revokes `cloud_sessions`, then `AdminDisableUser` + `AdminUserGlobalSignOut` after commit. If Cognito fails, SQL DISABLED already blocks every call and the scheduled `LIFECYCLE_REPAIR` retries the Cognito disable. | `backend/app/aws/cognito_admin.py`, `core.py` |
| Lambda entries | 21 modules `app.lambda_handlers.<fn>.handler`. **Core:** API Gateway event → Mangum (`lifespan="off"`). The event shape is classified before any body is read, so an HTTP body can never select a Scheduler mode. Exact `{"mode":"LIFECYCLE_REPAIR"}` → bounded repair (prune old sessions, retry Cognito disables). Anything else raises. **Publisher:** exact `PUBLISH`; claims PENDING outbox rows for `ENABLED_JOB_KINDS` with `FOR UPDATE OF o SKIP LOCKED` plus a 120 s `lease_until` in one transaction, sends to SQS, marks PUBLISHED. **Capture:** exact `REPAIR` → `audit.reconcile(50)`. **Audit writer:** `audit-q` batch → conditional create in B10 (`If-None-Match: *`, SSE-KMS, SHA-256) → `audit_deliveries` → job COMPLETED, with partial-batch failures. **Auth worker:** acknowledges and logs. The other 16 functions raise `slice not enabled`. | `backend/app/lambda_handlers/` |
| Image | `backend/Dockerfile.lambda` (AWS Python 3.12 arm64 base) + `requirements-lambda.txt` (no uvicorn, psycopg, faster-whisper, Pillow, pypdfium2). No `fixtures/` or `migrations/` in the image. | `backend/` |
| Frontend | A `VITE_AUTH_MODE=cognito` build uses managed login with code + PKCE (WebCrypto, no new dependency), a `/auth/callback` view, a bearer header, no cookies/CSRF, one refresh-and-retry for GET only (mutations are never retried), and `REAUTH_REQUIRED` → confirm → `prompt=login`. Access token in memory; refresh token in `sessionStorage` so a reload doesn't force a new sign-in (bounded by its 1 h lifetime and revoked on sign-out). The local sign-in UI is tree-shaken out. The default build is unchanged. | `frontend/src/auth/cognito.ts`, `CognitoPages.tsx`, `AuthContext.tsx`, `api/httpClient.ts`, `App.tsx` |
| Dev proxy | `npm run dev` with `VITE_AUTH_MODE=cognito` and `CLOUD_DEV_ORIGIN=https://<domain>` proxies `/api` server-side (so no CORS) and rewrites `Origin` to the deployed origin rather than loosening the cloud allowlist. Dev server only. | `frontend/vite.config.ts` |
| OpenTofu | `AWS_KMS_KEY_ARN` for functions with bucket access; `ENABLED_JOB_KINDS` (variable `enabled_job_kinds`, default `["AUDIT"]`) for the publisher; `schedule_state_overrides` so one schedule (e.g. `lifecycle-repair`) can stay DISABLED while the others run. | `tofu/workloads/` |
| Release scripts | `scripts/release-images.sh` (arm64 build, push, `images.auto.tfvars`), `scripts/release-spa.sh` (Cognito build, bundle check, S3 sync, invalidation), `scripts/seed-cloud.sh` (runs `seed-cloud.py`; `--bootstrap-root`, `--demo-data`; never fixture credentials), `scripts/migrate-aurora.sh` (runs `migrate.py`). All refuse a dirty tree or require an explicit action. **None was run.** | `scripts/` |

## Design choices to review

- **Audit capture runs in-process in Core** for every outcome on the deployed image (`main.py`, after the business transaction), and the Capture Lambda only does scheduled repair. The asynchronous `REVISION` path (Core sets `AUDIT_CAPTURE_FUNCTION_ARN`; `capture` writes the event from the retained revision) is PROPOSED on `feat/audit-async-capture-and-source-ip`, based on main `04d5350`, implementation commit `8c44266`; not deployed: see the 7 November entry in [AWS-MIGRATION.md](../../AWS-MIGRATION.md). `AUTH_CHECKPOINT` is not built.
- **B10 key is `audit/<yyyy>/<mm>/<eventId>`** without `.json`: `S3PrivateObjects` binds keys to canonical UUIDs. The content type is `application/json`.
- **Session list/revoke routes are 404 on cloud.** The Cognito-mode security page shows the sign-in time and a re-sign-in button only.
- **Cognito has no signed-in "change password" page.** The security page tells staff to use "Forgot your password?" on the managed login. `AdminResetUserPassword` for Root/Admin-initiated recovery is not implemented.
- **Audit `ipAddress` is `NOT_CAPTURED` on the deployed cloud image.** Through CloudFront the API Gateway source address is the edge. The fix (`CloudFront-Viewer-Address`, trusted only with the `X-CRM-Edge-Key` secret; `ipSource` `EDGE`/`API_GATEWAY`) is PROPOSED on `feat/audit-async-capture-and-source-ip`, based on main `04d5350`, implementation commit `8c44266`; not deployed.
- **Login audit comes from Core**, on the first request of each sign-in. No CloudTrail/EventBridge rule feeds `auth-q`, so failed sign-ins are not audited on cloud yet.

## Offline evidence (3 November 2026, this machine)

- Backend `pytest` (Python 3.12.14): **768 passed, 51 skipped**. The 6 new skips are the opt-in live Aurora tests; the baseline at `096951e` was 510 passed, 45 skipped.
- The new tests run the real `DataAPI`/`Transaction` adapter over a SQLite-backed fake `rds-data` client (`tests/cloud_harness.py`). They cover:
  - Agent ownership denial, Admin seeing no financial data, and the stale-version 409.
  - Provisioning order and duplicate emails.
  - Departure, including a Cognito failure and the scheduled repair.
  - B10 digest equality with the SQL event.
  - Idle and absolute session expiry.
  - Publisher lease and no double send.
  - Audit-writer idempotency.
  - Migration apply and refusal.
  - The runtime guard and Lambda envelope classification.

  **The fake is SQLite, not Aurora.** Types, locking, `SKIP LOCKED` and jsonb behaviour are only proven by `tests/live/test_dataapi_live.py` against Aurora, which has not been run.
- The Lambda image built for `linux/arm64` with Podman (621 MB). Under the Runtime Interface Emulator: an API Gateway event with `{"mode":"LIFECYCLE_REPAIR"}` in its body got HTTP 401 from FastAPI; an inexact Scheduler payload raised `Unrecognised event`; `DATABASE_URL` in the env failed init with `UnsafeRuntime`; an unimplemented function raised `slice not enabled`.
- Frontend: `lint`, default `build`, `test:uploads` (8), `test:demo-bundle` and `test:bundle-credentials` passed. A Cognito build passed `test:cognito-bundle` (no fixture values, no local sign-in UI); the same check fails on the local build, which shows it detects the UI. In Chromium, the Cognito sign-in page and the callback error page rendered. A forged `state` was rejected and the code was removed from the URL. The authorize request carried `S256` PKCE and `openid email profile`.
- OpenTofu 1.13.2: `fmt -check` passed; `validate` passed for both stacks. Workloads `tofu test`: **34 passed, 0 failed** (including the 4 new runs). Foundation `tofu test`: **34 passed, 2 failed**. The two failures (`queues.tftest.hcl` `every_work_queue_redrives_to_its_own_dlq`, `storage.tftest.hcl` `audio_processing_prefix_is_write_protected`) fail identically on the untouched base commit `096951e` and are not caused by this branch.

## Not proven: acceptance checks to run in the account

Run these in order after the operator steps below. Record each result with a timestamp, request IDs, B10 object version IDs (not contents), the image digest and the commit SHA.

1. `GET https://api.<domain>/health` reports `environment: aws`, `database: aurora-data-api`.
2. An Agent, an Admin and Root each sign in through the CloudFront URL with Cognito password + TOTP and reach their landing page. A `cloud_sessions` row and a `LOGIN_COMPLETE` event appear.
3. Agent A creates, edits and manually verifies a client and creates an account. Editing the same client from two tabs gives the second save a 409.
4. Agent B opening or editing Agent A's client is denied (403), and the audit outcome is DENIED.
5. The Admin's client view has no financial facts, and balances/transactions return 403.
6. Root creates an Admin; the Admin creates an Agent. The new user receives the Cognito temporary password, enrols TOTP and reaches the CRM. A request older than 5 minutes after sign-in gets `REAUTH_REQUIRED` and a fresh sign-in (check that Cognito accepts `prompt=login`; if not, use sign-out + sign-in).
7. The Admin disables an Agent who has the app open, reassigning their clients. The Agent's next call fails with 403, refresh fails, and their clients belong to the new owner.
8. Every mutation above has an `audit_events` row and a B10 object whose SHA-256 equals `audit_deliveries.sha256`.
9. With an inline deny on `s3:PutObject` for the audit-writer role for 5 minutes, client edits still succeed. After removing the deny, the backlog lands in B10 within about 7 minutes (queue visibility 360 s), and the DLQ stays empty.
10. A tab left idle for 16 minutes shows the expiry screen and the API returns 401. One hour after sign-in, re-login is forced.
11. A token sent through CloudFront (`/api/v1/auth/session`) is accepted. This proves that CloudFront forwards `Authorization` and that the API Gateway authorizer accepts access tokens with the `openid` scope.
12. `pytest`, the frontend lint/build/bundle checks and local `docker compose up` with the local fixtures still work unchanged.

Also unproven: IAM least privilege in practice, cold start, load, cost and failover.

## Recorded in-account results

Recorded from response headers the team pasted on 5 November 2026 (SGT). Times are the responses' `date` headers (UTC). Deployed build: image tag `backend-edd8efd8980d…`, which equals `main`'s `backend/` tree at `ab50df0` (the digest itself was not recorded). Queue triggers and the `outbox-publish`/`audit-repair` schedules were on; `lifecycle-repair` was off.

| Check | Result | Evidence |
|---|---|---|
| 1. `/health` | **Pass** | 2026-11-04 18:31:01 UTC, `GET https://api.itsag1t7.com/health` → 200, `{"status":"ok","environment":"aws","database":"aurora-data-api","awsReady":true,"enabledJobKinds":[]}`. CRM `x-request-id` `0383ff99-c41e-4646-95d3-7c5eaa5feffb`, API Gateway request ID `9ce5f42c-321c-42ac-b9b7-9a5a2ac5bf94`. `enabledJobKinds` is empty by design: it reports Core's own `ENABLED_JOB_KINDS`, which only the publisher function receives. |
| 11. Token through CloudFront | **Pass** | 2026-11-04 18:33:25 UTC, a signed-in app request to an `https://itsag1t7.com/api/v1/…` route (path not recorded) with `Authorization: Bearer …` → 200, `application/json`, via CloudFront (POP `SIN2-P11`, `x-cache: Miss from cloudfront`), no `x-amzn-errortype`. CRM `x-request-id` `e9e1e4d3-1152-4f15-bf38-916f345b3201`, API Gateway request ID `99e4d035-cb91-4a14-8d7f-97f2b70a83a2`. Negative case: 18:32:12 UTC, the same host opened as a browser page with no Authorization header → 401 `UnauthorizedException` from the authorizer (request ID `2045bcac-7764-4281-9b33-b664cfcf1bdd`), so the request never reached Core. |

Checks 2 to 10 and 12 are not yet recorded. For check 8, audit objects are reported to appear in B10 (`g4t1-crm-prod-audit-s3-426909276917`, `audit/2026/11/`), but no object's SHA-256 has yet been compared with its `audit_deliveries` row.

## Operator steps (nothing here was executed)

1. Foundation: `cp tofu/backend.hcl.example tofu/backend.hcl` (state bucket name) and `cp tofu/prod.tfvars.example tofu/prod.tfvars`, then fill in `environment`, `owner`, `allowed_account_id`, `domain_name`, `alert_email` and `project`. Set `project` to the same value in both stacks: the foundation and workloads defaults differ. Pin `db_engine_version` to an Aurora PostgreSQL version that supports the Data API on Serverless v2, and keep `db_deletion_protection = true`. Add `local_dev_callback_urls = ["http://localhost:3000/auth/callback"]` only if local PKCE testing is needed, and remove it afterwards. Review `tofu plan`, then apply.
2. `AWS_PROFILE=<profile> scripts/migrate-aurora.sh`, review the pending list, then rerun with `--apply`.
3. `scripts/release-images.sh <ecr_repository_url>` → `tofu/workloads/images.auto.tfvars`. It uses Docker if its daemon is reachable, otherwise Podman (`CONTAINER_TOOL=docker|podman` forces one). `scripts/release-images.sh --build-only` builds locally with no AWS calls.
4. Workloads: `cp tofu/workloads/backend.hcl.example tofu/workloads/backend.hcl` and `cp tofu/workloads/prod.tfvars.example tofu/workloads/prod.tfvars` (same bucket, different state key; same `project`/`environment`/account/domain as the foundation). The example already sets `enabled_slices=["core-audit"]`, `event_sources_enabled=false` and `schedules_enabled=false`. While reviewing, check that `core` has the five `cognito-idp:Admin*` actions on the pool only, and that `audit-writer` has `s3:PutObject` on B10 plus the KMS key. Apply, then run acceptance checks 1 and 11 before going further.
5. Root bootstrap: `aws cognito-idp admin-create-user --user-pool-id … --username root@<domain> --user-attributes Name=email,Value=root@<domain> Name=email_verified,Value=true --desired-delivery-mediums EMAIL`, then `AWS_PROFILE=<profile> scripts/seed-cloud.sh --bootstrap-root --email root@<domain> --name "…"` (it reads the `sub` from the user pool; `--sub` skips the lookup). Use deliverable synthetic addresses, never the published `*.scroogebank.internal` fixtures. Further staff are created in the CRM. After an Agent A exists, `scripts/seed-cloud.sh --demo-data --owner-a <agent user id>` loads the demo clients and accounts.
6. `VITE_COGNITO_DOMAIN=… VITE_COGNITO_CLIENT_ID=… scripts/release-spa.sh <spa bucket> <distribution id>`. Do not add CloudFront custom error responses: the `spa_routing` function already serves `/auth/callback`, and a distribution-wide 403/404 rewrite would replace the API's JSON errors.
7. In `tofu/workloads/prod.tfvars`, set `event_sources_enabled=true` and `schedules_enabled=true`, keeping `schedule_state_overrides = { "lifecycle-repair" = false }`, and re-apply. Remove that override once acceptance check 7 passes. Then run the acceptance checks.

## Load risks noted, not fixed

Unbounded reads remain: `records.list_records(c,"user")` (staff list, provisioning duplicate check), `records.list_records(c,"client")` in departure and the Admin staff counts, and `GET /clients?riskBand=`. They are fine at demo scale; use the `dataApiCalls` metric before deciding on keyset pagination.
