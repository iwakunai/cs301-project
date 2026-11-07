# Transcribe: exact proposed code changes

Planning baseline: f42603eff66d6e90abfd79039975f6627d9cba13. This is the original implementation contract; see [IMPLEMENTATION.md](IMPLEMENTATION.md) for implemented boundaries, adjustments and verification.

Use the existing one-Core, responsibility-worker architecture. Implement new audio service/repository code in separate modules; shared files receive narrow delegations, optional fields or additive configuration only. Function names below marked NEW are implementation contracts proposed by this plan.

## 1. File-level change boundary

| File | Exact change | Boundary to preserve |
|---|---|---|
| backend/app/features.py | UploadInput gains optional sha256; audio_upload delegates to audio_cloud.register_audio_upload only in cloud mode | Local register_upload, document DTO/decisions, AI/summary/task handlers unchanged |
| backend/app/storage.py | Add cloud AUDIO complete route and cloud AUDIO branch in access; route to new service module | Local PUT and document paths unchanged; no S3 upload trigger |
| backend/app/audio_cloud.py NEW | Registration, exact-version finalization, accepted-original access; audio-specific authorization and fences | No changes to channel parsing or approved profile data |
| backend/app/audio_provider_jobs.py NEW | Provider-job persistence, claims, generation fencing, lookup and bounded recovery | No rewrite of jobs.py, worker.py or generic record storage |
| backend/app/audio_transcribe.py NEW | Shared start/result/recovery orchestration for both handlers | No SDK call inside SQL transaction; no local model fallback |
| backend/app/audio_decode.py NEW | Bounded native conversion and measured duration | No Whisper/Ollama import or model download |
| backend/app/aws/storage.py | Add processing-object conditional writer/readback and browser-compatible exact-version audio read URL | Existing S3PrivateObjects write_once/read_bytes/read_url contracts preserved |
| backend/app/aws/providers.py | TranscribeAudio only: supported default, deterministic request builder, response binding, timings | TextractDocuments and BedrockProposals unchanged |
| backend/app/lambda_handlers/audio_start.py | Replace stub with guarded SQS AUDIO and exact REPAIR_START entry | HTTP envelopes refused |
| backend/app/lambda_handlers/audio_result.py | Replace stub with guarded EventBridge-through-SQS and exact REPAIR_RESULT entry | Arbitrary job IDs/URLs never trusted |
| backend/app/lambda_handlers/publisher.py | AUDIO -> AWS_QUEUE_URL_AUDIO_Q; AUDIO-only PENDING readiness filter | AUDIT/IMPORT publication and lease semantics unchanged |
| backend/app/runtime.py | Audio-role-specific required configuration validation if added; cloud intake validation at point of use | Existing core/source/worker startup rules retained |
| backend/migrations/0004_transcribe_jobs.sql NEW | One provider-job table and recovery indexes | Do not edit historical migration bytes or seed existing data |
| backend/Dockerfile.lambda | Native arm64 decoder build/copy stage; code stays in existing shared image | Lambda Python 3.12, runtime entry commands, no fixture seeds |
| frontend/src/api/types.ts | Optional sha256 argument, optional uploadMode/completionUrl fields | Existing document/mock caller compatibility |
| frontend/src/api/httpClient.ts | Send optional checksum; private S3 PUT then authenticated completion; safe reconciliation | Existing local XHR path; never send Cognito/CSRF to S3 |
| frontend/src/features/interactions/InteractionComposer.tsx | Compute SHA-256 over the selected File before registration and pass it | Layout, recorder, file choice, draft and separate approval flow unchanged |
| frontend/src/components/files/audioChecksum.ts NEW | Bounded Web Crypto helper for <=20 MiB file | In-memory only; no localStorage/sessionStorage |
| tofu/modules/manifest/main.tofu | Add transcribe selection alias data; narrow only audio provider job ARNs/prefixes; audio-start memory 1024 MiB | Function/bucket/queue/schedule IDs and existing slice membership retained |
| tofu/workloads/variables.tofu | Add alias validation, AUDIO validation, per-queue state overrides, language/intake/admission variables | Existing defaults and legacy settings preserved |
| tofu/workloads/main.tofu | deployed includes functions selected by legacy slice OR alias | Existing selections produce the same resource keys |
| tofu/workloads/functions.tofu | Inject proposed audio config and core intake flag | Existing per-function resource grants/env construction |
| tofu/workloads/events.tofu | audio-q/audio-result-q batch 1, window 0; per-queue enabled override | Other queue batches and flags unchanged |
| tofu/workloads/outputs.tofu | slice_functions includes alias IDs | Existing output entries unchanged |
| tofu/workloads/iam.tofu | Scope Transcribe operations to crm-*; verify result-reader keys | No additional provider permissions for Core, imports or channel adapters |
| tofu/storage.tofu | Enforce conditional creation and no runtime deletion on B06 processing/ | Existing non-audio bucket statements preserved |
| tofu/providers.tofu | Add crm- job-name prefix to the existing transcribe-completion rule | Existing target/retries/DLQ, SES rule and Textract route preserved |
| scripts/deploy.sh | slice_functions recognizes the alias and returns its two IDs exactly | Approval/account/migration order, domain/SES guard, current release mechanics |
| .github/workflows/deploy.yml | Clarify slice input and preserve-current-slices guidance | Original baseline had no push apply; current reviewed main auto-applies (see IMPLEMENTATION.md); preserve its review/OIDC/destruction guards |
| tofu/workloads/prod.tfvars.example | Document opt-in audio settings and preserving existing settings | No real deployment settings or credentials committed |
| docs/aws/AWS-MIGRATION.md, docs/aws/OPENTOFU.md, docs/aws/slices/transcribe/* | Current implementation/release/acceptance evidence when code lands | Label proposed, merged, applied and actually tested separately |

## 2. Cloud browser contract

Preserve POST /api/v1/clients/{client_id}/audio-uploads and its 202 response.

Add optional UploadInput.sha256 as 64 lowercase hex characters. Require it for cloud browser audio, not local audio or channel registration. Missing/invalid checksum returns a clear 422 before job creation.

NEW audio_cloud.register_audio_upload(conn, actor, client_id, metadata):

1. Current Agent/owner authorization remains in audio_upload.
2. Refuse new browser intake with 503 AUDIO_UNAVAILABLE unless TRANSCRIBE_INTAKE_ENABLED=1 and required bucket/key configuration is valid.
3. Reuse storage.register_upload to create the existing UUID evidence/job/upload shape, then set only that cloud audio outbox to HELD until completion. Store expected checksum and real audio/<UUID> key in private evidence JSON.
4. Return the existing fields plus uploadMode=S3_PRESIGNED and completionUrl=/api/v1/uploads/<UUID>/complete. Generate a five-minute signed single PUT through S3PrivateObjects(bucket, "audio/", key).upload_url.
5. Sign the current expected MIME, size, checksum, KMS key and If-None-Match: *. Browser sets returned headers; the browser itself supplies Content-Length.

NEW POST /api/v1/uploads/{id}/complete, JSON body versionId optional, bounded non-null string when present:

- Cloud AUDIO only. Authenticate the current staff actor; load the registration and authorize its client. Client cannot supply a bucket, key, source/client ID, checksum, output URI or job kind.
- Resolve a missing version from HEAD on the known registration key. This is necessary after a lost PUT response. Require a non-null version and verify metadata plus exact bounded bytes with read_bytes. HEAD alone cannot accept an original.
- Do S3 verification outside a SQL transaction. Reopen a short transaction; lock/reload client, upload, evidence and job in the documented common order; recheck actor, owner, expiry, expected checksum, evidence version and accepted binding.
- First successful completion binds accepted_path to s3://<configured B06>/audio/<UUID>?versionId=<exact version>, digest, accepted_at; saves UPLOADED evidence and one PHONE_AUDIO source with PENDING transcription; transitions the same job WAITING_UPLOAD -> PENDING and HELD outbox -> PENDING atomically.
- If already accepted, return the saved safe receipt for the same binding without changing source/version or queuing again. Reconciliation of an already accepted registration is allowed after capability expiry when current ownership still permits it. New acceptance after expiry is refused.
- Response contains only id, uploadStatus and uploadedAt. Existing job status endpoint supplies progress. Record independent outcome audit through existing middleware.

HTTP client uploadFile:

1. Legacy registration without uploadMode keeps the existing local upload implementation byte-for-byte where possible.
2. S3 registration: first attempt authenticated completion to reconcile an object already stored. Only ORIGINAL_UNAVAILABLE/404 allows proceeding to PUT.
3. Transfer to the signed HTTPS S3 URL with required headers, no cookies, no bearer token, no CSRF header. Retain existing progress events.
4. S3 returns empty success bodies; obtain x-amz-version-id from response headers instead of treating it as a local JSON receipt.
5. Complete through the authenticated API. On PUT timeout/network failure/412, attempt completion against the same registration. Do not create another registration until the existing outcome has been reconciled.
6. A lost completion response is an uncertain outcome, not permission to replace the source. The existing sendRegisteredFile helper keeps its registration/draft. Map S3 errors into safe bounded existing upload errors without displaying raw XML, signed URL or provider text.

Cloud original access: for AUDIO evidence only, storage.access delegates to audio_cloud.audio_access. Reauthorize current owner, resolve exact accepted version and sign a 60-second GET without the header-only ExpectedBucketOwner parameter. This dedicated browser helper validates the fixed configured bucket/key/version and IAM resource scope before signing. Return the unchanged accessUrl/expiresInSeconds contract so current useReviewAudio and original links can fetch/open without custom headers. Do not relax the existing SDK exact-version readers. Document/original-view changes are a separate increment.

## 3. Provider persistence and transaction contract

Migration 0004 creates audio_provider_jobs with these columns (TEXT unless noted):

    job_id PRIMARY KEY REFERENCES jobs(id)
    evidence_id NOT NULL, client_id NOT NULL, owner_id NOT NULL
    source_version BIGINT NOT NULL, evidence_version BIGINT NOT NULL
    original_bucket NOT NULL, original_key NOT NULL
    original_version NOT NULL, original_sha256 NOT NULL
    original_size BIGINT NOT NULL, original_mime NOT NULL
    processing_key, processing_version, processing_sha256
    duration_seconds DOUBLE PRECISION
    provider_job_name UNIQUE, output_bucket, output_key, output_version
    language_code NOT NULL, request_json
    state NOT NULL
    enrollment_suppressed INTEGER NOT NULL DEFAULT 0
    generation BIGINT NOT NULL DEFAULT 0
    lease_until BIGINT, next_check_at BIGINT NOT NULL
    attempts INTEGER NOT NULL DEFAULT 0, last_error_code
    created_at BIGINT NOT NULL, updated_at BIGINT NOT NULL

Add index on (state, next_check_at, job_id). Keep provider_job_name unique for exact indexed event lookup. Limit request_json to 16 KiB in application validation; no transcript/media bytes enter this table. State allowlist is the PLAN.md state table.

NEW repository methods: claim_start, save_prepared_request, mark_start_unknown, mark_provider_accepted, claim_result, commit_result, mark_terminal, due_starts, due_results. Methods accept the job ID and expected generation. All updates require matching generation/state; inspect rowcount.

Start claim uses a short PostgreSQL transaction with client -> uploads -> evidence/source -> jobs -> provider row locks in a consistent order. SELECT the queued AUDIO job and accepted evidence; validate client membership, current ACTIVE AGENT owner, ownerId/actorId, source binding, accepted version/hash, exact configured prefix and source state. Existing channel jobs use actorId=ownerId, as currently stored; service audit actor remains the worker.

Acquire a transaction-scoped advisory lock using the fixed project key 3010401 before counting PREPARING/STARTING/START_UNKNOWN/WAITING_PROVIDER/COLLECTING admissions. Enforce TRANSCRIBE_MAX_INFLIGHT for new admissions. Already admitted jobs reconcile without taking a second slot. Serialize this lock before any provider-row acquisition; use one documented global lock order and real PostgreSQL concurrency tests. Do not approximate this lock with an unguarded COUNT.

Claim lease: 150 seconds, longer than a 120-second invocation. attempts counts processing claims, not creation of a new provider job. Provider waiting releases the short lease but retains admission until a definite terminal provider state; stale work must not release an outstanding provider slot prematurely.

If a waiting provider's owner/source becomes stale, set enrollment_suppressed=1 without mutating the source, keep its active private provider state and continue bounded status reconciliation. Mark SUPPRESSED only after definite provider completion/failure or proof the start never occurred. A stale public job may be failed safely while this private binding still occupies its provider admission slot. Never clear suppression merely because an owner is reassigned back.

Data API commit uncertainty stops that attempt. Re-read the stable row/execution result before deciding whether further work is needed. The offline SQLite harness must explicitly model the advisory-lock call; it cannot establish PostgreSQL locking correctness.

## 4. Decode and immutable processing input

NEW audio_decode.prepare_audio(original_bytes, mime_type, temp_directory):

- Input bytes already verified by S3PrivateObjects.read_bytes and limited to 20 MiB.
- Write a private temporary input with a server-selected extension. Invoke the packaged ffmpeg directly as an argument list, never through a shell.
- Arguments mirror the existing bounded local decoder: -nostdin -v error -protocol_whitelist file,pipe -i <input> -t 601 -ac 1 -ar 16000 -c:a pcm_s16le <output.wav>.
- Bound process wall time to 45 seconds and output to a temporary file; discard/cap diagnostic output. Restrict the build to local protocols and clean temporary files in finally.
- Measure actual PCM frames with the standard-library wave module. Require finite positive duration <=600 seconds, mono PCM16/16kHz, WAV <=20 MiB. Reject decode/output-limit/timeout as typed safe media errors.

Build FFmpeg 9.0.2 from the official source archive in a native linux/arm64 multi-stage Amazon Linux 2023 build. Record and verify the archive SHA-256 and official signature before the implementation pins it. Disable network, autodetected external dependencies, shared libraries, docs, debug, ffplay and ffprobe; enable the ffmpeg executable and built-in codec/container support needed by the existing seven accepted MIME types. Test WAV/MP3/MP4/Ogg/FLAC/WebM fixtures, including durationless MediaRecorder WebM. Copy only the resulting binary, license/build provenance and required runtime libraries into the final Lambda image. Do not install Whisper, Ollama or weights. A missing/incompatible binary is a failed build gate.

NEW processing writer uses PutObject, not CopyObject, to processing/<original SHA-256>/<job UUID>.wav with IfNoneMatch=*, SSE-KMS and the actual normalized checksum. Existing object on 412 is reused only after exact checksum/size/MIME/KMS/version verification. Never overwrite to recover.

Add B06 processing-prefix policy enforcement of conditional writes, preserving the existing deny to all writers except audio-start. Deny runtime DeleteObject/DeleteObjectVersion on this prefix; scope any later cleanup exception to the explicitly reviewed cleanup/deploy role, not runtime workers. No lifecycle expiration of processing objects is introduced. Test that audio-start itself cannot overwrite without the condition. Existing policy only excludes other roles and is insufficient by itself.

## 5. Provider adapter and handlers

TranscribeAudio constructor: default en-GB, allow en-GB/en-US only. Expose plan_start as a pure validated deterministic builder; preserve start as the SDK-calling entry using the same builder. The service commits the full planned request and stable name before calling start. Do not duplicate token-generation logic in handlers.

Request: LanguageCode=stored language, MediaFormat=wav, MediaFileUri=the stored processing key, exact OutputBucketName/OutputKey, OutputEncryptionKMSKeyId=project bucket key, ShowSpeakerLabels=false. Keep no hidden SDK write retries and Singapore endpoint enforcement.

On ConflictException or a lost start acknowledgement, describe the saved name. Compare returned name, input URI, language/format and completed output location with the stored binding; a collision/mismatch is an explicit error. Missing provider job allows a retry of the identical stored request, with bounded backoff. Never add deferred execution/DataAccessRoleArn casually; the initial plan preserves the adapter's existing caller-credential path, whose real permissions must be verified.

audio_start.handler:

- bootstrap worker guard.
- Accept only SQS from AWS_QUEUE_URL_AUDIO_Q with kind AUDIO via process_sqs_batch, or exact fixed payload {"mode":"REPAIR_START"}.
- process_one delegates to shared orchestration and raises on retryable failure; do not pass local worker.tick.
- After saving acceptance, acknowledge START delivery; do not wait for transcription.
- Repair selects due rows by indexed state, maximum two per invocation and stops when remaining Lambda time is below 55 seconds. Unaccepted WAITING_UPLOAD jobs never reach Transcribe.

audio_result.handler:

- bootstrap worker guard; accept SQS only from AWS_QUEUE_URL_AUDIO_RESULT_Q or exact {"mode":"REPAIR_RESULT"}.
- Use a separate EventBridge-body parser: application job envelopes and completion events have different schemas.
- Validate source aws.transcribe, detail-type Transcribe Job State Change, configured account, region ap-southeast-1, status COMPLETED/FAILED and crm-<64 hex> job name; lookup exact provider row. Treat the event as a hint and fetch provider status.
- Bind/read the known output key's exact non-null S3 version after verified COMPLETED state. Require expected owner, key, size <=1,000,000 bytes, complete bounded JSON stream, encryption and exact jobName/status; never fetch an event-supplied URL.
- Before enrollment re-lock/recheck current client owner, evidence/version/hash, source version, provider generation and prior execution_results receipt. A stale/terminal duplicate cannot mutate source.
- Save source, one execution_results row, public jobs result/status and provider state together. Source gets AWS_TRANSCRIBE, recognized text, duration, valid segments, completed status and original sourceVersion; aiStatus stays NONE.
- Use records.request_context with the SERVICE actor while saving source revisions, then pass retained revisions through the existing independent audit capture/repair path. The existing Capture Lambda accepts REPAIR only; do not invoke it with an invented outcome payload.
- Store only safe sourceId/provider/model in public job.result. Complete/failure audit runs independently after business commit, using stable_event_id(job_id,state) and SERVICE actor. Audit outage does not undo business success.
- Repair scans due provider jobs at most five per invocation, reusing this same routine and respecting remaining runtime; no transcript bytes in Scheduler payload.

Native timing: prefer results.audio_segments where valid, or reconstruct spans from timed pronunciation items and adjacent punctuation. Each segment must map to an exact increasing substring of the canonical results.transcripts[0].transcript, have finite nonnegative start < end <= measured duration+0.5, and not overlap an earlier span. Never derive staff/client identities from speaker labels. Preserve canonical text exactly.

Keep the existing 32,000-character text bound and 2,000-segment bound. Additionally cap the serialized cloud source record at 48 KiB, leaving Data API row headroom. Coalesce adjacent validated spans without dropping text. If timing cannot fit or align, retain full text with no timing and a safe notice. If even the text-only record exceeds the byte bound, fail visibly; never truncate. Native timing parsing is a required increment, not an assumption that the current empty segment list is adequate.

## 6. Narrow shared infrastructure changes

Add alias mapping transcribe -> ["audio-start","audio-result"] while keeping f.slice=documents-audio for these functions. Use one manifest output slice_members combining legacy memberships and aliases. Workloads deployed selection, slice_functions output and deploy.sh slice_functions must all consume that same mapping; reject unknown selectors. Existing documents-audio membership remains four functions.

enabled_job_kinds gains AUDIO. Validate that AUDIO is enabled only when the audio functions are selected and core-audit is present. Do not enable DOCUMENT or AI. Publisher QUEUE_ENV adds AUDIO. claim adds AND (j.kind <> 'AUDIO' OR j.status='PENDING') so unfinished/terminal audio is not published; other kinds retain current semantics.

Add event_source_state_overrides map(bool), default {}, validated against manifest queue names. The mapping uses lookup(overrides, queue_id, event_sources_enabled). Add audio-q=1/audio-result-q=1 batch sizes and explicit zero batching window. Existing schedule_state_overrides is reused without changing its defaults.

Environment:

| Function | Additional consumed variables |
|---|---|
| core | TRANSCRIBE_INTAKE_ENABLED=0/1, AWS_BUCKET_AUDIO, AWS_KMS_KEY_ARN |
| audio-start | AWS_BUCKET_AUDIO, AWS_BUCKET_TRANSCRIPT, AWS_KMS_KEY_ARN, AWS_QUEUE_URL_AUDIO_Q, TRANSCRIBE_LANGUAGE_CODE, TRANSCRIBE_MAX_INFLIGHT |
| audio-result | AWS_BUCKET_TRANSCRIPT, AWS_KMS_KEY_ARN, AWS_QUEUE_URL_AUDIO_RESULT_Q |
| publisher | Existing ENABLED_JOB_KINDS now may include AUDIO; existing AWS_QUEUE_URL_AUDIO_Q generated by manifest |

All keep APP_ENV=aws, AWS_ADAPTERS_ENABLED=1 and their existing AURORA_* configuration. Account is derived from the validated project KMS ARN/runtime configuration. Do not manually set Lambda-reserved AWS_REGION or credential variables.

Resource settings: audio-start 120 seconds/1024 MiB, audio-result 120 seconds/512 MiB; arm64; 512 MiB temporary storage; two maximum concurrent SQS invocations; no provisioned concurrency; leave reserved concurrency unset until account quota review. Both queue visibilities are 720 seconds. Existing work retention 345600 seconds, DLQ retention 1209600 seconds and maxReceiveCount=5 remain.

Narrow audio provider IAM resources to transcription-job/crm-*, audio reads to audio/* and processing/*, processing writes to processing/*, transcript output/read to transcripts/*. Core gains no Transcribe permission. Result reads no original media. Keep required Data API, secret reference, KMS and queue grants. Reuse existing EventBridge rule/target policy and both existing repair schedules; do not add S3 notifications or a new event rule.

## 7. Checks and explicit non-goals

See [VERIFICATION.md](VERIFICATION.md) for acceptance, failure injection, real PostgreSQL checks and rollback.

Do not modify authentication, imports processing, email verdict checks, UNCLASSIFIED document handling, document review/approval, risk policy, task approval, local worker logic, generic db shim, domain names or existing infrastructure addresses as a convenience. If implementation reveals a necessary shared change, describe the exact dependency and add a focused regression before expanding this map.
