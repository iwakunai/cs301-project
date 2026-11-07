**Status note, 6 November 2026:** dated entries below keep their original scope, and PROPOSED or local-only wording may predate a later merge. Current deployment state: [AWS status](../aws/AWS-STATUS-AND-NEXT-STEPS.md).

# Textract document slice - 5 November 2026 (merged through PR #19 at `952f5a8`; activation not recorded)

`keane/textract-document-processing` from main941e33b implements Feature5 cloud document upload/finalization/viewing, durable Textract start/result/repair, source/owner/cycle fences and existing candidate/reconciliation/human approval. Adds migration0006 and the document-only textract selection alias; preserves Transcribe, AI, reminders/KYC, channels and imports. `deploy/slices.txt` includes textract, but intake/publication/processing defaultoff. Real AWS acceptance remains open. [Integration and staged rollout](../aws/slices/textract/README.md) · [Verification](../aws/slices/textract/VERIFICATION.md).

# Custom cloud sign-in preparation — 5 November 2026

The proposed `keane/custom-sign-in-and-mfa` branch connects the existing local design to the current Cognito pool through SRP, TOTP/enrollment, temporary passwords and password recovery. Preserve the local auth implementation and existing backend authorization. [Current implementation, ordered rollout and rollback](../auth/custom-sign-in/README.md). Infrastructure changes are prepared only; no deployment or publication.

# AI reliability increment - 17 October 2026

[Implemented changes and remaining acceptance](../changes/ai-quality/IMPLEMENTATION.md): same-model generation, private stage diagnostics, bounded full-source processing, summary-only retry and conservative source-based drafts. No automatic approval, cloud deployment or model change.

# Review action follow-up - 17 October 2026

[Implemented action hierarchy](../changes/uiux-cleanup/REVIEW-ACTIONS.md): Save draft plus explicit approval, with confirmed rejection under More actions. Routine Needs clarification is removed because the existing command only records review state, not follow-up dispatch. Server compatibility and architecture remain unchanged.

Current Agent workspace increment (16 October 2026): [26-issue cleanup implementation](../changes/uiux-cleanup/IMPLEMENTATION.md) adds public response projections, guarded demo capabilities, separate summary synthesis and typed review resolutions alongside compact searchable task review. The earlier transcript workspace merged through PR #9 at `b1948ca`. The linked receipt records verification and remaining acceptance gates; the Core/worker architecture below remains.

# Build the CRM locally, then migrate the tested seams

This is the implementation roadmap for the frontend received on 7 October 2026. The first local Core, database, object, job/worker and HTTP frontend integration now exists. The independently owned security suite passed19 tests; see `REVIEW-REGISTER.md` for the exact scope and remaining gates. This guide separates that local prototype from the proposed AWS deployment. A local worker process is not a deployed Lambda, local authentication is not Cognito, and fixture OCR/AI/transcription is not a real provider integration.

## What we are preserving

