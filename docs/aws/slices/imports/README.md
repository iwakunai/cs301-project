# imports cloud slice (Flow C) — 5 November 2026

> **Status update, 6 November 2026 (checked at `main` `53750d6`):** merged through PR #5 at `b9988ac`. The text below keeps its original date and scope. Current deployment status: [AWS status](../../AWS-STATUS-AND-NEXT-STEPS.md).


## Per-day source exports - 6 November 2026 (PROPOSED)

On `test/extended-import-fixture-2026-11-06`, based on `8062f55`, uncommitted. **Not deployed:** until a deploy, the live Manifest still serves only the old single fixture, and day files uploaded early have no effect. The sections below describe the behaviour before this change.

- **Layout.** B02 holds one file per export day, `exports/<YYYY-MM-DD>`, in the fixture shape (`{transactions, balances}`). The Manifest reads the requested day's object at its exact version and digest and builds the export as before. The legacy `fixtures/<FIXTURE_ID>` object is no longer read.
- **No file for a day.** The Manifest serves an empty export, so the run goes fetch, B03 copy, processor and ends COMPLETED with 0 records. Consequence: on days without a file the daily pull imports nothing and no longer refreshes the demo balances.
- **Re-running a day.** `process` classifies each valid row as new (saved now) or unchanged (identical to a stored row); a repeat with changed content is rejected. Runs record `newCount`, `unchangedCount`, `newRecordRefs` (reference IDs only, no amounts or descriptions) and `sourceObject`/`sourceObjectVersionId` (`null` when no file existed). `acceptedCount` = new + unchanged. Agents get all of these blanked, like the existing counts. The run list and details show "N new, M unchanged, K rejected" and the new references; older runs keep the accepted/rejected text. The audit `processing` projection includes both counts.
- **Placing files.** `AWS_PROFILE=<profile> scripts/upload-source-fixture.sh --day 2026-11-01 --fixture backend/fixtures/exports/2026-11-01.json` writes the day once and refuses different bytes. `--replace` deliberately adds a new version (the previous one stays in the versioned bucket and is reported). B03 keeps a separate copy for every run.
- **Local Compose** still serves its single fixture (`app/source.py`); the new counts apply to local runs too because `process` is shared.
- **Sample files** in `backend/fixtures/exports/` use the real client and account IDs in the deployed database (read on 6 November: 4 ACTIVE and 2 INACTIVE accounts) and keep deliberately invalid rows, balances empty:

| File | Content | Expected run |
|---|---|---|
| `2026-11-01.json` | 12 new valid rows | 12 new, 0 unchanged, COMPLETED |
| `2026-11-02.json` | 6 new rows and 3 identical repeats of day-1 rows | 6 new, 3 unchanged, COMPLETED |
| `2026-11-03.json` | 3 changed repeats, 5 rows for non-existent clients/accounts | 8 rejected, PARTIAL |
| `2026-11-01.reexport.json` (upload with `--day 2026-11-01 --replace`) | the 12 originals and 4 new rows | 4 new, 12 unchanged, COMPLETED |
| a day with no file | none | 0 records, COMPLETED |

- **Date range 15 October to 15 November.** `backend/fixtures/exports/` also holds one file per remaining day (29 files; 1 to 3 November are the sample files above). Weekdays carry 4 to 7 transactions across the 4 ACTIVE and 2 INACTIVE accounts, weekends 1 to 3 (interest and fees). Some days repeat the previous day's row unchanged, some add a row for a non-existent client/account, and some repeat an earlier reference with changed content. Run in date order together with the three sample files, the 32 days give 164 rows: 139 new, 8 unchanged, 17 rejected, 139 stored transactions. Files for days after the upload date cannot be imported until that day arrives, because the Manifest refuses future days.
- **Checked locally (6 November):** `python -m pytest tests/test_imports_slice.py tests/test_lambda_entry.py tests/test_delivery.py tests/test_core_acceptance_regressions.py -q` in a Python 3.12 venv: 71 passed, 1 skipped. The new cases cover the per-day Manifest, an empty day, re-export counts, rejected repeats and the upload `--day`/`--replace` paths. The four sample files run through `imports.process` on a temporary SQLite store gave the table's counts, and a separate recount from the JSON agreed. Frontend `npm run lint` and `npm run build` passed, and the run list and details were rendered from page-memory data as Admin and Agent (screenshots not committed).
- **Not done:** no deploy, no S3, Lambda or Aurora call from this change, no live upload or run. The real S3 behaviour of `ExportObjects` (missing-key 404 mapping, `put_version` on the versioned bucket) is covered by fakes only. Live acceptance remains open.

