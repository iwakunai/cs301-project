# AWS adapters: what is built and what comes next

> **Status update, 6 November 2026 (checked at `main` `53750d6`):** the local Compose application still uses its local integrations, but the deployed cloud runtime now uses these adapters through `backend/app/lambda_handlers`. Live acceptance remains incomplete. The text below keeps its original date and scope. Current deployment status: [AWS status](AWS-STATUS-AND-NEXT-STEPS.md).


Reviewed 14 October 2026. These are real AWS SDK service adapters with offline contract tests. **The running CRM still uses its local integrations.** There is no cloud deployment, complete Lambda runtime, production repository wiring or live AWS acceptance in this change.

## Why add these now?

An adapter translates an application operation into a service request and validates the response. For example, `SQSJobs.send("AI", job_id)` submits only a stable job reference; it does not put a transcript into a queue. A future AI worker must load the authorized source from the database, call Bedrock, recheck ownership/source version and save a proposal. An Agent still reviews that proposal.

Preparing these boundaries now lets the team test request shapes, exact file versions, security validation and failure handling without paid resources. It does not make migration an environment-variable switch. The current database and workers need deliberate integration with these boundaries.

## Actual adapter inventory

All implementation files below are under `backend/app/aws`. Their Python classes are service clients, **not additional deployed Lambda functions**. The planned 21-function resource allocation is unchanged.

| File / public boundary | Inputs and result | Built protections | Integration still needed |
|---|---|---|---|
| `data_api.py`: `DataAPI`, `transaction()`, `execute()` | Configured Aurora cluster/secret/database; named SQL parameters; rows and transaction outcome | Exact Decimal values, bounded requests/results, explicit transaction IDs, fail-closed statement errors, UNKNOWN commit outcome without blind retry/rollback | Versioned schema migration and application repositories; translate existing positional SQL, row/result semantics and transaction call sites |
| `identity.py`: `CognitoAccessTokenValidator.verify()` | Cognito access token; returns verified subject/client/timestamps | Trusted Singapore pool/client/issuer, RS256 signature, expiry/issued-at and access-token checks; bounded cached JWKS lookup | Frontend PKCE/token handling, API Gateway/FastAPI context, current staff mapping/role/owner checks, disabled-user/revocation/lifecycle policy and actual MFA enforcement |
| `storage.py`: `S3PrivateObjects` | Server-created registration UUID, exact object version, expected size/type/SHA-256; signed upload/read and verified bytes | Fixed private prefix, owner/KMS binding, conditional creation, bounded URL lifetime and reads; exact version/checksum/basic container verification | SQL upload registration/finalization, frontend required-header mapping/CORS, permissions, bucket versioning and retained original lineage |
| `providers.py`: `BedrockProposals.propose()` | Saved source and authorized profile; returns grounded proposal | Existing minimization and proposal validation reused; explicit Singapore model ARN allowlist, bounded source/output/tokens; no cross-region profile or automatic approval | Select an available affordable model, test actual semantic quality/cost; wire durable worker claims/results and Agent approval |
| `providers.py`: `TextractDocuments.start()/collect()` | Registered original key/version/digest and trusted rendered page dimensions; returns job binding or bounded page/line OCR | Stable request token, exact input version, full pagination, page/count agreement, warning/partial-result refusal; normalized boxes converted to pixels | SNS completion/IAM, saved provider binding, trusted original hash/render metadata, leases/current-source fencing and F5 result persistence |
| `providers.py`: `TranscribeAudio.start()/status()/collect()` | Registered immutable processing object, measured duration, exact transcript output version; returns job/transcript | Stable name/output key, input HEAD checks, bounded audio duration, exact configured output bucket/key/version/job validation, complete bounded transcript stream | Immutable processing-key policy, completion event/output-version registration, durable start/recovery/result fencing and F4 persistence |
| `messaging.py`: `SQSJobs.send()` | Configured purpose queue and stable job ID; returns queue publication receipt | Reference-only bounded envelope; approved Singapore queue URLs; no hidden SDK write retries | Outbox claim/publish/receipt transaction, leases, trusted event handlers, IAM, concurrency and redrive configuration |
| `messaging.py`: `process_sqs_batch()` | Trusted standard-queue event; synchronous application callback | Validates delivery IDs/source/schema/purpose; returns failed delivery IDs only; refuses awaitable callbacks | Configure `ReportBatchItemFailures`; callback loads current state, commits idempotently and raises on failure; do not pass local `worker.tick` directly because it swallows failures |
| `messaging.py`: `SESNotifications.send()` | Persisted attempt ID, configured sender/feedback set, recipient and bounded content | One attempt; ACCEPTED is separate from delivered/responded; ambiguous timeout/5xx remains UNKNOWN | Verified SES identities/sandbox, persist SEND_REQUESTED before send, correlate feedback, reconcile UNKNOWN without blind resend, retain actual client-response workflow |
| `messaging.py`: `AuditCaptureDispatch.submit()` | Retained revision/auth/job-outcome references after business operation | Asynchronous Invoke(Event); acceptance is not capture or final delivery; outage does not roll back successful business work | `REVISION` handler built (PROPOSED, `8c44266`: `audit.capture_revision`, called by Core after the business transaction). Still needed: `AUTH_CHECKPOINT` and `JOB_OUTCOME` handlers, sink receipts, permissions and gap repair; map composite event IDs to deterministic UUID object registrations before UUID-keyed S3 writes |
| `common.py`: configuration/client checks | Explicit server configuration and SDK credential chain | Live opt-in, Singapore region, bounded connect/read timeouts, one SDK attempt, endpoint-override refusal | Per-deployment least-privilege IAM, actual resources and live network/service verification |

