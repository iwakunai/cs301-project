# Transcribe verification, release gates and rollback

Status: PROPOSED for deployment; local implementation and test receipts are recorded in [IMPLEMENTATION.md](IMPLEMENTATION.md). Baseline f42603eff66d6e90abfd79039975f6627d9cba13, 5 November 2026 (Asia/Singapore).

The gates below remain the acceptance contract. Local tests are separate from AWS access tests and live hosted behavior; no cloud acceptance follows from an offline pass.

## Planning-session checks actually performed

- Current course main was cloned and its remote head rechecked as f42603eff66d6e90abfd79039975f6627d9cba13.
- Existing repository guard: 893 tracked files passed the path/common-key checks.
- Existing guard regression suite: four tests passed.
- Current-file publication reference scan: 891 files scanned, zero restricted matches; environment/configuration data excluded. This does not scan past commits or establish absence of information in rendered binary images.
- Changed JSON documents parsed successfully; seven local links in new documents resolved.
- Staged change boundary contains documentation only; no backend/frontend/runtime/infrastructure implementation was changed. Whitespace check passed.
- User-operated browser navigation was observed in AWS account 426909276917, Asia Pacific (Singapore): standard Transcription jobs showed zero with no search filter; initial Create transcription job fields were inspected; B06 audio existed with Objects (0); the CRM function list contained ten functions including email-adapter/wa-adapter and no audio-start/audio-result; both audio work queues and matching DLQs existed. No provider job was submitted and no AWS configuration was changed.
- Native Chrome reading worked; automated input reported failed to activate captured window. The user handled navigation/login/MFA. No AWS CLI access or secret retrieval was used.
- Start queue details were observed: Standard, SSE-SQS, DLQ Enabled, 12-minute visibility, four-day retention, zero delay/receive wait, 256 KiB maximum message, zero available/in-flight/delayed messages. No edit was needed. This does not establish completion-queue policy, consumer IAM or actual event delivery.
- Completion rule was observed Enabled on default with Transcribe COMPLETED/FAILED pattern; target audio-result-q uses Matched event input, five retries, one-hour event age and target-failure DLQ. No rule/target edit was needed. This is a configuration observation, not an event-delivery test.

These are planning/documentation and visible-page checks, not deployment/provider/workflow acceptance.

## Current implementation commands

The proposed file names in the original matrix below are historical contracts. Implemented coverage is consolidated in these actual commands, run from backend/:

```sh
python -m pytest tests -q
python -m pytest tests/test_transcribe_slice.py tests/test_deploy_release.py -q
# Explicit isolated loopback PostgreSQL DSN required; never target Aurora:
python -m pytest tests/test_transcribe_postgres.py -q
```

From frontend/: `npm run build`, `npm run test:uploads`, `npm run test:transcribe-uploads`, `npm run test:review`, `npm run test:cloud-auth`, `npm run test:calendar`, `npm run test:bundle-credentials`. From the repository root: `scripts/release-images.sh --build-only`, then `python scripts/verify-transcribe-image.py localhost/crm-lambda:<full-commit-SHA>`; this builds locally and never publishes. Foundation/workloads `tofu test` uses mocks. See IMPLEMENTATION.md for actual receipts and remaining live gates.

## 1. Focused implementation tests

| Proposed test file | Required behavior evidence |
|---|---|
| backend/tests/test_audio_cloud.py NEW | Cloud registration checksum, current owner, fixed prefix, exact headers, HELD outbox, finalization, source creation, repeated/lost completion and safe original access |
| backend/tests/test_audio_provider_jobs.py NEW | Additive migration, unique provider lookup, generation fencing, current-source/owner guards, bounded indexed recovery and admission behavior |
| backend/tests/test_transcribe_slice.py NEW | Real handlers with injected providers: valid SQS sources, event parser, start acknowledgement/ConflictException, pending/completed/failed, early/duplicate/missed completion and safe public receipts |
| backend/tests/test_audio_decode.py NEW | Valid MIME fixtures, durationless WebM, 600/601-second boundary, corrupt input, decoder timeout, output bounds and cleanup; native tests separately marked |
| backend/tests/test_aws_providers.py | en-GB/en-US accepted; en-SG rejected; deterministic request; binding mismatch; output version/KMS/owner validation; complete reads; timing and multibyte record limits |
| backend/tests/test_aws_storage.py | Conditional processing create, identical 412 reconciliation, divergent object refusal, exact browser audio GET version with no required custom headers |
| backend/tests/test_cloud_runtime.py / test_runtime_guard.py / test_lambda_entry.py | Cloud-only config, safe imports without local models, intake disabled by default, HTTP cannot invoke repair modes |
| backend/tests/test_channels_slice.py / test_channel_evidence_cycle.py | Accepted email audio consumed once; stale backlog suppressed; documents UNCLASSIFIED/HELD/classification unchanged |
| backend/tests/test_imports_slice.py / test_aws_core_audit_adapters.py | AUDIT/IMPORT mapping/readiness/claim behavior unchanged with AUDIO absent or present |
| backend/tests/test_deploy_release.py | Alias selects exactly two audio IDs; full legacy selection unchanged; schema before images; failure prevents release; unknown alias rejected |
| frontend/tests/upload-contract-check.cjs | Legacy local/document flow, S3 empty PUT response/version header, finalize, duplicate/412/lost response, cancellation and uncertain draft recovery |
| frontend/tests/review-model-check.cjs | Exact text, provider timing, repeated quotes, gaps, no fabricated speaker/word alignment |
| frontend/tests/browser/transcribe-upload.spec.ts NEW | Synthetic cloud-shape upload, retry, completion, original playback and independent manual approval; no real provider calls in CI |
| tofu/workloads/tests/workloads.tftest.hcl | Alias/backward compatibility, AUDIO prerequisites, per-queue controls, env, IAM/prefixes, batch/concurrency, preserved non-audio settings |
| tofu/tests/storage.tftest.hcl / manifest.tftest.hcl | Processing policy, unchanged allocation, existing slices unchanged, no new bucket notification |
| tofu/tests/outputs.tftest.hcl / providers tests as applicable | Stable names, alias membership output, project-prefixed completion rule, SES/Textract unchanged |

