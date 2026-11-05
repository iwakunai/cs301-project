# Amazon Transcribe migration plan

Status: PROPOSED for integration/deployment. Local implementation is recorded in [IMPLEMENTATION.md](IMPLEMENTATION.md). Prepared 5 November 2026, Asia/Singapore.

Repository inspected: https://github.com/cs301-itsa/project-2026-27T1-g4-t1

Baseline: main commit f42603eff66d6e90abfd79039975f6627d9cba13, including the channels merge. Task branch: feat/transcribe-aws-2026-11-05.

The original plan below records the inspected baseline and rollout contract. Local implementation now exists on the task branch; it is not merged or deployed. The account/region, standard jobs list, audio-bucket listing, function list, audio-queue existence/start settings and completion-rule target settings were observed; deployed image digests, installed migrations, service quotas and actual provider behavior remain unverified. Keep local checks and cloud acceptance separate.

Read this file first, then [the exact code change map](CODE-CHANGE-MAP.md), [the console runbook](CONSOLE-RUNBOOK.md) and [verification and rollback](VERIFICATION.md).

## 1. Scope and completion criteria

Deliver asynchronous batch transcription for browser recordings/uploads and already accepted email audio. Keep the existing Feature 4 transcript/review API, current owner/version guards, original evidence and explicit human summary/task approval.

The release implements the two existing audio functions, their start/completion queues and their two existing repair schedules. It adds no Lambda, bucket, queue, API or schedule to the fixed allocation. A backward-compatible selection alias named transcribe will select only the two audio functions.

Textract, document-worker implementation, Bedrock summaries, reminders, notification delivery, staff authentication changes and redesign of shared domain modules are outside this increment. Existing document classification and channel reception stay intact. Audio completion does not enqueue AI automatically.

Done means a signed-in owning Agent can upload or record synthetic audio, obtain a retained original, see durable pending/completed/failed state, replay the exact original with provider timing when valid, inspect real recognized text and separately approve a manual summary. Existing accepted email audio follows the same processing path. Duplicate, stale, missing-event and uncertain-provider-start cases have evidence.

## 2. Actual source baseline

| Area | What the inspected code does | Required increment |
|---|---|---|
| audio_start.py / audio_result.py | Both call the disabled-handler helper | Implement these two entry points only |
| aws/providers.py TranscribeAudio | Stable job and output names, exact processing-version preflight, bounded JSON reads; default en-SG; no timing segments | Supported explicit language, persisted request identity, response binding and native timing mapping |
| features.py audio_upload | Calls storage.register_upload | Cloud-only delegation; preserve the local branch |
| storage.py | Browser byte PUT writes to local files; S3 original access returns 409 | Add an audio-only cloud registration/finalization/access path |
| channels.py CloudAttachmentStore | Stores audio/<UUID>, exact VersionId/digest, source and PENDING AUDIO job | Consume that existing accepted shape without changing email parsing |
| publisher.py | Maps AUDIT and IMPORT only; claim filters outbox status but not job readiness | Add AUDIO and an AUDIO-only readiness condition |
| Lambda image | Python 3.12 arm64; no ffmpeg or Whisper | Add a bounded native decoder; keep speech recognition in Transcribe |
| tofu/providers.tofu | Defines the Transcribe EventBridge rule, completion target and target-failure path | Reuse; verify in the account |
| workloads selection | documents-audio selects both audio and document functions | Add transcribe alias without changing existing slice meanings |
| event sources | One global enable flag | Add default-empty per-queue overrides for isolated activation |
| frontend | Existing signed-header PUT support; assumes local acceptance; original playback fetches a URL without custom headers | Add S3 transfer/finalization inside the HTTP client; issue browser-compatible audio read URLs |
| release | One shared image digest updates every selected function | Retain this behavior and explicitly regression-test its impact |

Limited live observation on 5 November confirmed account 426909276917 in Singapore, zero standard transcription jobs, the existing B06 audio bucket with zero listed objects, ten CRM functions including both channel adapters but neither audio worker, and both audio queues with matching DLQs. The start queue already has 12-minute visibility/four-day retention; the enabled default-bus completion rule already targets audio-result-q with matched-event input, five retries, one-hour age and target-failure DLQ. This supersedes an eight-function assumption for this plan only; it does not establish channel/provider workflow acceptance or the full foundation inventory.

The channels handoff is authoritative for accepted attachment shape: [DOCUMENTS-AUDIO-HANDOFF.md](../aws-channels/DOCUMENTS-AUDIO-HANDOFF.md). Older README/status narratives can predate the current source; they are not evidence of live deployment.

