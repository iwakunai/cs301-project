# Feature 5 cloud documents / Textract

> **Status update, 6 November 2026 (checked at `main` `53750d6`):** merged through PR #19 at `952f5a8`, and the slice is in `deploy/slices.txt`; intake, publication and processing default to off, and activation is not recorded. The text below keeps its original date and scope. Current deployment status: [AWS status](../../AWS-STATUS-AND-NEXT-STEPS.md).


PROPOSED on `keane/textract-document-processing`, originally based on main `941e33b`, now integrated with latest main `8dd650a` (PR18). This is a code implementation, not a record of an AWS deployment. No AWS configuration, production SQL or provider job was changed/run in this implementation session. See [verification](VERIFICATION.md).

## User outcome

The owning Agent uploads a passport/ID, proof of address, payslip or other supported evidence through Documents / Onboarding. The original is preserved, OCR produces traceable candidates and existing deterministic reconciliation flags missing/conflicting information. The Agent inspects the original and explicitly approves, corrects or rejects. OCR never authenticates a document, approves KYC, changes risk or silently edits an approved profile. Feature 4 audio/AI and Feature 6 remain distinct workflows sharing approved data.

```text
DocumentUploader -> Core register -> signed conditional S3 PUT (B08 originals/<evidence UUID>)
 -> Core /uploads/{id}/complete -> exact bytes/version/hash accepted -> DOCUMENT job + outbox
 -> Publisher -> doc-q -> doc-start -> Textract StartDocumentAnalysis (return immediately)
 -> Textract SNS -> doc-result-q -> doc-result -> GetDocumentAnalysis (all bounded pages)
 -> existing mapped_candidates / reconciliation -> pending Agent decision
 -> existing explicit onboarding decision -> approved information and history
```

## Code and integration map

| File / area | Responsibility |
|---|---|
| `document_cloud.py` | Authorized signed upload, acceptance, exact source binding and original viewing |
| `document_decode.py` | Bounded page dimensions/format check from verified bytes; no local OCR |
| `document_provider_jobs.py` | Short SQL transactions, two-job admission, lease/generation, source/owner/review fencing and retained outcome |
| `document_textract.py` | Async start, collection and scheduled repair; no network calls held inside SQL transactions |
| `lambda_handlers/doc_start.py`, `doc_result.py` | Exact queue/schedule envelopes and partial-batch failure reports |
| `aws/providers.py` | Deterministic start request, version-pinned S3 source, bounded paginated results, form pairs/table relationships and geometry/confidence validation |
| `features.py`, `media.py`, `records.py` | Existing candidate/reconciliation/approval flow; deduplicate the same form/line value; bounded SQL snapshots |
| `storage.py` | Reuse the audio completion route, dispatching by the server-owned upload kind; audio path preserved |
| Frontend uploader / HTTP adapter | SHA-256 registration, existing direct S3 transport and acceptance reconciliation; local transport unchanged |
| `0006_textract_jobs.sql` | Additive private `document_provider_jobs` table/index; no changes to previous migrations |
| OpenTofu / `deploy/slices.txt` | `textract` alias selects the two existing document functions; explicit staged/active controls |

No new physical bucket, queue, API or Lambda allocation: the architecture remains21functions/11buckets/29queues/2APIs/10schedules. Enabling the alias deploys the already allocated document workers; do not remove any existing selected slice.

## API contracts

- `POST /api/v1/clients/{id}/evidence-uploads`: existing metadata plus SHA-256 (required on cloud). Returns existing upload registration with `S3_PRESIGNED` mode and a completion URL. Local registrations keep the local upload path.
- `POST /api/v1/uploads/{evidenceId}/complete`: existing completion endpoint, now dispatches AUDIO or DOCUMENT by the stored registration. Accepts optional `versionId`, otherwise discovers and verifies the exact stored version. Repeated completion returns the same accepted receipt; a different version is refused.
- `GET /api/v1/evidence/{id}/access`: current owning active Agent receives a60-second version-bound no-store original link. Approved/older review originals remain viewable by the current owner; write/processing eligibility is checked separately.
- Existing document-job, onboarding/declarations/classification and onboarding-decision routes remain authoritative. No OCR result is an approval.