Prefer behavioral assertions over string-only tests of implementation. Use the existing tests/cloud_harness.py with injected service clients for APP_ENV=aws paths. Block all SDK network/metadata access in ordinary tests.

Required failure cases:

- Browser supplies another evidence's version, changed checksum, forged key or expired registration.
- Accepted object changed/replaced after HEAD, stale acceptedVersion, null version or KMS mismatch.
- Registration accepted twice, duplicate outbox send, completion arrives before start receipt, duplicate final commit acknowledgement lost.
- Lambda dies before start, after provider acceptance, after receipt save or after source commit.
- Start returns timeout/5xx/ConflictException; reconciliation matches or detects a mismatched existing job.
- Wrong queue ARN, wrong account/region/event type, arbitrary provider name, unknown job and browser-supplied repair mode.
- Result refers to another job/output key, truncated or oversized JSON, invalid/overlapping timing, no speech and provider FAILED.
- Owner reassigned, staff disabled, client deleted or source changed while provider runs.
- Two start workers compete for the same job and for the last admission slot.
- Owner changes during provider execution: no source enrollment and no premature admission-slot release; terminal completion is still reconciled.
- Result worker crashes or loses SQL acknowledgement: one source transition, one execution result and deduplicated outcome audit.
- Independent audit is unavailable: business result persists and retained SERVICE revision context supports the existing revision repair.

## 2. Real PostgreSQL and native-container gates

The fake Data API SQLite harness cannot prove FOR UPDATE, advisory locks, transaction isolation or PostgreSQL result sizes. Use only a separately authorized disposable synthetic PostgreSQL schema/database for concurrency tests; never point regression tests at the shared production database.

Prove:

1. The admission advisory lock prevents two new provider admissions exceeding the configured limit.
2. Every mutation path follows the same lock order; no result/start lock inversion under concurrent reassignment/finalization.
3. Expired lease generations reject old worker commits.
4. Source/job/provider/execution-result changes commit together or roll back together.
5. Migration can run once/re-run as already-applied without editing previous checksums.
6. Bounded provider repair queries use the recovery index. No unbounded generic records scan.
7. Final source records remain under the planned byte bound. Test non-ASCII text and timing-heavy outputs.

Build the exact arm64 Lambda image. Import all currently deployed handlers; run local Lambda Runtime Interface Emulator smoke tests. Decode actual synthetic WAV/MP3/MP4/Ogg/FLAC/WebM, including browser WebM with no container duration. Verify no model initialization/download/network codec occurs. Retain binary/source/image provenance.

## 3. Shared regression commands after implementation

Run in the established isolated development environment, using already reviewed dependency setup. Do not source an environment/credential file into tests.

From backend:

    python -m pytest tests/test_audio_cloud.py tests/test_audio_provider_jobs.py tests/test_transcribe_slice.py tests/test_audio_decode.py tests/test_aws_providers.py tests/test_aws_storage.py -q
    python -m pytest tests/test_channels_slice.py tests/test_channel_evidence_cycle.py tests/test_imports_slice.py tests/test_cloud_runtime.py tests/test_cloud_security.py tests/test_aws_core_audit_adapters.py tests/test_lambda_entry.py tests/test_runtime_guard.py tests/test_deploy_release.py -q
    python -m pytest tests -q

From frontend:

    npm run build
    npm run test:uploads
    npm run test:review
    npm run test:calendar
    npm run test:cloud-auth
    npm run test:demo-bundle
    npm run test:bundle-credentials
    npx playwright test tests/browser/transcribe-upload.spec.ts
    npx playwright test tests/browser/interaction-flow.spec.ts --grep "review workspace"

