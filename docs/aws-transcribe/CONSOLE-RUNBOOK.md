# Transcribe AWS Console runbook

Current activation follow-up: [applied activation, confirmed CSP transfer blocker, publisher preservation and exact correction steps](ACTIVATION-2026-11-05.md). Apply #39 enabled the six audio settings; the subsequent canary exposed a CSP hostname mismatch. The operator saved its exact-host correction; registration, S3 acceptance, transcript delivery and original playback then succeeded for the short synthetic WAV. Matching IaC reconciliation remains pending. Earlier planning observations below retain their dates.

PROPOSED operating instructions, 5 November 2026. Configuration steps have not been performed. Names below are derived from the inspected manifest and the repository's account/domain configuration. Browser observation confirmed account/region, zero listed standard jobs, the initial create-job form, the empty audio bucket, ten CRM functions without audio workers, audio queues/start settings and the completion rule/target; it did not verify every named resource. Verify existing resources before changing anything.

Use this after the implementation and checks in [PLAN.md](PLAN.md). Console labels follow current AWS documentation; small label differences can occur. Stop on a mismatched resource/account instead of creating a second resource.

## 1. Ownership and method

Release setting: leave repository Actions variable `TRANSCRIBE_ROLLOUT` unset (or `staged`) for the first deployment. `scripts/deploy.sh` selects a checked-in overlay after the private tfvars, preserving the observed active audit/import/channel dispatch while keeping audio off. It requires `core-audit,imports,channels,transcribe`. After staged verification, set repository Settings → Secrets and variables → Actions → Variables → `TRANSCRIBE_ROLLOUT` to `active`, review a new plan, and apply that activation with the SPA release. The active overlay enables AUDIO publication/intake, both audio mappings and both repair schedules; lifecycle repair stays disabled. Reverting the variable to `staged` and applying stops all audio consumers, so follow the ordered drain/rollback procedure before doing that while provider jobs remain outstanding.

The repository already defines S3, KMS, IAM roles, queues, the completion rule and repair schedules through OpenTofu. Use the reviewed deployment to create/update them. The console paths below identify exact settings to inspect and, where separately authorized, edit for staged activation.

Do not click Create bucket, Create queue, Create rule or Create function when the listed resource already exists or is meant to be created by the approved stack. Manual changes to managed settings must be mirrored in the desired OpenTofu variables/code, recorded and reconciled by the next reviewed plan.

Code is delivered as a container image. The Lambda console code editor cannot implement these Python handlers. Do not copy Python into a console test-event field.

For browser-guided operation, the user signs in and completes MFA directly. Inspect the visible console; no assistant AWS CLI credentials, CloudShell session, access key, secret retrieval or raw session export is required. Use the existing GitHub Actions release path through the browser when its OIDC/environments/roles are verified; the Bash commands later in this runbook are an alternative for an already authorized operator, not a requirement to grant the assistant CLI access.

## 2. Account and names

1. Sign in using your own existing team identity and approved deployment role.
2. Open the account menu at the top right. Confirm account 426909276917.
3. In the region selector, choose Asia Pacific (Singapore), ap-southeast-1.
4. Record the operator, Singapore timestamp, current code commit and existing release/image identities. Record identifiers/settings only; do not export state files or secret values.

Expected names:

| Resource | Expected value |
|---|---|
| Audio/original+processing bucket | g4t1-crm-prod-audio-426909276917 |
| Transcript output bucket | g4t1-crm-prod-transcript-426909276917 |
| Bucket KMS alias | alias/g4t1-crm-prod-buckets |
| Start function and role | g4t1-crm-prod-audio-start |
| Result function and role | g4t1-crm-prod-audio-result |
| Start queue | g4t1-crm-prod-audio-q |
| Completion queue | g4t1-crm-prod-audio-result-q |
| Consumer DLQs | g4t1-crm-prod-dlq-audio-q; g4t1-crm-prod-dlq-audio-result-q |
| EventBridge completion rule | g4t1-crm-prod-transcribe-completion |
| EventBridge delivery-failure queue | g4t1-crm-prod-target-failure |
| Repair schedules | g4t1-crm-prod-audio-start-repair; g4t1-crm-prod-audio-result-repair |
| Scheduler delivery-failure queue | g4t1-crm-prod-schedule-failure |
| ECR repository | g4t1-crm-prod |