## Input/output bounds

- PDF/TIFF: project limit20MiB, at most10pages. JPEG/PNG: at most10,000,000bytes to remain within AWS's10MB limit. All pages obey the existing20-million-pixel bound. Word files, corrupt/encrypted/unsupported documents are refused.
- Metadata is measured using the existing pinned Pillow/pypdfium2 versions added to the Lambda image. PDF coordinates use the existing local2.5scale convention. The actual arm64 image must be checked, not just Windows imports.
- Textract uses `StartDocumentAnalysis` with FORMS and TABLES; both are paid features. LINE text, explicit key/value relationships and table-row relationships support existing mappings. No US-only AnalyzeID assumption or new LLM is introduced.
- Complete raw text/candidates must fit the explicit24KiB cloud OCR SQL-record bound; larger extracted reviews fail visibly rather than silently truncate. Candidates retain source hash/version/page/box/block IDs. Page dimensions remain in SQL; duplicate full LINE/form/table arrays are not retained there. The original remains authoritative in S3.
- The24KiB bound applies to edited OCR records too so audit's before+after snapshot fits Data API's64KiB row limit. Cloud onboarding records do not duplicate all OCR records; views rehydrate them from authoritative OCR rows. Declarations/review metadata also have a24KiB bound. Local OCR behavior is unchanged.
- Collection is at most32provider pages/20,000blocks with a100-second collection budget and15-second SDK read timeout. Incomplete, warning, duplicate-block, invalid geometry or invalid pagination results are never accepted as successful.

