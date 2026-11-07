# Integrate AWS one slice at a time

[AWS-MIGRATION.md](../docs/aws/AWS-MIGRATION.md) is the maintained implementation plan. [AWS-ADAPTERS.md](../docs/aws/AWS-ADAPTERS.md) lists actual APIs/protections/gaps. Update migration notes in the same change as affected endpoints, SQL, workers, uploads, providers, schedules, permissions or resource counts.

| Local boundary | AWS target | Remaining integration |
|---|---|---|
| Password/TOTP sessions | Cognito plus current staff authorization | PKCE/token flow, trusted context, lifecycle/revocation/MFA; verified JWT alone is insufficient |
| Pooled PostgreSQL SQL | Aurora through RDS Data API | Named-parameter repositories, migrations, result/value semantics and ambiguous-commit reconciliation |
| Private mounted files | Versioned private S3/KMS | Persist registrations, required headers/CORS, exact accepted version/hash and policies |
| SQL jobs/sweeps | Outbox/SQS/Lambda/Scheduler | Claims/receipts/idempotency, trusted event modes, partial failures/redrive/concurrency |
| Ollama/Whisper/Tesseract | Bedrock/Transcribe/Textract | Durable provider bindings, completion/recovery, source fencing and quality tests |
| Mock HTTP source | Independent source API/Manifest/S3 | SigV4, exact manifest/object bytes/version and separate IAM/data trust |
| Mailpit | SES/feedback | Saved attempts, identities/sandbox, ACCEPTED/UNKNOWN/delivery/response distinction |
| Local audit files | Independent capture/outbox/protected S3 | Stable IDs, sink receipts, repair, permissions and chosen retention |
| Nginx frontend | SPA S3/CloudFront OAC | Compiled assets, API/auth config, security/cache policy and release pipeline |

Classes under `backend/app/aws` are SDK boundaries, not extra Lambda deployments. Local Compose uses local adapters; the cloud Lambda handlers use these classes. Current deployment state is in [AWS status](../docs/aws/AWS-STATUS-AND-NEXT-STEPS.md); the sequence below is how the work was ordered and still applies to later changes. Do not remove the cloud-startup guard merely to make deployment start.

## Build sequence

1. Freeze local typed contracts/domain tests and assign integration owners.
2. OpenTofu in `tofu/` is the selected IaC owner; review resource/IAM changes through its plan. Never let a second tool manage the same objects.
3. Port Data API repositories/migrations deliberately. Prove Decimal/date/JSON/transactions and ambiguous outcomes; never cloud-seed local passwords/TOTP/sessions/reset capabilities.
4. Wire Cognito/current staff and exact-version S3 registrations. Verify role/owner server-side and required headers/bytes before accepting uploads.
5. Package Linux Lambda HTTP/event entry points. Current Uvicorn Docker image needs a compatible Lambda runtime/handler and selected CPU architecture; then publish to Singapore ECR. Frontend assets deploy separately to S3/CloudFront.
6. Deploy one authorized slice: Cognito → Core CRUD → Data API → independent audit → browser. Verify actual MFA/owner denial/transactions/audit first.
7. Add imports, documents/audio, AI approval, reminders/KYC and notifications incrementally. Save provider job state and complete asynchronously; do not wait for entire OCR/transcription inside one invocation.
8. Prove live permissions/replay/errors/load, failover/restore, PII/log redaction, costs and teardown. Local/offline success does not replace these gates.

SQS needs `ReportBatchItemFailures` and a synchronous idempotent callback that raises on failure; do not pass failure-swallowing local `worker.tick`. Reconcile SES UNKNOWN rather than blindly resending. Textract needs trusted page dimensions and complete results. Transcribe has no input-version selector: enforce immutable content-addressed keys in policy; preflight HEAD is insufficient. Signed S3 reads requiring an owner header need authorized fetch, not plain navigation.

[Target manifest](../architecture/Fixed-Resource-Manifest.md): one environment, 21 Lambda deployments, 11 buckets, 29 queues, 2 APIs, 10 schedules, one Aurora cluster/two instances. Following this handoff creates no resources. Normal CRUD stays in Core; workers have workload-specific triggers/IAM/limits. Lambda scales execution environments of the same function, not permanent per-user instances.

Singapore `ap-southeast-1` is the regional target; CloudFront is global. Aurora sits in private subnets; regional managed services are not automatically subnet-contained. Model availability/account limits/permissions remain live gates. This handoff authorizes no paid calls, deployment or deletion.