No complete Cognito provisioning/recovery, SigV4 source HTTP client, Scheduler entry, CloudWatch/CloudTrail provisioning, CloudFront deployment or infrastructure stack is supplied here. Those remain migration tasks in the existing architecture.

## core-audit slice additions — 3 November 2026 (PROPOSED, `aws/day1-core-audit`)

- `identity.VerifiedIdentity` now also carries `auth_time`, `origin_jti` and `jti`, all required. `origin_jti` keys the CRM cloud session across refreshes; `auth_time` drives the 1-hour absolute limit and the 300-second recent-sign-in check.
- `data_api.DuplicateKey(DataAPIError)` is raised when the provider reports a unique-constraint violation. The provider message is classified (`sqlstate_class = "UNIQUE_VIOLATION"`) and then dropped. The API maps it to 409 `DUPLICATE_IDENTITY`, like the local drivers.
- `cognito_admin.CognitoStaffAdmin`: `create(email, name, reuse_unmapped=…)` (Cognito emails the temporary password; an existing user is reused only when the email matches and no staff mapping exists), `disable(sub)` (+ global sign-out), `enable(sub)`, `is_enabled(sub)`. Errors expose only the provider error code.
- These adapters are now wired into the runtime under `APP_ENV=aws` (`app/db_dataapi.py`, `app/auth_cloud.py`, `app/lambda_handlers/`). Offline tests only; see [the core-audit record](slices/core-audit/README.md).

## Run locally without changing the demo

The backend Docker image now includes `requirements-aws.txt` (Boto3 and PyJWT crypto support). Its command still starts local Uvicorn; it is **not a Lambda-compatible image**. Compose and the frontend are unchanged. Existing cloud-startup guards remain: `AWS_ADAPTERS_ENABLED=1` cannot bypass the refusal to start local fixture identity/storage/providers as an AWS runtime.

For backend development, install `backend/requirements-dev.txt` in your usual isolated environment. From `backend`, run:

```sh
python -m pytest tests -q
```

The AWS test files inject fake clients or Botocore Stubber responses. Their shared fixture supplies dummy credentials, disables EC2 metadata lookup and blocks SDK/JWKS requests. They do not use Free Tier, credits or paid service calls. Existing isolated local tests remain intact.

`backend/.env.example` is reference configuration, not a file to source into the demo. Default live opt-in is zero. Never place real credentials in Git or frontend variables. Real calls require a separately authorized cloud test environment and the SDK's standard credential chain.

## Integration sequence