## 3. Selected design

    Browser register -> signed PUT to B06 audio/<evidence UUID>
      -> authenticated complete -> exact-version byte verification
      -> source + accepted evidence + AUDIO job/outbox ready

    Existing accepted email audio -> existing AUDIO job/outbox

    Publisher -> audio-q -> audio-start
      -> verify original -> bounded decode to PCM WAV
      -> immutable processing/<original SHA-256>/<job UUID>.wav
      -> persist stable provider request -> StartTranscriptionJob -> exit

    Transcribe -> existing default-bus completion rule -> audio-result-q
      -> audio-result -> GetTranscriptionJob + registered output version
      -> conditional source/job/execution-result commit -> independent audit

    Existing start/result repair schedules -> same bounded service routines

Decisions:

1. Region stays ap-southeast-1. Project/environment remain g4t1-crm/prod unless reviewed account outputs prove otherwise.
2. Default language is en-GB, with en-US also allowed. Region and recognition language are separate settings. Remove en-SG from the cloud allowlist. Evaluate both supported choices using representative synthetic Singapore recordings before selecting the release value.
3. Use ordinary batch StartTranscriptionJob, not streaming or Call Analytics. Speaker labels, custom models, alternatives, subtitles and automatic language identification stay off in the first release.
4. Preserve 20 MiB uploaded-original and 600-second measured-duration limits. Decode a maximum 601 seconds to mono PCM16 16 kHz WAV with a 45-second process limit. Reject audio longer than 600 seconds rather than silently trimming it. A decoded 601-second WAV is below 20 MiB.
5. Retain original and normalized processing hashes separately. The processing key is named using the original hash for existing adapter compatibility; its own checksum verifies the converted bytes.
6. Add one dedicated cloud provider-job table and indexes through additive migration 0004. Do not edit migrations 0001-0003 or reuse public job.result for internal provider metadata.
7. Keep private provider states separate from public job statuses. While Transcribe runs, public job status remains RUNNING; source transcriptionStatus remains PENDING.
8. Start with two concurrent SQS invocations per audio worker, and a separate database admission limit of two outstanding provider jobs. Lambda concurrency alone does not limit asynchronous Transcribe jobs.
9. Apply schema before new code, backend before SPA, consumers before AUDIO publication, and publication before browser intake. Preserve all currently deployed slices and settings.
10. Keep local Compose/Whisper/Tesseract behavior and document upload contracts unchanged. Extend the existing interfaces with optional fields or cloud-only branches.

## 4. Durable state, retries and source fencing

| Private provider state | Meaning | Next action |
|---|---|---|
| PREPARING | Short leased attempt verifying/normalizing the original | Reclaim only after the lease expires |
| STARTING | Stable name, full request settings and processing version committed before provider call | Start once or reconcile that same name |
| START_UNKNOWN | Start response/commit acknowledgement was lost | Get the same job; no fresh randomized job name |
| WAITING_PROVIDER | Provider accepted/running | Completion event or result repair |
| COLLECTING | Short leased result collection | Read only the registered output |
| COMPLETED | Result/source/job committed together | Acknowledge duplicates |
| FAILED | Definite invalid media/provider failure or explicit output-limit failure | Visible error; retain original |
| SUPPRESSED | Current owner/source/client fence no longer matches | No source mutation; retain safe outcome |

If ownership/source becomes stale while a provider job is still active, set the private enrollment_suppressed flag and keep reconciling its provider state. Do not release its admission slot by marking SUPPRESSED until the provider is definitely terminal or definitely never started.

Persist the provider binding before making any provider start call. The binding includes owner at acceptance, client/source/evidence versions, original bucket/key/version/hash, normalized key/version/hash, language, format, exact output key and stable job name.

Do not hold SQL transactions open during S3 reads, decoding or provider calls. Each claim/final commit uses a conditional lease generation. A stale invocation cannot update a row after its lease was replaced.

An event can arrive before the start receipt is saved: the precommitted job-name binding lets result handling reconcile it. Duplicate completion after a lost final SQL acknowledgement reads the execution result and does no further source update.

Transient provider or storage errors remain retryable with the same identity. Definite invalid input is saved as a safe terminal failure and acknowledged. Unknown jobs and malformed queue/event envelopes fail the delivery and reach the existing consumer DLQ after the queue redrive threshold. Failed writes whose outcome is uncertain require a fresh read before any retry.

No retries create approved interactions, tasks, a new upload registration or a new provider job identity.

## 5. Ordered implementation stages