**Deployed to AWS on 5 November 2026 from `feat/imports-slice` at `8f5a68c` (not yet reviewed or merged into `main`).** The code was first committed at `a8e5061`; `backend/` is unchanged since `b9bdac6` (tree `29ddd6e2245894c40e7f89ef00e34f32bc6b018c`). The imports slice is live with its daily pull on; see [Rollout record](#rollout-record-5-november-2026) for what was observed and what is still unrecorded.

The slice puts bank transactions and balance snapshots into the cloud CRM, following the architecture diagram's Flow C ("Independent source import · daily pull"): the scheduled Fetch function is the only caller of the independent mock-bank source. It adds no resources. The 3 functions, the `source` HTTP API, the `ingestion` queue and its DLQ, buckets B02, B03 and B04 and the `import-fetch` schedule already exist in the manifest and in OpenTofu; this change gives them working handlers.

## Flow

```
Staff "Start import" ── Core POST /import-runs ──> import run PENDING (no job, no source call)
                                                         │
EventBridge import-fetch (daily 02:00 Asia/Singapore)    │
  {"mode":"DAILY_IMPORT"} ──> fetch ── registers yesterday's run once (daily-import:<day>)
                                │      then for each PENDING run, oldest first (max 5 per pull):
                                ├─ SigV4 GET source /exports/<day> ──> manifest (IAM-only HTTP API)
                                ├─ SigV4 GET the exact downloadUrl ──> manifest (bytes from B02 fixture)
                                ├─ size + SHA-256 check
                                ├─ OK: bytes -> B03 imports/<runId> (conditional create)
                                │      one SQL tx: run RUNNING + IMPORT job (exact B03 version + digest)
                                ├─ integrity failure: bytes -> B04 imports/<runId>; run FAILED
                                ├─ 404 (no export for that day): run FAILED
                                └─ source unreachable: run stays PENDING (fetchAttempts+1); FAILED after 3 pulls
publisher (outbox-publish, every minute) ── IMPORT ──> ingestion queue
processor (ingestion consumer) ── lease job; read exact B03 version; re-check digest
       one SQL tx: imports.process (rows -> transactions, balances, run COMPLETED/PARTIAL) + job result
```

A browser request never reaches the source or Fetch: Core can only register a PENDING run. On AWS a staff-requested run is fetched at the next daily pull (02:00 Singapore time); the Ingestion Runs page says so in a Cognito build and polls only while a run is RUNNING.

## What changed

| Area | Change |
|---|---|
| `app/source_export.py` (new) | The export document builder, shared by the local source container and the Manifest Lambda, so both serve byte-identical exports for the same fixture and day. Fixture key constants. |
| `app/source.py` | Uses `source_export`; responses unchanged. |
| `app/imports.py` | `fetch_export()` (manifest, untrusted-URL, size and hash checks, shared by local and cloud); `SourceIntegrityError` carries downloaded bytes for quarantine; `register_daily()` (one scheduled run per day, same idempotency key as the local scheduler); runs record `exportDate`, `trigger` and `requestedBy`. On cloud, `POST /import-runs` registers a PENDING run and enqueues nothing. Local behaviour is unchanged. |
| `app/lambda_handlers/manifest.py` | Serves `GET /exports/<day>` and `GET /objects/<day>/<day>` behind the IAM-only source API. Refuses requests without a verified IAM caller, non-GET, unknown hosts, future days and malformed paths. Reads the fixture from B02 at its exact current version and stored SHA-256. Runtime role `source`: no Aurora settings, and refuses them if present. |
| `app/lambda_handlers/fetch.py` | The scheduled pull and stale-run repair described above. |
| `app/lambda_handlers/processor.py` | Ingestion consumer with partial batch failures. Lease (330 s) blocks a concurrent duplicate delivery; completed/failed jobs and stored results are acknowledged without re-running. Integrity failures and the third failed attempt mark job and run FAILED and are acknowledged; other failures return the job to PENDING and are retried by SQS. |
| `app/lambda_handlers/publisher.py` | `QUEUE_ENV` maps `IMPORT` to `AWS_QUEUE_URL_INGESTION`. |
| `app/aws/source_api.py` (new) | `SignedSourceClient`: SigV4 (`execute-api`, Singapore) GETs with frozen role credentials, only to the configured source API, no redirects, 10 MiB bound; `SourceTransportError.status`. |
| `app/aws/storage.py` | `S3PrivateObjects.current_version()`: exact current version, size and stored SHA-256 of an operator-uploaded object. |
| `app/runtime.py` | Role `source` for the Manifest Lambda (no Aurora settings required; refused if present). |
| `scripts/upload-source-fixture.{sh,py}` (new) | Operator upload of the synthetic fixture to B02 `fixtures/<FIXTURE_ID>`, write-once. |
| Frontend `ImportRunsView.tsx` | Cognito build: explains the scheduled pull; polls every 10 s only while a run is RUNNING. Local build unchanged. |
| OpenTofu `tofu/workloads` | `enabled_job_kinds` accepts `IMPORT`, and only together with the `imports` slice. No resource, permission or schedule change. |

Audit: Fetch records `IMPORT_FETCH_QUEUED` / `IMPORT_FETCH_FAILED`, the processor `IMPORT_COMPLETED` / `IMPORT_FAILED` (in-process `audit.capture`, as Core still does for reads, denials and failures; Core's successful revisions go through Capture once the 7 November change is deployed), plus revision-retained events for every run state change. The B10 copy follows through the existing audit queue.

## Offline evidence (5 November 2026, `feat/imports-slice` at `a8e5061`)

- Backend `pytest`: 804 passed, 51 skipped (`backend/.venv`, Python 3.12.14). `tests/test_imports_slice.py` (29 tests) runs the real Data API adapter over the SQLite fake: Core registration, the Manifest handler's bytes equal the local source's, refusals, end-to-end register → fetch → publish → process with redelivery, Agent A sees the transaction and balance, Admin gets 403, tampered export quarantined, 404, unreachable source up to the attempt bound, batch and time-budget deferral, processor integrity/transient/lease paths, foreign queue and wrong-kind envelopes, the `source` runtime role, `current_version()`, SigV4 signing and URL binding, and the fixture upload helper. `tests/test_lambda_entry.py`: the three handlers are no longer stubs; the Lambda image imports `fetch`/`processor` with the cloud settings and `manifest` without Aurora settings.
- Workloads `tofu test` (mock providers, OpenTofu 1.13.2): 42 passed, 0 failed, including `import_jobs_need_the_imports_slice` and `imports_slice_handlers_get_what_they_read`.
- Frontend: `npm run lint`, `npm run build`, `test:demo-bundle`, `test:uploads` passed. `test:bundle-credentials` and a Cognito build with `test:cognito-bundle` were **not run** in this session.
- Lambda image (run by the team on 5 November): `scripts/release-images.sh --build-only` with Podman built `localhost/crm-lambda:eb1b31e` (code identical to `a8e5061`), `arm64`, 621 MB, on an x86_64 host under qemu emulation. Under the Runtime Interface Emulator with dummy settings and no AWS credentials, **10 passed, 0 failed**: processor refuses a Scheduler payload and fails a message from another queue (`batchItemFailures`); manifest returns 403 for an unsigned request and 404 for a future day, refuses a non-HTTP event, and refuses to start with Aurora settings; fetch refuses another mode and accepts exactly `{"mode":"DAILY_IMPORT"}` (stopping at the missing `SOURCE_API_URL`); core answers an API Gateway event carrying a mode in its body with HTTP 401; kyc-worker still refuses (`slice not enabled`). A first run had one failure from the check script's own allowed-origin setting (403 `ORIGIN_DENIED`, which also showed the body did not select a Scheduler mode); corrected and re-run.

Not proven offline: SigV4 acceptance by the real API Gateway authorizer, IAM, S3 checksums/KMS on real objects, the scheduler's payload delivery, SQS batch behaviour, Aurora locking.

## Operator steps (executed on 5 November 2026; see the rollout record below)

Do these after the core-audit triggers are on (AWS-STATUS-AND-NEXT-STEPS.md §2.4: `event_sources_enabled` and `schedules_enabled` true), one at a time. Deploy with `scripts/deploy.sh` from a clean checkout of the reviewed commit.

How `scripts/deploy.sh` treats slices: `--slices` sets `enabled_slices` for the workloads plan (the value in `prod.tfvars` is overridden) and builds and records the image for every function in those slices. The default is the list in `deploy/slices.txt`, now `core-audit,imports` (it was `core-audit` alone). Passing fewer slices, for example `--slices core-audit`, makes the plan remove the three imports functions and their API, queue trigger and schedule.

1. `AWS_PROFILE=<profile> scripts/upload-source-fixture.sh`: writes `backend/fixtures/demo-source.json` (2 synthetic transactions, 2 balances for `ACC-DEMO-0204/0205`) to B02. Those accounts exist only after `--demo-data` has loaded the demo clients and accounts.
2. In `tofu/workloads/prod.tfvars`: keep `enabled_job_kinds = ["AUDIT"]` (or leave it unset) and add `"import-fetch" = false` to `schedule_state_overrides`, next to any `lifecycle-repair` entry, so the daily pull stays off.
3. `AWS_PROFILE=<profile> scripts/deploy.sh plan --slices core-audit,imports`, then `apply` with the same flag. Because `backend/` changed, this builds and pushes a new image and gives it to all eight functions, so the five core-audit functions also move to the new image (core-audit checks recorded against the old digest then describe the previous image). Review the workloads plan: additions for the 3 functions with their roles, policies and log groups, the `source` HTTP API (stage, route, integration, Lambda permission, fetch's `execute-api` policy), the ingestion queue trigger and the `import-fetch` schedule (DISABLED); in-place image updates for the five core-audit functions. Foundation: no changes. Anything replaced or destroyed is a reason to stop.
4. Smoke test: invoke `fetch` once by hand with `{"mode":"DAILY_IMPORT"}` and read its log line (`registered`, `queued`, `failed`, `retrying`). Check B03 holds `imports/<runId>` and the run is RUNNING.
5. Set `enabled_job_kinds = ["AUDIT", "IMPORT"]` and run `scripts/deploy.sh apply --slices core-audit,imports`. The publisher sends the queued IMPORT job; the processor imports it.
6. Run the acceptance checks below, then remove the `import-fetch` override and apply again (same `--slices`), so the daily pull runs.

## Acceptance checks to run in the account

Record each with a timestamp, request IDs, B03/B04 object version IDs (not contents), the image digest and the commit SHA.

1. An unsigned `GET <source_api_url>/exports/<yesterday>` gets 403 from API Gateway; the source API is not reachable without SigV4.
2. Admin "Start import" for a past day returns 202, and the run stays PENDING with no IMPORT job until the next pull.
3. After the pull (manual invoke, later the schedule): the run is RUNNING then COMPLETED, `acceptedCount` 2; `imports/<runId>` in B03 has a version whose SHA-256 equals the run's `sourceSha256`.
4. Agent A sees `SYNTHETIC-DEMO-0204` under ACC-DEMO-0204 → Transactions, and the balance is no longer stale. Admin gets 403 on that account's transactions; Agent B is denied.
5. A second run for the same day imports nothing new (the transaction count stays 2).
6. Re-driving one IMPORT message (send the same `jobId` envelope to the ingestion queue) is acknowledged without changes; the DLQ stays empty.
7. Integrity: re-running `upload-source-fixture.sh --fixture <a changed copy>` is refused and the stored version is unchanged. The quarantine path (B04, run FAILED with `SOURCE_INTEGRITY`) is covered offline only; altering exports in the shared account is not part of this check. Record that B04 is empty after the normal runs.
8. Audit: `IMPORT_FETCH_QUEUED` and `IMPORT_COMPLETED` rows exist and reach B10.

## Rollout record (5 November 2026)

Everything here was reported by the team or pasted as command output; no AWS call was made by the session that wrote this file. Times are Singapore unless marked UTC.

| Step | What happened |
|---|---|
| Prerequisites | Core-audit triggers on (`outbox-publish`, `audit-repair`, queue mappings); demo clients and accounts seeded with Agent A as owner. |
| Fixture | `scripts/upload-source-fixture.sh` wrote `backend/fixtures/demo-source.json` to B02 (version and digest not recorded). |
| First plan | `deploy.sh plan --slices core-audit,imports` stopped with `image_digest must be a sha256 digest` for the three new functions: `plan` never builds images, so it used the existing digests file, which listed only core-audit functions. Expected; `apply` builds first. |
| Apply 1 | `deploy.sh apply --slices core-audit,imports --spa`: image built and pushed for all eight functions; workloads plan **20 to add, 6 to change, 0 to destroy** (3 functions × function/role/policy/log group, source API ×4, manifest invoke permission, fetch `source-api` policy, ingestion trigger, `import-fetch` schedule DISABLED; image updates on the 5 core-audit functions and one further in-place change, expected to be the scheduler role policy); SPA released. |
| Smoke test | Admin started an import for 2026-11-04; `fetch` was invoked from the Lambda console with `{"mode":"DAILY_IMPORT"}`. Two runs for 2026-11-04 went to Running: the staff request and the pull's own run for "yesterday" (it was already 5 November in Singapore). The invoke response was not pasted. |
| Apply 2 | `enabled_job_kinds = ["AUDIT", "IMPORT"]`: the publisher sent the IMPORT jobs and the processor imported them. Summary line not pasted. |
| Result | Both runs **Completed, 2 accepted, 0 rejected**. Agent A: Amelia Tan, ACC-DEMO-0204, balance SGD 25,000.00 with transaction `SYNTHETIC-DEMO-0204` (booking date 2026-10-08); Daniel Lim, ACC-DEMO-0205, SGD 42,000.00 with `SYNTHETIC-DEMO-0205`. Admin sees only the client overview. |
| Queues | `dlq-ingestion`, `dlq-audit-q`, `ingestion`, `audit-q`: 0 waiting, 0 in flight. |
| Apply 3 | `import-fetch` override removed: **0 added, 1 changed, 0 destroyed**. The daily pull (02:00 Singapore) is on. Source API: `https://t4qrbtetjk.execute-api.ap-southeast-1.amazonaws.com`. |

Acceptance checks against that record:

| Check | Status |
|---|---|
| 1. Unsigned source API request refused | Not run. |
| 2. Staff request stays PENDING until the pull | Consistent with what was seen (runs moved to Running only after the manual pull), not recorded as its own observation. |
| 3. Run RUNNING → COMPLETED, B03 digest equals `sourceSha256` | Completion **passed** (2 accepted). The B03 object digest comparison is not recorded. |
| 4. Agent A sees the data; Admin and Agent B denied | Agent A and the Admin's overview-only view **passed**. Agent B not tested. |
| 5. Same-day second run imports nothing new | **Passed**: two runs for the same day, each 2 accepted, one transaction per account. |
| 6. Redelivered IMPORT message acknowledged without change | Not run. |
| 7. Fixture write-once; B04 empty | Not run. |
| 8. Import audit events reach B10 | Indirect only: the audit DLQ is empty; the specific `IMPORT_*` events were not looked up. |

## Known limits

- Staff-requested runs wait for the daily pull (by design, following the diagram). Up to 5 runs are fetched per pull; the rest wait for the next one.
- A source outage holds a run PENDING for up to 3 daily pulls before it fails.
- The fixture is fixed: every day's export carries the same two transactions with that day's balance snapshot. Updating it needs a deliberate replacement; the upload script never overwrites.
- `records.list_records(c, "import")` in Fetch reads all runs to find PENDING ones; fine at demo scale (see the unbounded-read note in aws-core-audit/README.md).
- The `capture` invoke permission the manifest gives the processor is unused: audit capture is in-process (Core's successful revisions go through Capture only once the 7 November change is deployed).