AWS references: [async processing](https://docs.aws.amazon.com/textract/latest/dg/api-async.html), [limits](https://docs.aws.amazon.com/textract/latest/dg/limits-document.html).

## Durable state and failure policy

Save request JSON/token and measured page metadata before calling Textract. A lost start response retries the identical request/token; never generate a fresh token for the same saved job. Provider job ID is durable. Completion hints must arrive on the configured result queue with a valid operation, token, job ID and bucket/key matching the saved binding. The worker reads actual provider state/results rather than trusting success from a notification alone.

Recheck current active Agent ownership, accepted original, evidence version, classification, review cycle and exclusion/closed state before accepting results. A stale result cannot enroll candidates. Provider uncertainty retains admission until resolved. A stale unknown start is not replayed merely to discover whether it had started; it remains an operator-visible reconciliation case. Replays stop after six days, before the provider's seven-day token/result window expires. This can hold a slot in exceptional unknown/stale cases; use the private state and provider evidence to reconcile, never blindly clear the table or make a new job.

`doc-start-repair` and `doc-result-repair` use the existing functions and fixed scheduled modes to recover expired leases/missed completion messages. SQS failures return individual delivery IDs; existing DLQs and alarms remain. Domain failures become safe failed job states; retryable provider/transport failures retain private metadata. Outcome revisions support the existing audit repair path. The existing audit architecture's documented limitations are not solved or hidden here.

The proposed DOC-08 recovery change also picks up recently published DOCUMENT jobs waiting for their first provider claim. It lets ordinary delivery run first for one minute and checks for a free slot before scanning for waiting jobs. The 20-minute publication window limits automatic recovery of historical backlog. The same claim and provider token protect against duplicate starts if queue delivery overlaps repair. The workload plans both document recovery schedules every two minutes.

## Channel compatibility and privacy

Browser and classified email evidence converge on B08 `originals/<UUID>`, exact `acceptedVersion`, checksum and `uploads.accepted_path`. UNCLASSIFIED email attachments remain held until the existing Agent classification endpoint releases the same job. Enabling DOCUMENT can release an old backlog: inspect its count/age before activation, and recheck owner/cycle at execution. WhatsApp media remains outside this slice's supported transport.

Textract reads the private original because it must extract PII. Do not redact identity fields out of the OCR input and expect extraction to work. Originals use existing SSE-KMS, private access, ownership checks and short-lived viewing. The existing review response now includes safe queued/running/failed job receipts so its polling follows cloud OCR; original-link expiry text uses the actual capability duration. Failed/invalid originals remain preserved. Under the existing evidence-cycle policy an Agent can reject the review, explicitly reopen it and submit corrected originals; this slice does not silently replace accepted bytes. Queue bodies carry job references; logs must not contain document text, signed links, tokens or client identifiers beyond the established safe event contract. This adds no AI invocation; Feature4's separate minimization boundary remains. Synthetic data only for project testing.

## Staged deployment and activation (operator-owned; not executed here)

1. Review the branch, migrations and actual plans, including existing image identities, enabled slices/kinds, Transcribe rollout and current CSP. Use the team's established deploy role/pipeline; no credentials belong in source. The shared image updates other selected functions, so smoke-test them too.
2. The code appends `textract` to `deploy/slices.txt` while retaining core-audit,imports,channels,transcribe,reminders-kyc-notify,ai. Migration0006 runs through the existing pre-release migration stage. Initial `textract_processing_enabled`, `textract_publication_enabled` and `textract_intake_enabled` all defaultfalse: deploy two workers without processing/accepting documents. Do not change other feature switches.
3. Preserve the actual current `TRANSCRIBE_ROLLOUT` repository/environment setting. Its existing default is staged; an unrelated release must not accidentally restage already active audio. The OCR work deliberately does not replace that workflow/setting. Likewise preserve all existing publisher kinds/private settings. Resolve current manual CSP drift using the reviewed main configuration and verify public headers.
4. Verify worker image/imports, migration presence, environment references, document S3/KMS permissions, Textract notification role, SNS subscription/queue policy, scheduler grants and DLQ alarms. Measure paid FORMS+TABLES usage against the USD400 Weeks5–12 budget; no Free Tier or credits assumed.
5. Inspect pending DOCUMENT jobs, including classified channel backlog. Decide explicitly whether old synthetic jobs should run. Never reset the live demo or mutate old jobs automatically as part of deployment.
6. Activate by setting `textract_processing_enabled=true`, `textract_publication_enabled=true`, `textract_intake_enabled=true` in the actual reviewed workloads configuration used by CD (GitHub's private workloads configuration if that is the deployment source), then reviewing/applying through the team process. Publication requires both document workers, core-audit and processing. No separate OCR overlay replaces the audio or existing map settings.
7. Run a small paid synthetic passport/utility-bill canary through the real browser: registration→PUT→completion→SNS/SQS→OCR→review. Verify exact original viewing, no auto-approval, another Agent denied and existing audio/import/security workflows unchanged. Verify failure/repair/DLQ and audit evidence before claiming cloud acceptance. Extend to other document layouts and full project load/recovery checks separately.
8. Record actual AWS changes, code/image/migration identities, result and remaining work in the required deployment inventory/change log. This runbook is not an apply authorization.

## Pause / rollback / teardown

Set intake/publicationfalse to stop new browser acceptance/dispatch while processing remains on to drain/reconcile in-flight jobs. Then disable processing when safe. Keep the `textract` selection in `deploy/slices.txt`; deleting it would remove functions. Do not revert additive SQL migrations, delete provider bindings or clear DLQs to hide failures. A code rollback must remain compatible with migrations/accepted jobs and preserve other selected slices. Use the existing reviewed project-end teardown policy; no new Object Lock retention or permanent resource is introduced.

## Requested presentation cleanup

On the same branch, remove the global demo banner and the sign-in sidebar synthetic-data footer (cloud and local variants). Retain attribution and all runtime/security guards. Synthetic-only use remains the project policy documented here; this presentation change does not authorize real client data.