Also run the existing Cognito build/bundle guard through the repository's documented build configuration. Inspect desktop and narrow-screen upload/transcript/replay/retry screens; no layout redesign is proposed.

From root:

    python -B scripts/check-repository.py
    python -B scripts/test-repository-check.py
    git diff --check
    scripts/deploy.sh check
    docker compose config --quiet

Inspect scripts before execution. scripts/deploy.sh check initializes validation providers/modules and may need installed tooling/downloads; run only in the authorized implementation environment. No plan/apply/destroy is part of ordinary regression.

## 4. Infrastructure plan acceptance

Save a private operator record of actual previous settings and image digests. Never commit raw state/plan/console exports.

Expected plan changes:

- Two existing-design audio Lambdas/roles/log groups, two mappings and two schedules become selected.
- Small audio IAM/policy/configuration changes and the existing completion-rule name-prefix filter.
- New additive SQL migration through the existing runner.
- Necessary Core/publisher/shared-image changes and the matching SPA release.

Expected unchanged behavior:

- Existing enabled slices and infrastructure addresses retained.
- Existing imports/channels/security configuration and trigger/schedule states retained.
- No database replacement, new network/NAT, new source API, new queue/bucket, extra document worker activation, Cognito scope change, SES identity replacement or DNS/zone change.
- No DOCUMENT/AI publication and no automatic summary/task approval.

If the existing common-image release changes all selected image digests, that is a real rollout risk. Verify imports, email intake, signed channel text, staff/security and audit immediately after deployment; do not describe untested shared image updates as harmless.

## 5. Live synthetic acceptance

Each check records operator, timestamp, code commit/image digest, relevant safe IDs, actual observations and outcome:

| Check | Pass condition |
|---|---|
| Browser direct upload | 20 MiB policy enforced; bytes go to B06, not API Gateway; completion accepts exact version |
| Original retrieval | Owning Agent obtains a short-lived exact-version URL; another Agent denied |
| Decode/provider | Stable processing version/checksum and one matching Transcribe job |
| Event delivery | Default-bus rule -> audio-result-q -> result worker, with no raw transcript in event |
| Persistence/UI | Same source gains actual recognized text, valid timing when available, completed status; reload preserves it |
| Manual approval | Transcript alone creates no authoritative summary/task; explicit manual review still works |
| Channels compatibility | Existing accepted email AUDIO job reuses its original evidence/source/job IDs |
| Recovery | Dropped completion repaired; uncertain start reconciled without a second paid job |
| Staleness | Reassigned/deleted/disabled source rejected without old-owner result enrollment |
| Failure | Invalid media/provider failure creates safe visible error and preserves the original |
| Existing workflows | Real post-release core/audit/import/channel/security checks pass within their stated scope |
| Operations | Consumer/delivery DLQs and alerts function; no source text in logs; actual cost/usage recorded |

Browser response and final provider processing time are separate measurements. A pending acknowledgement alone does not establish the full UI latency requirement or provider completion SLA.

## 6. Pause and rollback

1. Set transcribe_intake_enabled=false. Existing accepted/reconcilable uploads remain readable; no new browser registrations.
2. Remove only AUDIO from enabled_job_kinds, retaining all existing non-audio entries. This stops new AUDIO publication.
3. Disable only audio-q and audio-start-repair. Keep audio-result-q and result repair active to collect already accepted provider jobs.
4. Reconcile all STARTING/START_UNKNOWN/WAITING_PROVIDER rows using the saved names. Keep original and processing versions intact. Do not claim that disabling Lambda cancels a provider job.
5. Once outstanding provider jobs are resolved, disable result mapping/result repair if needed. Retain table, source records, results and both workers until recovery is complete.
6. If the image must be rolled back, use the recorded previous digests through a reviewed workloads plan. Keep functioning new audio collectors until drained; do not replace them with disabled stubs while providers are outstanding. Restore a compatible SPA/backend pair. Retain all other active slices.
7. Leave migration 0004 in place; no destructive down-migration or source deletion. Returning old code can make new S3 audio viewing unavailable, which must be reported as a limitation.
8. Do not purge/redrive queues blindly. Resume with the same source/job identities after the fix and explicit operating decision.

Prefer disabling this opt-in feature while retaining working collectors over removing its resources. Record any temporary console drift and reconcile it in the next reviewed infrastructure change.

## 7. Evidence template for implementation and deployment

    Date/time/timezone:
    Operator/authorization:
    Account/environment/region:
    Code commit / image digest / selected slices:
    Migration/schema result:
    Material before -> after settings:
    Result: proposed / applied / partial / failed / rolled back:
    Checks actually run and safe receipt references:
    Live state and remaining old/disabled components:
    Cost, security, retention and dependency implications:
    Rollback/recovery status:
    Remaining work / next owner:

Keep tested and untested cases explicit. Offline SDK tests do not establish worker IAM, KMS, real provider quality, full cloud performance, recovery, privacy acceptance or the budget ceiling.
