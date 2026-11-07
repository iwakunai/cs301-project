# core-audit known gaps — recorded 5 November 2026

**Update, 7 November 2026:** gaps 1 and 3 are built and PROPOSED on `feat/audit-async-capture-and-source-ip`, based on main `04d5350`, implementation commit `8c44266`; not deployed (see the 7 November entry in [AWS-MIGRATION.md](../../AWS-MIGRATION.md)); their sections below are kept as the design record. Differences from the design: the migration is `0007` (`0003` already exists), Core falls back to in-process capture when the context save or invoke is not accepted, `REPAIR` waits 5 minutes before touching a revision, and `ipSource` is recorded with the address. Gaps 2, 4 and 5 are unchanged.

These are the known shortcomings of the deployed core-audit slice (AWS-STATUS-AND-NEXT-STEPS.md §2.6). On 5 November the team chose to **record them, not fix them now**. Nothing here is implemented. Each entry gives the current behaviour, its impact, a fix design checked against the architecture diagram (`architecture/option2-fixed-resource-baseline.drawio`), the fixed manifest and the code, and what that fix must not break.

Recommended order if they are picked up later: 3 → 1 → 2 (2 needs 1's Capture event path; 3's IP needs 1's retained columns if both are done). All three change the deployed core-audit image, so acceptance checks recorded against the current image digest would need re-running.

## 1. Asynchronous audit capture is not built

**Now:** Core writes each audit event itself, in-process, in a separate transaction after the business transaction (`app/main.py` `request_boundary`). The `capture` Lambda runs only the scheduled `REPAIR` (every 15 minutes), which re-creates audit events for saved revisions that have none.

**Impact:** small. Every outcome is still audited, and repair is the safety net. It differs from Flow E ("Invoke(Event) Capture independently appends audit_outbox") and adds a few Data API calls to each request.

**Fix design:**
- After the business transaction, Core sends one `REVISION` reference per saved revision with `AuditCaptureDispatch` (`app/aws/messaging.py`, already written: references only, never request bodies). `capture` gains an event mode that loads the revision and writes the event, idempotent on the event ID.
- Reads, denials and failures stay in-process: they leave no retained fact for Capture to resolve (the manifest: "resolve only retained facts"; the diagram accepts that "unaccepted reads/auth may be unrecoverable", D03).

**Must not break:**
- The request's action name (for example `PATCH_CLIENTS`) is passed in-process today but not stored on the revision. Add a migration `0003` with nullable `action`, `request_id`, `ip_address` columns on `revision_context` (additive), and the same change to the local schema (a test compares migrations with `db.SCHEMA`).
- `AUDIT_CAPTURE_FUNCTION_ARN` is not set by OpenTofu; add it to Core's environment. The IAM grant exists (the manifest gives `core` `invokes = ["capture"]`).
- Audit rows become eventual (usually under a second). Cloud tests that read audit rows right after a request need a synchronous fake dispatcher; acceptance check 8 is unaffected.
- Failed invokes land in `capture-failure`, which has an alarm but no consumer. Repair covers revisions; the runbook must say so.

## 2. Failed sign-ins are not audited

**Now:** sign-in happens in Cognito managed login, so the CRM never sees a failed password or code. Successful sign-ins are audited by Core (`LOGIN_COMPLETE`). Nothing feeds `auth-q`, and `auth-worker` only acknowledges messages (`app/lambda_handlers/auth_worker.py`).

**Impact:** medium for a banking audit trail: failed and brute-force attempts are only in Cognito and CloudTrail, not the CRM's audit log.

**Fix design (Flow D):**
0. First, confirm in the account what CloudTrail records for a deliberate failed managed-login sign-in (event names, outcome, whether the username or `sub` is present). The diagram warns: "No complete failed-login claim; account selectors/outcomes must be tested." Do not design the parser on assumptions.
1. Delivery to `auth-q` (**team decision needed**). The diagram's route is B09 ObjectCreated → `auth-q`, but `scripts/deploy.sh check` refuses any `aws_s3_bucket_notification` ("S3 notifications are not part of the allocation; they risk self-triggering loops"), and it also blocks S3 → EventBridge, which uses the same resource. Options:
   - (a) Keep the diagram's route and change that rule deliberately: allow one notification on B09 only, to `auth-q` only, with a test that pins it. B09 is written only by CloudTrail and `auth-worker` only reads it, so this route has no self-trigger loop. Needs an `auth-q` queue policy allowing S3 from B09; the queue uses SQS-managed encryption, which S3 notifications support without a key-policy change.
   - (b) An EventBridge rule for Cognito "AWS API Call via CloudTrail" events → `auth-q`. No S3 notification, and lower latency, but each event arrives without a retained trail-file version (B09 still keeps the files for repair), and it adds a resource outside the fixed allocation. Confirm in the account that the needed Cognito events reach EventBridge.
   - (c) A scheduled `auth-worker` mode that lists new B09 objects. No notification, but it adds an eleventh schedule to the allocation.
   Recommended: (a), as the closest to the diagram, recorded as an explicit exception to the deploy check.
2. Migration `0003`: an `auth_checkpoints` table keyed by CloudTrail event ID.
3. `auth-worker`: parse S3 event messages (not the job envelope, so not `process_sqs_batch`; ignore `s3:TestEvent`); read the exact trail object version, bounded gunzip; keep only allowlisted events from this user pool; insert the checkpoint (duplicates ignored), then invoke `capture` with an `AUTH_CHECKPOINT` reference.
4. `capture` resolves the checkpoint into an audit event (staff by `sub` when present, otherwise an unknown account; CloudTrail `sourceIPAddress` as the IP). Repair also covers checkpoints without an audit event.

**Must not break:**
- Successful sign-ins are already audited by Core; take only failures and password events from CloudTrail, or successes are recorded twice. Do not invent complete-login evidence from CloudTrail.
- CloudTrail delivers files about 5 to 15 minutes after the event; failed sign-ins appear late, and the docs must say so.
- B09 holds every management event in the account; auth-worker runs per trail file and filters.
- Any of options (a) to (c) needs a foundation (or workloads) apply and an update to the deploy check or the fixed allocation, decided by the team first.
- Alternative not chosen: Cognito Plus-tier threat protection exports sign-in events with username and IP, but costs per monthly active user and departs from the diagram.

## 3. Client IP is `NOT_CAPTURED`

**Now:** `audit.capture` writes `ipAddress: NOT_CAPTURED` on cloud, because through CloudFront the source IP API Gateway sees is the edge.

**Impact:** audit rows cannot say where a request came from.

**Fix design:**
- CloudFront's `/api/*` origin sends a generated custom header (for example `X-CRM-Edge-Key`); Core has the same value in its environment.
- Core resolves the IP once per request: if the key matches (constant-time), use `CloudFront-Viewer-Address` (`ip:port`, split at the last colon, validated with `ipaddress`), source `EDGE`; otherwise use API Gateway's `requestContext.identity.sourceIp`, source `API_GATEWAY`. Never `X-Forwarded-For`.
- `audit.capture` reads it from the request context; local Compose keeps `LOCAL`. Not added to the metrics log line.

**Must not break:**
- `workloads/edge.tofu`: direct requests to `api.<domain>` bypass CloudFront and WAF ("an open item"). Trusting the forwarded header without the key would let a direct caller write any IP into the audit log.
- The key sits in OpenTofu state and Core's configuration. It is a weak secret by design: leaking it only allows a faked IP on calls that still need a valid Cognito token.
- Confirm that the managed origin-request policy in use (`AllViewerExceptHostHeader`) forwards `CloudFront-Viewer-Address`; otherwise use a custom policy.
- Optional: Core could reject direct non-`/health` calls that lack the key, closing the open item, but anything calling `api.<domain>` directly would then fail.
- One CloudFront distribution update and a new image.

## 4. Root/Admin cannot reset a staff password

**Now:** on cloud, `/users/{id}/password-recovery` returns `MANAGED_BY_IDENTITY_PROVIDER`; staff use Cognito's "Forgot your password?". `AdminResetUserPassword` is not implemented (`app/aws/cognito_admin.py`).

**Impact:** fine while staff have real inboxes. An account without an inbox, or a lost TOTP device, needs an operator to run Cognito admin commands by hand (AWS-STATUS-AND-NEXT-STEPS.md §2.2).

**Fix design:** add the Cognito call, the `cognito-idp:AdminResetUserPassword` action to Core's role (today five `Admin*` actions on the pool only), and the CRM route with audit.

## 5. Unbounded reads

**Now:** some queries load every row and filter in Python: the staff list, the provisioning duplicate check, the client list in staff departure, `GET /clients?riskBand=` (`records.py`, `core.py`), and, in the imports slice, Fetch's scan for PENDING import runs.

**Impact:** none at demo scale; matters at the stated 30,000 to 40,000 clients.

**Fix design:** SQL-side filters and keyset pagination, prioritised with the `dataApiCalls` metric under load testing.