## 3. Preflight existing services and quota

- Open Lambda -> Functions (Event Functions in some current documentation). Record existing function names, architectures, image digests and trigger states. In Configuration -> Triggers, note enabled mappings. Preserve core/audit, imports and any actually deployed channels functions.
- Open EventBridge -> Scheduler -> Schedules. Record existing schedule states, especially lifecycle-repair, import-fetch, outbox-publish and audit-repair. Do not enable every schedule.
- Open Service Quotas -> AWS services -> Amazon Transcribe. Search for concurrent transcription jobs and Start/Get request-rate quotas in Singapore. Record applied values. The proposed two-job admission limit must fit them; quota-increase requests are separate operator actions.
- Open Service Quotas -> AWS services -> AWS Lambda. Check account concurrency before reserving any executions. The initial plan leaves reservations unset.
- Open Billing and Cost Management -> Budgets. Inspect the existing project budget and incurred spend. A monthly alert does not enforce the USD400 project total.

No SQL queries or secret retrieval are necessary for these configuration inspections. Installed migration verification belongs to the approved migration runner.

## 4. S3 and KMS

Open S3 -> General purpose buckets -> g4t1-crm-prod-audio-426909276917.

1. Properties -> Bucket Versioning -> confirm Enabled.
2. Properties -> Default encryption -> confirm SSE-KMS and the project key.
3. Permissions -> Block public access -> confirm all four blocks on.
4. Permissions -> Object Ownership -> confirm Bucket owner enforced.
5. Permissions -> Cross-origin resource sharing (CORS) -> inspect the rule below.
6. Permissions -> Bucket policy -> confirm TLS-only access, processing/ writer restriction and the proposed conditional-create/no-runtime-delete rules from the reviewed infrastructure.
7. Properties -> Event notifications -> add none. The app's accepted job/outbox is the trigger.

Expected audio CORS, already defined by the bucket module:

    [
      {
        "AllowedOrigins": ["https://itsag1t7.com"],
        "AllowedMethods": ["GET", "HEAD", "PUT"],
        "AllowedHeaders": ["*"],
        "ExposeHeaders": ["ETag", "x-amz-version-id"],
        "MaxAgeSeconds": 600
      }
    ]

If an authorized correction is necessary: Permissions -> CORS -> Edit -> enter the reviewed JSON -> Save changes, then mirror it in OpenTofu. Do not add "*" as an origin or expose a bucket publicly to solve a browser error.

Inspect the transcript bucket through the same Properties and Permissions pages: versioning Enabled, SSE-KMS project key, public access blocked, owner enforced. It needs no browser upload CORS and no new event notification.

Open KMS -> Customer managed keys -> select alias/g4t1-crm-prod-buckets -> Key policy and Key users. Verify the reviewed runtime roles can use the key as required. Do not copy key material or create another key. The code uses the actual key ARN, not an invented UUID.

Processing input must be create-only even for audio-start. A versioned bucket alone is not that guarantee. Test overwrite denial with synthetic input through the authorized test harness before enabling production intake.

## 5. Queue settings

Open SQS -> Queues -> select each audio work queue.

| Setting | audio-q | audio-result-q |
|---|---|---|
| Type | Standard | Standard |
| Visibility timeout | 12 minutes / 720 seconds | 12 minutes / 720 seconds |
| Message retention | 4 days / 345600 seconds | 4 days / 345600 seconds |
| Encryption | Existing SSE-SQS | Existing SSE-SQS |
| Dead-letter queue | matching dlq-audio-q | matching dlq-audio-result-q |
| Maximum receives | 5 | 5 |

On the observed console, expand More in Details to read visibility, retention, delay and receive-wait settings. The top Edit link exposes editable values. Dead-letter queue -> Edit exposes the matching DLQ and maximum receives. Encryption is inspected in the Encryption section; preserve the existing mode. Save only reviewed corrections.

Observed start queue values on 5 November: Standard, SSE-SQS, DLQ Enabled, visibility 12 Minutes, retention 4 Days, delay 0 Seconds, receive wait 0 Seconds, maximum message size 256 KiB, zero available/in-flight/delayed messages. These settings already match this plan; no edit is required. Its Queue policies tab has no queue resource policy, which alone does not prevent same-account identity-policy access. The completion queue needs its separate EventBridge source policy and was not verified by inspecting the start queue.