| Stage | Work | Required exit evidence |
|---|---|---|
| A | Add migration/provider repository and fake-provider tests | Idempotency, row locks/lease fencing, indexed bounded recovery, no SDK network |
| B | Add audio-only S3 registration/completion/access and frontend transport | Lost PUT/finalize acknowledgement recovery; local and document uploads unchanged |
| C | Add bounded decoder and immutable processing writer | Native arm64 fixture decode; no downloaded model; checksum and overwrite denial |
| D | Implement audio-start and provider-name reconciliation | One job despite duplicate sends, timeout or ConflictException |
| E | Implement audio-result and timing parser | Same original/source binding; valid timing and explicit timing-unavailable fallback |
| F | Add AUDIO publisher mapping, selection alias, isolated controls and infra tests | Existing slices/flags retain semantics; transcribe creates only two audio functions |
| G | Run affected tests, broader shared-image regressions and inspect rendered audio flow | Actual test results recorded; no claim based on mocks alone |
| H | Reviewed schema/image/workload/SPA release, audio consumers disabled | Existing workflows still pass; no accidental backlog processing |
| I | Enable one controlled test, then recovery/publication/intake in order | Real S3/KMS/Transcribe/EventBridge/SQS/SQL/UI receipt |

Implement A-F in small commits. Keep each behavior change with its tests. Recheck current origin/main before integration; resolve actual new teammate changes rather than overwriting them.

## 6. Rollout settings and boundaries

Existing settings to preserve: account/domain/state configuration, active slices, image digests, inbound_email_enabled, enabled job kinds, existing trigger states, schedule overrides, security scopes, Aurora settings, all SES/WhatsApp configuration and DNS.

Proposed additive workloads variables:

| Variable | Default | Release use |
|---|---|---|
| transcribe_language_code | en-GB | en-GB or en-US |
| transcribe_intake_enabled | false | True only after workers and acceptance pass |
| transcribe_max_inflight | 2 | DB admission limit, not a provider quota claim |
| event_source_state_overrides | empty map | audio-q/audio-result-q false initially, then true |

Preserve existing schedule_state_overrides, then explicitly add audio-start-repair/audio-result-repair false initially. Do not set the global schedules flag to true to activate only audio.

Add transcribe to the existing deployed slice set. Example ONLY when all three named baseline slices are actually deployed:

    enabled_slices = ["core-audit", "imports", "channels", "transcribe"]

Keep enabled_job_kinds at the current value during deployment. Only after both consumers are verified, add AUDIO while retaining AUDIT/IMPORT and any other reviewed current entries.

The alias documents-audio keeps its original selection semantics. It remains unsuitable for this isolated release while document handlers are stubs.

## 7. Costs, data and release blockers

Reprice actual Singapore Transcribe minutes, normalization Lambda duration, retries, S3 versions, Data API calls, logs and repair scans. The project total budget is USD400; do not deduct credits or Free Tier. No new cost estimate was executed.

Original audio and recognized text remain private, synthetic-only assets. Raw voice is identifying. Record safe job IDs, versions, hashes, timing and counts; do not log recordings, transcripts, authorization headers, full signed URLs or raw provider errors.

The first release leaves retention/lifecycle durations unchanged. Processing/transcript objects are not automatically deleted by turning the feature off. Authorized project cleanup must account for all versions, logs and provider job metadata.

Resolve before a real apply:

- Verify actual account, live slices, original trigger/schedule state and all current image digests. Source merge does not prove deployment.
- Verify migration 0003 and apply 0004 through the approved runner; prove deployment DDL permissions separately from runtime permissions.
- Verify Lambda and Transcribe quotas, KMS access, conditional-write enforcement and available budget.
- Record the FFmpeg source archive checksum/signature and resulting arm64 binary/image digest during implementation. No archive or binary was downloaded or built for this plan.
- Inspect aged accepted email audio before adding AUDIO; publication will release the existing PENDING backlog. Suppress stale owners/clients rather than silently transferring authority.
- Ensure a genuine workload plan was produced. The current deploy script can exit successfully after foundation when no image exists, without a workloads plan.
- Establish independent teammate review and authorized deployment operator. No PR, push, merge or apply occurs as part of preparing this plan.

## 8. Primary references checked for this design

- [Supported Transcribe languages](https://docs.aws.amazon.com/transcribe/latest/dg/supported-languages.html)
- [StartTranscriptionJob](https://docs.aws.amazon.com/transcribe/latest/APIReference/API_StartTranscriptionJob.html)
- [GetTranscriptionJob](https://docs.aws.amazon.com/transcribe/latest/APIReference/API_GetTranscriptionJob.html)
- [Input/output and timing schema](https://docs.aws.amazon.com/transcribe/latest/dg/how-input.html)
- [Transcribe completion events](https://docs.aws.amazon.com/transcribe/latest/dg/monitoring-events.html)
- [SQS/Lambda configuration](https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-configure.html)
- [Conditional-write policy enforcement](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes-enforce.html)
- [Transcribe access policies](https://docs.aws.amazon.com/transcribe/latest/dg/security_iam_id-based-policy-examples.html)
- [Data API row/result limits](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/data-api.troubleshooting.html)
- [Lambda container requirements](https://docs.aws.amazon.com/lambda/latest/dg/images-create.html)
- [FFmpeg source releases](https://ffmpeg.org/download.html)
