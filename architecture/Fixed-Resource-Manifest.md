# Fixed main-resource implementation baseline

Confirmed design baseline for **one AWS project environment**: **21 Lambda deployments, 11 physical S3 buckets, 29 SQS queues, 1 Aurora cluster with 2 instances, and 2 API Gateway APIs**. These are planned resources; no application/IaC has been built or deployed. A second environment would need a separate allocation and estimate.

This manifest supersedes the earlier open bucket/recovery-owner wording. It counts deployment resources, not ordinary Python methods, per-request execution environments, internal AWS fleet capacity or a completed least-privilege policy inventory.

## Lambda deployments

| # | Diagram ID | Function | Operations / responsibility |
|---|---|---|---|
| 1 | core | ONE Core API Lambda · Python deployment | ONE Python deployment: HTTP entry and controlled Scheduler LIFECYCLE_REPAIR entry. HTTP dispatch always runs current staff authorization. Scheduled mode calls bounded UsersModule.repairLifecycle(); no extra Lambda. All ordinary module cards below belong to this function. |
| 2 | publisher | ONE Publisher Lambda | Claim committed outbox IDs + leases → SendMessage → mark PUBLISHED. Six destination purposes, separate paths. Crash duplicates handled by consumers. Audit-only minute claim; business wakes prompt. PUBLISHED ≠ delivered. |
| 3 | capture | ONE Audit Capture / Reconciler | After actual outcome; independent audit transaction. Resolve only retained facts → allowlist PII → append audit_outbox. Same function runs bounded retained-source anti-join repair. Read/auth loss before durable acceptance remains D03. Does not reverse a successful business operation. |
| 4 | manifest | Manifest Lambda | SourceExportModule. Metadata/hash/schema/version + scoped URL. No CRM SQL permission. |
| 5 | fetch | F3 Fetch / repair | Register run; SigV4 manifest request. GET exact version, hash/size check. Copy verified bytes; quarantine failure. |
| 6 | processor | Import Processor | One queue invocation processes a bounded batch. In-process stages below; no full-file wait. |
| 7 | email-adapter | Email Adapter | ChannelAdapterModule. Parse MIME / sender alias / schema / dedupe. Normalize interaction_source via DATA. |
| 8 | wa-adapter | Signed WhatsApp Adapter | ChannelAdapterModule. HMAC/time/replay/schema + server alias. Allowed media only; transport C11 open. |
| 9 | audio-start | ONE Transcribe Start Lambda | ONE Transcribe Start Lambda. Ordinary accepted-version read → verify → immutable processing input → save STARTING → start provider. Scheduled REPAIR_START reconciles unresolved starts using the same stable jobName/source. Provider runs after this invocation exits. |
| 10 | audio-result | Transcript Result | GetTranscriptionJob + exact registered output → current-source conditional SQL. COMPLETE normalized source or safe FAILED. Scheduled REPAIR_RESULT scans retained jobs and calls this same result routine. No extra Lambda; bounded work, no transcript bytes in the completion signal. |
| 11 | ai-worker | AI Worker | These connected plain-code steps belong to ONE AI Worker. Original media remains restricted; text masking is not audio anonymization. Synthetic fixtures only; detector coverage is tested, not guaranteed. |
| 12 | reminder-due | Due Reminder | Current due task → unique job intent. No per-task permanent Lambda/timer. |
| 13 | reminder-worker | Reminder Worker | Recheck owner/task/current due state. Unique in-app reminder_delivery. Completed/cancelled/stale tasks suppressed. |
| 14 | doc-start | Document Start | Accepted version HEAD → save STARTING → StartDocumentAnalysis with S3Object.Version → save receipt. Scheduled REPAIR_START reconciles saved token/job identity. Exact registered source; provider continues after invocation exits. |
| 15 | doc-result | Document Result | ONE Document Result Lambda: registered job → all result pages → complete/current barrier → ordinary reconciliation. Scheduled REPAIR_RESULT reuses these same methods. No extra Lambda; no automatic client revision. |
| 16 | due-sweep | ONE KYC DueSweep | Saved due dates → unique KYC intent. Expiry: deadline due, no actual response, HOLD=false, expected current version. CRM state only; no bank action. No late automatic revival; D09 gate. |
| 17 | kyc-worker | KYC Worker | Recheck current parent owner/state/version. Create unique IN-APP review task. Agent may separately initiate contact via CORE. No automatic client email / AI fraud worker. |
| 18 | notify-worker | ONE Notification Worker | Lease + current contact/notification state → SES SendEmail request → accepted messageId OR UNKNOWN/FAILED. Persist outcome before audit. Timeout may hide successful send; UNKNOWN does not blindly resend. SES feedback correlates stable attempt/tags; it is not an actual client response. Only the first qualifying contact anchors deadline; retries cannot extend it. |
| 19 | feedback-worker | SES Feedback Worker | Dedup + ordering guard / HOLD. Actual response recorded separately via CORE. First qualifying contact anchors deadline once. |
| 20 | auth-worker | AuthAudit | Allowlist provider events / dedupe checkpoint. Then independently invoke CAPTURE. Checkpoint is not audit delivery receipt. |
| 21 | audit-writer | ONE Audit Writer | DATA load persisted event / receipt. Conditional protected PUT; verify digest/version. Record exact audit_delivery after acceptance. |