For each consumer DLQ verify 14-day retention. Redrive allow policy must allow only its matching source queue.

Completion queue -> Access policy: retain the narrowly scoped events.amazonaws.com SendMessage grant from the project transcribe-completion rule. Do not grant everyone SendMessage or use an SNS subscription for Transcribe.

Do not purge existing queues. Polling messages in the console can change visibility/receive counts; use Monitoring for routine checks. Use Start DLQ redrive only after investigating the failure and confirming current source/owner and idempotency.

## 6. Existing EventBridge completion route

Open Amazon EventBridge -> Rules -> Event bus default -> g4t1-crm-prod-transcribe-completion.

Observed on 5 November: this rule exists and is Enabled on default; it matches Transcribe COMPLETED/FAILED. Its target is the existing audio-result-q, input Matched event, retries 5, maximum age 1h, DLQ target-failure. These target settings need no change. Consumer deployment, completion-queue policy and actual event delivery remain separate checks.

Inspect Event pattern and Targets. The implementation should update only this existing Transcribe rule with the following project-job filter:

    {
      "source": ["aws.transcribe"],
      "detail-type": ["Transcribe Job State Change"],
      "detail": {
        "TranscriptionJobStatus": ["COMPLETED", "FAILED"],
        "TranscriptionJobName": [{"prefix": "crm-"}]
      }
    }

The crm- prefix excludes separately named manual/provider experiments; the consumer still validates the exact persisted job name.

Target settings:

- Target type: AWS service.
- Service: SQS queue.
- Queue: g4t1-crm-prod-audio-result-q.
- Target input: matched event / full event. No constant body or input transformer.
- Retry attempts: 5.
- Maximum event age: 1 hour / 3600 seconds.
- Dead-letter queue: g4t1-crm-prod-target-failure.
- Rule state: Enabled once its existing target policy is verified.

If authorized to correct an existing rule: choose Edit -> keep event bus default and event-pattern rule type -> edit JSON -> Next -> edit the existing SQS target and retry/DLQ settings -> Next through tags -> Update rule. Use the existing scoped SQS resource policy; do not accept an unnecessary broad new IAM role.

Do not alter the SES feedback rule or Textract SNS route. This rule existing/enabled does not establish that an audio worker is deployed.

## 7. Apply code through the approved release

After implementation is reviewed and committed, use the existing release path. The operator must supply the full actual slice set, plus transcribe. With core-audit/imports/channels confirmed deployed, the intended commands are:

    scripts/deploy.sh plan --slices core-audit,imports,channels,transcribe
    scripts/deploy.sh apply --slices core-audit,imports,channels,transcribe --spa

These commands only work AFTER the proposed alias/code changes exist. They are Bash commands for the established operator environment, not PowerShell syntax to paste into a console field. Apply requires explicit authorization and its existing typed confirmations.

GitHub path after the team's CD fix is reviewed: open a pull request into main. Its Deploy plan and plan-gate must pass against the latest main and the complete slice list in deploy/slices.txt. A merge into main automatically applies the fresh plan and releases the SPA when frontend/ changed and its existing Cognito build variables are configured. Opening or updating the pull request does not apply infrastructure. For a manual preview, Actions -> Deploy -> Run workflow -> select the feature branch -> mode plan; leave slices blank to use deploy/slices.txt. Do not merge or dispatch apply while the team deployment hold is active. Do not weaken OIDC/branch restrictions. The default rollout is staged, so audio is still disabled after this first apply; activation is a separate reviewed operation.

The current script applies foundation, then migrations, then builds/releases the image and workloads, then SPA. Review every saved plan. Reject removal/replacement of unrelated functions, queues, database, buckets, DNS, SES configuration or existing active slice. Reject an unexpected change in an existing trigger/schedule state.

All selected functions currently share one image digest, so a backend change also rolls their code. This plan does not claim isolation of image rollout. Run the shared-function regressions and verify those functions immediately after release.

## 8. Verify the two Lambda functions

Open Lambda -> Functions -> each named audio function after the approved apply.