1. **Keep the local baseline runnable.** Review this PR and merge it before other branches depend on its APIs. Preserve current human decisions, source lineage, role/current-owner/version checks and local test coverage.
2. **Port persistence deliberately.** Add application repositories using named Data API SQL and versioned migrations. Prove money/JSON/date/transaction behavior against actual Aurora. Do not run local seed/schema initialization on cloud startup. Unknown commit outcome requires reconciliation with stable operation identities.
3. **Connect trusted identity.** Add frontend authorization-code/PKCE and backend token context. A verified JWT subject is not permission: load active staff and recheck exclusive role/current owner on every protected operation. Token verification alone does not prove MFA or immediate disabled-user revocation.
4. **Connect private originals.** Persist registration before issuing a URL, map returned required headers to the frontend, bind the exact version and verify bytes before accepting completion. `inspect_uploaded` checks metadata only; `read_bytes` checks size/hash/container. A supplied digest in a provider call is lineage, not independently verified content. Read URLs require the expected-owner header, so use authorized fetch rather than a plain browser navigation.
5. **Wire asynchronous jobs one workload at a time.** Keep SQL durable intents/leases and current-source fencing. Register start acknowledgement and completion identity before saving results. OCR requires trusted original page dimensions. Transcribe's media field has no version selector: enforce immutable content-addressed processing keys in IAM/bucket policy, since a preflight HEAD cannot prevent later overwrite. Do not poll throughout a Lambda's lifetime.
6. **Wire delivery and audit.** Enable partial-batch responses on SQS event sources. Keep application idempotency despite duplicate deliveries; queues do not make SQL effects exactly-once. Persist SES attempts and reconcile ambiguous outcomes. Keep audit capture after the business outcome and distinguish accepted capture, committed audit event and final S3 sink receipt.
7. **Package and deploy separately.** Add trusted HTTP/SQS/Scheduler/completion entry points, Lambda runtime/image configuration and one reviewed IaC allocation. Select the IaC owner deliberately; the course repository's OpenTofu starter does not deploy this app. PROPOSED at `bad9871` (branch `infra/opentofu-aws-2026-10-29`): OpenTofu definitions of the allocation, including per-function roles derived from these adapters' needs; see [OPENTOFU.md](OPENTOFU.md). Wire IAM/KMS/CORS/events/timeouts/concurrency, budgets, pause/drain/resume and teardown. Then collect actual AWS acceptance evidence.

This course-repository delivery includes the adapter source and tests on the default branch `main`. No pull request is created unless explicitly requested. Integration with the running application and live AWS acceptance are still required.

## Privacy, retention and costs

No raw source text is put in the SQS envelope or audit dispatch. Bedrock reuses existing masking/minimization; this does not anonymize original recordings or guarantee all PII is detected. Original audio, documents and transcripts remain private sensitive assets. Do not expose raw S3/provider exceptions at future HTTP/job/log boundaries.

S3 audit `write_once` supports explicit GOVERNANCE retention when supplied. There is no default retention or blanket immutability claim. Teardown must deliberately reconcile permissions/retention/versioned objects/snapshots/logs with the confirmed requirement to retain nothing at authorized project end. No cleanup command runs here.

No new service deployment or measured cost is incurred by these offline checks. The USD400 Weeks 5–12 budget still assumes no Free Tier/credits; this change does not reprice or certify the planned budget. Model availability, price, throttling and required project load remain cloud gates.

## Review and proof limits

Three specialists implemented Data API, identity/storage and processing providers. Root implemented common configuration/messaging and integrated the changes. Independent cross-review reproduced and corrected omitted OCR pages, truncated transcript streams, unexecuted asynchronous SQS callbacks and unchecked provider start acknowledgements. See [test evidence](../project/TEST-EVIDENCE.md) for the final run results.

Offline SDK tests establish request/response contracts and application guards for the tested cases. They do not establish live Cognito MFA, IAM least privilege, S3/KMS/Object Lock policies, actual provider output quality, complete feature workflows through AWS, concurrency/load/failover/restore, cost or teardown acceptance. No whole-team bank-ready or architecture FINAL sign-off is claimed.

## AWS references

- [SQS partial batch failure configuration](https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-errorhandling.html)
- [Data API limitations](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/data-api.limitations.html)
- [Data API transaction calls](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/data-api.calling.cli.html)
- [Cognito JWT verification](https://docs.aws.amazon.com/cognito/latest/developerguide/amazon-cognito-user-pools-using-tokens-verifying-a-jwt.html)
- [S3 PutObject request controls](https://docs.aws.amazon.com/AmazonS3/latest/API/API_PutObject.html)
- [Transcribe media input](https://docs.aws.amazon.com/transcribe/latest/APIReference/API_Media.html)