Core is one Python function containing the client, application, onboarding, identity and related HTTP modules. Ordinary CRUD operations do not create additional Lambda deployments. The worker functions have separate event sources and permissions. AWS scales concurrent execution environments of the same function: [Lambda concurrency documentation](https://docs.aws.amazon.com/lambda/latest/dg/lambda-concurrency.html).

## Physical S3 buckets

| Diagram ID | Physical bucket | Purpose |
|---|---|---|
| spa | B01 · SPA origin bucket | Compiled HTML / JS / CSS only. Deployment uploads here. CloudFront OAC reads the SAME store. |
| source-s3 | B02 · Mock-source fixtures bucket | Private versioned mock transactions. Exact fixture object/version. |
| raw | B03 · Verified raw imports bucket | Verified version + registered run. Not the SPA origin or source store. |
| quarantine | B04 · Import quarantine bucket | Corrupt/invalid source retained separately. Failed run / reason-coded rows in DATA. Never publish unverified bytes for import. |
| mime | B05 · Raw email bucket | Bucket SSE-KMS; receipt KmsKeyArn UNSET. Ordinary authorized MIME GetObject. Formal attachment → gated F5 reuse C11. |
| audio | B06 · Original audio + processing bucket | Encrypted private audio purpose, SAME existing store. audio/ = accepted original; processing/ = verified immutable job input. Browser/adapters cannot write processing/. Provider reads processing/ only. Raw voice remains identifying; text masking does not anonymize audio. |
| transcript | B07 · Transcripts bucket | Separate physical bucket B07. Provider PUT transcript output; result worker GET exact registered output/version. Private, encrypted, versioned; current-source access. |
| evidence | B08 · Original documents bucket | One bound registered exact version. PDF/TIFF/JPEG/PNG only; preserve source. Browser access through scoped URL. |
| trail-s3 | B09 · CloudTrail files bucket | Retained exact source for bounded replay. Not protected business audit sink. |
| audit-s3 | B10 · Protected audit bucket | Stable event key + exact version/digest. Governance Object Lock; restricted bypass. CORE bounded privileged query accesses it. |
| artifacts | B11 · Build artifacts bucket | Separate physical bucket B11 for pipeline packages/build outputs. Not the deployed SPA origin B01. Selected for the diagram's AWS pipeline path; release tooling approval remains separate. |

B01 is the deployed website origin; browsers receive it through CloudFront/OAC. B11 contains pipeline build artifacts. They are separate buckets. B06 uses original-upload `audio/` and immutable processing `processing/` prefixes in the same bucket; processing must be excluded from upload triggers. B07 is a separate transcript bucket. Regional S3 services remain outside the customer VPC subnets.

## SQS: 29 physical queues

13 normal work queues + 13 matching consumer dead-letter queues + 3 delivery-failure queues. DLQs are not normal processing stages.

| Diagram ID | Queue | Type |
|---|---|---|
| ingestion | Ingestion SQS | work queue |
| mime-q | MIME ingress SQS | work queue |
| audio-q | Audio START SQS | work queue |
| audio-result-q | Transcript COMPLETION SQS | work queue |
| ai-q | AI processing SQS | work queue |
| reminder-q | Reminder SQS | work queue |
| doc-q | Document START SQS | work queue |
| doc-result-q | Document COMPLETION SQS | work queue |
| kyc-q | KYC work SQS | work queue |
| notify-q | Notification SQS | work queue |
| feedback-q | SES Feedback SQS | work queue |
| auth-q | Auth Evidence SQS | work queue |
| audit-q | ONE Audit SQS | work queue |
| dlq-ingestion | ingestion consumer DLQ | consumer DLQ |
| dlq-mime-q | mime-q consumer DLQ | consumer DLQ |
| dlq-audio-q | audio-q consumer DLQ | consumer DLQ |
| dlq-audio-result-q | audio-result-q consumer DLQ | consumer DLQ |
| dlq-ai-q | ai-q consumer DLQ | consumer DLQ |
| dlq-reminder-q | reminder-q consumer DLQ | consumer DLQ |
| dlq-doc-q | doc-q consumer DLQ | consumer DLQ |
| dlq-doc-result-q | doc-result-q consumer DLQ | consumer DLQ |
| dlq-kyc-q | kyc-q consumer DLQ | consumer DLQ |
| dlq-notify-q | notify-q consumer DLQ | consumer DLQ |
| dlq-feedback-q | feedback-q consumer DLQ | consumer DLQ |
| dlq-auth-q | auth-q consumer DLQ | consumer DLQ |
| dlq-audit-q | audit-q consumer DLQ | consumer DLQ |
| capture-failure | Capture OnFailure SQS | delivery failure queue |
| target-failure | Event rule target-failure SQS | delivery failure queue |
| schedule-failure | Scheduler target-failure SQS | delivery failure queue |

## Recovery and scheduling: 10 schedules

| Schedule responsibility | Actual Lambda target |
|---|---|
| Import / source fetch | fetch |
| Reminder due sweep | reminder-due |
| KYC due / expiry sweep | due-sweep |
| Outbox publication | publisher |
| Audit repair | capture |
| Staff lifecycle repair | core: LIFECYCLE_REPAIR |
| Audio start repair | audio-start: REPAIR_START |
| Audio result repair | audio-result: REPAIR_RESULT |
| Document start repair | doc-start: REPAIR_START |
| Document result repair | doc-result: REPAIR_RESULT |

**No separate generic lifecycle/provider repair Lambdas.** Core owns bounded `UsersModule.repairLifecycle()`; provider repair reuses existing start/result methods. Scheduler invokes actual functions: [AWS Scheduler/Lambda integration](https://docs.aws.amazon.com/lambda/latest/dg/with-eventbridge-scheduler.html).

The trusted entry adapter must recognize the HTTP envelope before inspecting any browser body. A browser body containing a recovery mode must never select the privileged scheduled path. Implement IAM invoke restrictions, typed event schemas, state checks, checkpoints, retry limits and negative authorization tests. Frequencies, limits and measured runtimes still need configuration and testing.

## Other visible resource allocations

| Resource | Baseline |
|---|---|
| API Gateway | 1 CRM REST API + 1 independent mock-source HTTP API |
| Aurora PostgreSQL | 1 cluster, 1 writer + 1 reader in two Singapore private AZ subnets |
| Cognito | 1 user pool |
| CloudFront | 1 distribution + 1 OAC |
| WAF | 1 web ACL |
| Network | 1 VPC, 2 private database subnets, 2 AZs |
| ECR | 1 repository for selected Lambda image builds |
| Transcribe completion EventBridge | 1 default bus with completion and feedback rules |
| Textract completion | 1 SNS topic |
| ACM | 2 certificates: CloudFront us-east-1 dependency + regional Singapore API |

SES, Transcribe, Textract and Bedrock are managed usage-based services, not one permanent machine per agent. No Amazon Fraud Detector service is introduced; feature processing lives in the shown modules/workers. The selected diagram uses the AWS pipeline path and its B11 bucket; release tooling approval/configuration remains open.

## What this confirmation does not settle

C03 lifecycle and C04 provider recovery owners are selected. The C28 physical-bucket allocation is selected only; KMS/secrets allocation and D04 SQL grants remain open. **17 other tracked deployment/policy gates remain**, along with media/runtime limits, operational/security/PII/load/failover/restore/teardown tests. The four KMS key versions and three secrets in older cost assumptions are not approved privilege designs.

The historical paid budget remains USD349.15 services + USD31.42 conditional GST + USD19.43 reserve = USD400 over Weeks5–12, with zero Free Tier or credits deducted. This count review does not reprice or prove the USD400 ceiling: changed staging, repair invocations, requests and retention must be measured and included before claiming coverage.

Original course Word/Excel binaries were unavailable for this pass. Retained requirement text/Q&A, current decisions, diagram and prior review evidence were the accessible inputs. No new claim that every original requirement or runtime performance test has passed.

## Evidence

FULL page SHA-256: `1749c39628887d01a1a0069735bd560a07c496ad5f67a8fc26f6782b087984c6`.

Seven-tab Draw.io SHA-256: `7ab406d6da8f7e0ea728aed28bbf623be8e9b1a47310c9f2e08eb4bea80f7587`.

P4 recovery wording and P7 physical-resource labels/routes were edited in the existing Draw.io. P1/P2/P3/P5/P6 are preserved. Native exports and scoped visual receipts accompany this package.