Code -> Image properties:

- Repository: 426909276917.dkr.ecr.ap-southeast-1.amazonaws.com/g4t1-crm-prod.
- Image: approved immutable digest. Record it; do not select an unreviewed latest tag.
- Architecture: arm64.
- Image configuration command: app.lambda_handlers.audio_start.handler or app.lambda_handlers.audio_result.handler.

Configuration -> General configuration -> Edit, if a reviewed correction is required:

| Value | audio-start | audio-result |
|---|---|---|
| Timeout | 2 minutes / 120 seconds | 2 minutes / 120 seconds |
| Memory | 1024 MiB | 512 MiB |
| Ephemeral storage | 512 MiB | 512 MiB |
| VPC | Existing no-VPC Data API deployment | Same |

Configuration -> Environment variables -> verify generated values:

- Both: APP_ENV=aws, AWS_ADAPTERS_ENABLED=1, existing AURORA_CLUSTER_ARN/AURORA_SECRET_ARN/AURORA_DATABASE, AWS_KMS_KEY_ARN.
- Start: AWS_BUCKET_AUDIO=<audio bucket>, AWS_BUCKET_TRANSCRIPT=<transcript bucket>, AWS_QUEUE_URL_AUDIO_Q=<existing start queue URL>, TRANSCRIBE_LANGUAGE_CODE=en-GB, TRANSCRIBE_MAX_INFLIGHT=2.
- Result: AWS_BUCKET_TRANSCRIPT=<transcript bucket>, AWS_QUEUE_URL_AUDIO_RESULT_Q=<existing completion queue URL>.
- Core: the generated audio bucket/key settings and TRANSCRIBE_INTAKE_ENABLED=0 initially.
- Publisher: existing queue settings; ENABLED_JOB_KINDS retains its old entries and excludes AUDIO initially.

For authorized edits choose Edit -> update only the reviewed key -> Save. Do not add AWS_REGION, AWS_DEFAULT_REGION, AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, passwords, signed URLs or local-only adapter variables.

Configuration -> Permissions -> Execution role link -> IAM Permissions: inspect the generated function policy. Verify exact AUDIO queue, project bucket prefixes/key, Data API and Transcribe permissions from CODE-CHANGE-MAP.md. Core must have no Transcribe permission. Do not attach AdministratorAccess/AmazonS3FullAccess/AmazonTranscribeFullAccess to fix a denial.

Configuration -> Concurrency: no provisioned concurrency; no new reservation until quota review. Queue maximum concurrency below is a separate setting.

## 9. Audio queue triggers: create disabled, then activate selectively

Configuration -> Triggers -> inspect the mapping created by OpenTofu. Start must have audio-q only; Result must have audio-result-q only.

Expected mapping: batch size 1, batching window 0, Report batch item failures on, maximum concurrency 2, provisioned polling off, initially disabled. No event filter is needed at the Lambda mapping layer; wrong-schema messages must not be silently deleted.

If a mapping is missing, fix the reviewed workloads plan. Do not use Add trigger to make a duplicate managed mapping.

For authorized staged activation: select the existing mapping -> Edit -> Enable trigger -> Save. Enable result mapping first, then start mapping; the publisher still excludes AUDIO. Mirror both states in event_source_state_overrides.

Console variants expose maximum concurrency under Additional settings. The API field is ScalingConfig.MaximumConcurrency=2. Partial batch failures is FunctionResponseTypes=["ReportBatchItemFailures"]. If the UI does not expose the field, have the reviewed IaC apply set it instead of guessing.

## 10. Recovery schedules

Open EventBridge -> Scheduler -> Schedules -> default schedule group -> each named audio repair schedule -> Edit.

Expected:

- Recurring schedule, rate(15 minutes).
- Time zone Asia/Singapore.
- Flexible time window Off.
- Target AWS Lambda Invoke: the matching audio-start or audio-result function.
- Input exactly {"mode":"REPAIR_START"} or {"mode":"REPAIR_RESULT"}.
- Existing g4t1-crm-prod-scheduler execution role.
- Retry attempts 2; maximum event age 1 hour.
- DLQ g4t1-crm-prod-schedule-failure.
- Initially Disabled. After recovery tests, enable these two schedules only.