**Confirmed decisions:** Python backend, TypeScript frontend, Option 2 modular Core API with separate bounded workers, Singapore `ap-southeast-1` (AI model calls only: masked text may be processed across six APAC regions, accepted by the team per the user's report on 6 November, [details](../aws/slices/ai/README.md)), staff-only CRM, exclusive Root/Admin/Agent roles, MFA, synthetic data, Docker integration before AWS, and USD400 over Weeks5–12 with no credits or Free Tier deducted. Seven people are planned as three or four effective builders. No AWS deployment or resource deletion is authorized by starting this build.

The current AWS resource baseline is `outputs/architecture-resource-baseline-2026-10-04/Fixed-Resource-Manifest.md`: **21 Lambda deployments, 11 physical S3 buckets, 29 SQS queues, one Aurora cluster with two instances, two API Gateway APIs, ten schedules** for one project environment. These are planned deployment resources, not the number of containers that must run on a laptop. Ordinary CRUD methods remain inside the one Core API deployment. Core lifecycle recovery and the existing provider Start/Result workers own their scheduled repair modes; do not introduce hidden repair Lambdas.

The historical budget is not a quote for newly implemented workloads. Remeasure invocation counts, retries, staging bytes, log volume, requests and retention before claiming the USD400 ceiling. The original calculator report is dated evidence.

## Read and build in this order

1. Start the local stack, sign in as an Agent, list that Agent's clients, create a client and refresh the browser. Prove persistence by restarting the API.
2. Sign in as the other Agent and request the first Agent's client directly through HTTP. Deny access on the server. Prove Admin read-only profile access, no financial access, and Root staff-only access.
3. Create an account through the same Core API, validate decimal values, and test closure against current ownership and fresh zero balance. The CRM never moves money.
4. Run the independent mock-source import, then inspect the imported read-only transactions, run status, row rejection reasons and audit records.
5. Upload a real synthetic document to the local object store, run the durable document job, compare candidates with the approved profile and record an Agent decision.
6. Capture a note, email/mock message or audio source, run a durable AI job and inspect a proposal. Require human approval before changing client data or creating approved follow-ups.
7. Confirm a risk suggestion, start a KYC review, record contact and an actual response separately, test HOLD and complete the review.
8. Kill/restart the worker during a job, repeat requests, use stale versions and deliberately fail provider fixtures. Only then move to cloud-specific adapters and infrastructure.

## Code boundaries

| Area | Owns | Must not do |
|---|---|---|
| React/TypeScript frontend | Forms, navigation, loading/error states, typed HTTP calls, authorized job polling, human decisions | Select an arbitrary server identity; authorize by hidden buttons; manufacture successful provider results |
| Python Core HTTP API | Current staff authorization, ownership, schemas, commands, authoritative revisions, result DTOs, durable job/notification intents | Wait for long provider jobs; accept arbitrary owner/role/version fields; allow browser payloads to select trusted worker modes |
| Domain modules | Users, Clients, Accounts, Imports, Interactions, Documents, KYC, Audit Query | Couple rules to FastAPI requests, boto3 responses or UI state |
| Repository | Parameterized SQL, transaction boundaries, compare-and-swap versions, unique keys, idempotency, leases | Assume a Data API transaction is a psycopg connection with a different URL |
| Object adapter | Registered upload, actual bytes, version/hash binding, scoped retrieval | Trust extension-only checks; let a guessed evidence ID grant access; expose raw filesystem paths |
| Worker entry points | Bounded jobs, saved state, duplicate-safe result application, retry/repair, notification outcomes | Depend on browser timers or process memory; automatically approve candidates |
| Provider adapters | Explicit fixture or real OCR/transcription/model/mail/channel clients | Present fixture output as a real inference, delivery or cloud security result |
| Infrastructure | Named resources, event mappings, IAM, secrets, deploy/teardown configuration | Infer a tested AWS environment from Docker Compose or a diagram |

Use one transport/domain implementation rather than copying the generated mock business methods into a second backend. Keep the received mock available only as explicitly labelled demo mode if retained. HTTP mode must not fall back silently to it when the API fails.

## Six features: acceptance scope and remaining work

The received ZIP was a browser-only mock. Its screen coverage is useful, but none of its async state, authorization or storage was authoritative. This table records the target; use `REVIEW-REGISTER.md` and actual test receipts for implemented status.

| Feature | Local first acceptance | Further implementation before AWS |
|---|---|---|
| F1 staff lifecycle | Login/session checks; Root creates Admin, Admin creates Agent; exclusive roles; Root protected; disabled sessions denied; departure reassignment moves current ownership | Real Cognito PKCE/TOTP, password recovery, identity/SQL partial-failure repair, auth evidence and invocation restrictions |
| F2 clients/accounts | Database client create/read/update/verify/delete; complete field validation and unique normalized email/phone; owner/version checks; account create and safe closure; required update notification intent | Resolve freshness, deleted-identity reuse and deletion policy gates; real source freshness; current SQL grants; notification delivery |
| F3 transactions | Separate provider HTTP boundary; registered manifest/version/hash; actual fixture file bytes; validation/rejection/checkpoints; repeat import does not duplicate effects; owned read-only transactions | SigV4 provider, exact S3 version bindings/quarantine, bounded SQS batches and repair, daily configurable scheduling |
| F4 interactions/AI | Persistent sources/jobs/proposals; actual upload bytes; mask text sent to fixture/model; explicit failure; human review; stale source/profile approval denied; follow-up tasks; local MIME and signed mock-channel binding/replay controls | Cloud ingress/permissions for local channel adapters; real Transcribe start/result/recovery; Bedrock account/region/model validation; grounded quality tests; real schedule/queue reminder delivery |
| F5 evidence/onboarding | Supported bytes/size/MIME checks; exact retained original; durable OCR job; candidates, confidence and mismatch flags; human decision and lineage | Real Textract asynchronous pages/completion/recovery; complete SOW/SOF/declaration reconciliation; exact-version cloud policies and source access audit |
| F6 risk/KYC | Explainable versioned suggestion; Agent confirmation; recorded contact is separate from actual response; first qualifying contact anchors once; HOLD/expiry/completion guards | Due schedules; no late feedback timer extension/revival; SES accepted/unknown/delivery/bounce states; governed risk policy and deadline selections |
| Shared audit | Major actions/reads/denials/jobs/recommendations; safe actor/action/outcome/time; Admin query; independent post-operation capture; successful business state survives capture/sink failure | Retained-revision reconciliation, protected conditional S3 writes and exact delivery receipt; CloudTrail/auth normalization; restrict Governance bypass |

## First release test checklist

Treat these as tests to execute and retain, not claimed passes:

- **Authorization:** missing/expired token, disabled user, wrong role, cross-owner direct API call, reassigned owner's existing session, guessed job/proposal/evidence ID, child ID belonging to a different client, and browser `mode=REPAIR_START` cannot invoke privileged behavior.
- **Validation/state:** exact age at18/100 and birthdays, normalized email/phone uniqueness, unknown editable fields, valid gender/country/postal rules, zero/nonzero/stale account closure, active accounts before client deletion, unchanged updates do not create change audits.
- **Concurrency:** two updates with the same expected version produce one success and one409; human approvals recheck parent/client/source versions; duplicate create/import/job completion applies once.
- **Async durability:** persist job before202; close browser and restart worker/API; pending work resumes; expired leases are reclaimed; exhausted retries remain visibly failed rather than silently returning COMPLETED.
- **Uploads:** actual bytes survive restart; declared and actual length mismatch, invalid MIME/signature, unsupported format, oversize and guessed access URL fail; raw file names cannot escape the object root; changed original invalidates pending approval.
- **Human decisions:** AI/OCR never edit an approved client automatically; rejected/clarification proposals cannot create tasks; stale result is suppressed; intentional prompt injection cannot select actions or override authority.
- **KYC:** duplicate/out-of-order contact feedback does not extend a deadline; delivery/bounce is not client response; unknown email send is not blindly retried; HOLD prevents automatic expiry/completion; completion requires actual policy conditions.
- **Audit:** deny non-Admin system-log query; minimize PII; record update lineage; capture/sink outage does not reverse an already successful business result; replay/repair produces the same event identity. Explicitly disclose unrecoverable read/auth gaps before durable capture acceptance.
- **Integration:** frontend HTTP mode calls the actual API, displays errors rather than switching to mocks, supports create-account and the complete six-feature path, and polls authoritative completion/failure.

The course load criteria remain a separate gate: Q&A **NFNon Functional E7:1,000 monthly Agents**, **CPM D28:roughly20–40 clients/Agent**, **LCC E7:100 concurrent users / assumed100req/s**, **LCC E8:input/internal-event to rendered UI**, not merely an API acknowledgement. Retained design contracts propose30,000 and40,000 client fixtures within that population. Report individual/error/outlier latency and provider duration; a local small seed or p95 HTTP number alone is not whole-requirement acceptance. Availability needs actual AWS AZ failover/backup/restore measurements, not a local container restart.

## Moving the tested code to AWS

1. Freeze API schemas and state invariants; export a sanitized synthetic seed and migrations. Keep integration/negative tests runnable against both adapters.
2. Implement Aurora Data API repositories with explicit transaction IDs, result/type conversion, parameter binding and bounded paging. Test commit ambiguity, transaction lifetime and retry idempotency. Do not deploy the local database container or replace a DSN and assume equivalence.
3. Replace local object access with S3 registrations, exact versions, checksum/length validation and short-lived scoped URLs. Keep B06 accepted originals separate from immutable processing prefixes; B07 transcripts and B11 artifacts remain separate physical buckets.
4. Replace local lease polling with named SQS/event/Scheduler entry adapters while preserving durable job state and duplicate-safe effects. Map bounded stages onto the **existing21** deployment responsibilities; do not create one Lambda per CRUD route.
5. Replace local auth with Cognito/OAuth2/TOTP. Resolve current app-user status/role/owner on every operation, validate token issuer/audience/expiry and reject browser-supplied privileged modes.
6. Use real provider start/completion/recovery and validate allowed Singapore account access, quality, output limits and PII handling. Fit invocation work into bounded time; provider processing can continue after the function exits.
7. Build Linux Lambda-compatible artifacts/images, push selected images to ECR, deploy through one chosen IaC ownership path and upload the frontend build to B01 behind CloudFront/OAC. The Compose stack itself is not uploaded into Lambda. A successful local Vite build is not an AWS deploy.
8. Verify least-privilege IAM, SQL grants, KMS/secret allocation, HTTPS, private original evidence, S3/OAC, provider callback validation, SQS visibility/batch/partial failure, alarms, concurrency budgets and database limits in the actual account.
9. Repeat load, provider failure, duplicate/replay, failover and restore tests; reprice measured usage with zero credits/Free Tier. Resolve all remaining design/policy gates before calling the architecture production ready.

IAM separation is real between separately deployed functions. Ordinary methods inside Core share Core's execution role. Lambda scales concurrent execution environments of a function; separate CRUD functions are not required for concurrency. Data API reduces application-held SQL connections but is not unlimited capacity; enforce request, worker and database budgets. Tune separate provider workers when their timeout/memory/permissions differ.

## PII, cost and fast teardown

Use synthetic fixtures throughout this build. Mask/minimize prompt and log text before leaving its trust boundary, preserve only necessary source lineage, and keep raw documents/audio restricted. Redacting a transcript does not anonymize the original voice. Local volume access and plain HTTP localhost are not proof of at-rest encryption, TLS or future banking compliance. Never use actual bank/customer data to test this prototype.

For project-end teardown, choose one IaC owner and explicit environment tags/names. Pause schedules/ingress, drain or cancel jobs, stop providers, remove scoped object versions/delete markers/multipart uploads and retained logs/snapshots as authorized, then delete the owned stacks and check residual resources/cost. Governance retention/bypass requires a separate restricted cleanup principal; do not configure irreversible Compliance retention for a disposable environment. `docker compose down` preserves named volumes; a documented local reset may remove volumes only after warning what it deletes. No AWS teardown should run from the local development start command.

Local development avoids AWS usage charges for fixture work. Real Bedrock/OCR/transcription, cloud smoke tests and retained AWS resources incur paid usage. Auto-scaling does not mean every service disappears or becomes free after each request. Keep cloud stages bounded, turn off producers when SQL is paused and account for storage, logs, keys and retained resources.

## Suggested team split

| Owner | Deliverable | First handoff |
|---|---|---|
| Core/data builder | Auth, F1/F2, schema/repositories, audit/notification intents | Authorized persistent client/account slice and negative tests |
| Integration/worker builder | F3 source, jobs, object store, provider fixtures, publication/leases | Imported transaction file and restart-safe job |
| Feature builder | F4/F5/F6 human/state workflows | Candidate review, grounded proposal, versioned KYC path |
| UI/test/infrastructure builder | Frontend HTTP integration, usability, browser tests, Docker/IaC gates | Working six-feature screens with honest provider labels and failure UX |

## Source receipt and limits

Reviewed current handoff/decision/resume/context, local-build skill, D/E/M/K/C role dossiers, shared contracts and acceptance plan, fixed resource manifest, received frontend API/auth/types and relevant feature screens. Original `1- CS301-Project-v18.0.docx` and `Project Requirements Q&A-2627-t1.xlsx` were read from `C:/Users/keane/Documents/syncthing/documents/SMUY3S1/CS301/Project`; original Q&A values cited above were inspected directly. Retained text extracts were also read. This is a scoped implementation/security review, not a new complete lecture/rubric/diagram visual review. Runtime status is recorded separately; a checklist is not execution evidence.

# Staff authentication - 17 October 2026

[Local implementation and verification](../auth/auth-2fa/IMPLEMENTATION.md): dedicated password/MFA steps, atomic account/challenge/replay controls, mandatory new-staff enrollment, security settings, recovery codes, session revocation and idle/absolute deadlines. Current role/ownership, immutable evidence and explicit human approval remain. AWS identity and phishing-resistant authentication are separate deployment gates; resource allocations are unchanged.