Use the existing schedule_state_overrides to persist the approved states. Preserve lifecycle-repair and every non-audio schedule. Do not add a new per-recording timer.

## 11. Controlled acceptance and final activation

Observed initial form labels on 5 November: Specify job details -> Job settings -> Name; Language settings -> Specific language; Language initially English, US (en-US); Model type -> General model; Input data -> Input file location on S3 -> S3 URI / Browse S3; Output data -> Customer specified S3 bucket; Encryption; SRT/VTT; Next. Opening this form creates no job. The prominent Get started page's Create a transcript link opens real-time transcription; use standard Transcription jobs -> Create job for this batch workflow.

1. With publisher AUDIO and browser intake still off, inspect the pending accepted-email backlog through an authorized bounded operational query/tool, not raw customer exports.
2. Test the handlers with one registered synthetic canary job through the isolated acceptance harness. Use Lambda Test only with the exact SQS envelope supplied by that harness; an arbitrary hand-written job name is correctly refused.
3. Verify a single provider job under Amazon Transcribe -> Transcription jobs. Open its Job details and confirm input/output location, language, status and KMS setting. Inspect output JSON in the private transcript bucket.
4. Enable the two tested repair schedules and confirm no unrelated schedule changed.
5. In desired workloads settings, add AUDIO to enabled_job_kinds while preserving current entries. Apply through the approved path. Publisher will release the existing eligible accepted-email backlog.
6. Set transcribe_intake_enabled=true through the approved configuration release. Deploy the matching SPA after backend support exists.
7. In the CRM as the owning Agent: My Clients -> client -> Interactions -> Capture client interaction -> Upload audio or Record audio -> Upload and transcribe. Verify pending -> completed, real text, audio playback/seeking, manual summary and separate approval.
8. Exercise wrong-owner, stale source, failed media, duplicate delivery and missed-event recovery cases in VERIFICATION.md.

Optional provider-only smoke, separate from application acceptance: Amazon Transcribe -> Transcription jobs -> Create job -> name manual-transcribe-smoke-<timestamp> -> specific language English British/en-GB -> choose a short synthetic WAV already in B06 audio/manual-smoke/ -> own output bucket B07 with transcripts/manual-smoke/<timestamp>.json -> project KMS encryption -> Next -> optional recognition features off -> Create job. Use only the operator's existing approved access; do not grant extra rights merely for this experiment. The manual name does not match the proposed crm- rule filter. This verifies that operator's provider access, not worker IAM or CRM processing.

No console Create job action is required for normal app use: audio-start submits the job.

## 12. Monitoring, stop and record

CloudWatch -> Log groups -> /aws/lambda/g4t1-crm-prod-audio-start and audio-result: verify retention 14 days, safe structured status/error counts, no source text/URLs. Lambda Monitor -> Metrics shows Errors, Throttles and Duration. SQS Monitoring shows depth and oldest-message age; inspect both consumer DLQs and target/schedule failure queues.

CloudWatch -> Alarms -> All alarms -> inspect the existing audio DLQ not-empty alarms. Their current code threshold is >=1 visible message, Maximum over 300 seconds, one evaluation, missing data notBreaching, action project alerts topic. SNS -> Topics -> project alerts -> Subscriptions must show Confirmed. Do not change all alarm thresholds during this feature release.

If acceptance fails, follow the ordered pause/rollback in VERIFICATION.md. Do not delete sources, purge queues, disable unrelated producers or destroy resources.

After any authorized cloud change session, record timestamp/timezone, operator/authorization, account/region, commit/image, exact before/after settings, partial/failed/applied state, real checks, cost/security/retention impact, rollback and next owner in the feature verification record and maintained migration notes. No credentials, raw console exports or customer data.

## Official console references

- [Batch-job console workflow](https://docs.aws.amazon.com/transcribe/latest/dg/getting-started-console.html)
- [SQS trigger console workflow](https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-configure.html)
- [SQS partial batch responses](https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-errorhandling.html)
- [Transcribe completion event fields](https://docs.aws.amazon.com/transcribe/latest/dg/monitoring-events.html)
- [EventBridge target access](https://docs.aws.amazon.com/eventbridge/latest/userguide/eb-use-resource-based.html)
