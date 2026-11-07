# channels cloud slice — decisions (5 November 2026)

**Decided, not implemented.** Recorded on `feat/channels-slice` (branched from `feat/imports-slice` at `719e495`) before any handler code. No AWS change. The channels slice (`email-adapter`, `wa-adapter`) is next in the documented order ([OPENTOFU.md](../../OPENTOFU.md) step 5). Implementation, tests and the slice README follow on this branch.

## D-CH1 Channel attachment storage (shared upload function)

**Context.** Nothing on GitHub decides the cloud upload function. On 5 November: no Textract or Bedrock branch was pushed; open PR #4 touches no upload code; the unmerged `aws/migration` plan only sketches the browser path (presigned PUT → S3 event → finalize exact version). Today `storage.accept_channel_attachment` writes channel attachments to the local filesystem. Teammates are building the documents-audio slice (Textract) in parallel.

**Decision.**
1. Channel attachments use one server-side function, `store_channel_attachment(conn, owner, client_id, metadata, data, source_id)`. On cloud it writes the bytes once (`S3PrivateObjects.write_once`) to B08 (`evidence`, documents) or B06 `audio/` (audio), keyed by the server-created evidence UUID, and binds the returned exact **VersionId** and **SHA-256** on the evidence record and its `uploads` row. Locally it keeps today's filesystem behaviour.
2. The browser presigned path (`upload_url` → S3 PUT → finalize) belongs to the documents-audio slice. **Both paths must end in the same accepted state**: the evidence record has `uploadStatus = UPLOADED`, `sha256` and an exact bound version, and the `uploads` row holds the same version and digest. Document and audio workers then read one shape, whatever the source.
3. Until the documents-audio consumers are deployed, email attachments are stored and bound, and their DOCUMENT/AUDIO job and outbox row are registered as today, but **nothing is sent**: the publisher leaves kinds outside `ENABLED_JOB_KINDS` PENDING. The evidence carries `attachmentStatus = STORED_AWAITING_PROCESSING` with a visible notice. When documents-audio enables those kinds, the publisher sends the backlog with no extra step (decided 5 November 2026). The job payload is the existing `{evidenceId, actorId, ownerId}` with `actorId = ownerId` = the client's owner, to be agreed with the documents-audio teammates. The original MIME also stays in B05, so nothing accepted upstream is lost.
4. WhatsApp attachments are **refused with 422** on cloud for now: the manifest gives `wa-adapter` no bucket permission. The sender gets a synchronous refusal, so no accepted message is dropped.

5. Attachments without a supported `X-Document-Type` (all real mail) are stored with a new document type `UNCLASSIFIED`, not the local `BANK_STATEMENT` default (decided 5 November 2026). The owning Agent sets the category before F5 review; reconciliation and the checklist ignore `UNCLASSIFIED` evidence until then. This adds a DocumentType value, an Agent route and a UI control, so it follows the AWS-MIGRATION maintenance rule for endpoint, upload type and UI changes.
6. A document attachment to a closed review cycle (`ensure_document_review_open`) refuses that attachment only, with a recorded reason; the message itself is still ingested.

**Must not break.** Exact-version binding and digest checks (AWS-MIGRATION stage 3, S3 row). The F5 review-cycle lock (`ensure_document_review_open`) for document attachments. Current-owner checks. The browser never writes processing prefixes.

**Coordinate.** Share this record with the documents-audio teammates before either side merges, so there is one registration shape and no second S3 path.

## D-CH2 Inbound email sender trust

**Context.** A `From:` header can be forged. Today nothing checks the sender of inbound mail: locally, `features.email_intake` is a staff-authenticated MIME paste. SES receiving computes SPF, DKIM, DMARC, spam and virus verdicts for each message.

**Decision.** `email-adapter` accepts a message only if all of these hold:
- DMARC passes, or DKIM passes for a domain aligned with the `From:` domain;
- the SES spam and virus verdicts are not FAIL;
- the `From:` address matches exactly one client in `client_identities.email` (the sender alias), and that client's owner is an ACTIVE Agent.

Any other message is refused and acknowledged; the raw message stays in B05. SPF alone is not enough, because it checks the envelope sender, not `From:`.

**Where refusals go (decided 5 November 2026).** Audit only: an `EMAIL_REFUSED` event with a bounded reason code, the bucket, key and exact B05 version, and a `stable_event_id` derived from them. The sender address is not in the event. No new table and no UI.

**Trusted verdicts.** Verdicts come from the headers SES adds to the stored MIME. Only the topmost `X-SES-Spam-Verdict`, the topmost `X-SES-Virus-Verdict` and the topmost `Authentication-Results` whose authserv-id is SES's are trusted, because a sender can add copies further down. If any is missing, the message is refused. `From:` is parsed with `email.utils.getaddresses` and lowercased; more than one address, or a `Sender:` on a different domain, refuses the message.

**Duplicates.** Message-ID dedupe fingerprints the message without trace headers (`Received`, `X-SES-*`, `Authentication-Results`, `Return-Path`). An SMTP retry that SES stores as a second object is then a duplicate, not a `409` conflict.

**Known limit.** Any principal allowed `ses:SendEmail` on the `itsag1t7.com` identity, including `notify-worker`, can produce mail that passes this rule for an `@itsag1t7.com` demo client. Acceptable for synthetic demo clients only; real clients would use external domains.

**Open check.** Confirm with one test message that the verdicts are present in the stored MIME (the SES-added headers) before relying on them.

**Demo.** SES sends from any address on the verified domain `itsag1t7.com`. A demo client whose approved email is such an address (for example `amelia.demo@itsag1t7.com`) can send through `sesv2 send-email`, which is DKIM-signed by SES and so passes this rule. The `@example.test` demo addresses cannot send mail.

## D-CH3 WhatsApp transport

**Decision.** Keep the **signed test webhook**, as decided earlier (D10 in the unmerged `aws/migration` plan): there is no Meta Business integration. `wa-adapter` serves `POST /api/v1/channels/whatsapp` and checks the HMAC, a ±300 s timestamp, replay (same message ID with different bytes) and the schema, with the key from the `channel_signing` secret (M10, value set by hand). It then binds the sender phone to the client. Until the `channel_signing` value (at least 32 bytes) is set, it answers `503 CHANNEL_NOT_CONFIGURED`. Media is refused with `422` in this slice (decided 5 November 2026). The diagram allows WhatsApp audio into B06 `audio/`, so this is a recorded interim deviation, and `wa-adapter` keeps no bucket permission. An operator script signs and sends test messages. Signature and schema checks sit behind a small interface, so a later decision could add Meta's `X-Hub-Signature-256` format. C11 stays open for a real WhatsApp provider.

## Account state (checked by the team in the console, 5 November 2026)

| Item | Observed |
|---|---|
| SES receipt rule sets, ap-southeast-1 | None (empty list), so the stack can create and activate its own. |
| SES account | Sandbox; 200 emails per 24 hours, 1 email per second. |
| Identity `itsag1t7.com` | Verified; DKIM successful; no custom MAIL FROM domain. |
| Route 53 zone `itsag1t7.com` | No MX records; no TXT records (so no SPF and no `_dmarc` record). |

Consequences:
- With no `_dmarc` record, SES reports the demo mail's DMARC verdict as not passing (no policy published). D-CH2 still accepts it through its second branch: DKIM passes with `d=itsag1t7.com`, aligned with an `@itsag1t7.com` `From:` address. The adapter must read the DKIM domain, not just the pass/fail flag. Publishing a DMARC record is optional and not part of this slice.
- No MX record exists anywhere in the zone, so the receiving MX can be added without replacing anything.
- Sandbox limits are enough for the demo and the acceptance checks.

## D-CH4 Receiving address

**Decision (5 November 2026).** Inbound mail is received on the subdomain **`inbox.itsag1t7.com`**. The foundation stack adds its own MX record in the existing zone, pointing at `inbound-smtp.ap-southeast-1.amazonaws.com`. This leaves the apex (which serves the SPA) free for any later mail provider. The receipt rule accepts only recipients at `inbox.itsag1t7.com` and stores messages under the B05 prefix `raw/` (the diagram's name).

**Teardown.** The MX record, receipt rule set (and its active setting), receipt rule, B05 bucket policy, KMS policy statements, B05 → `mime-q` notification and `mime-q` queue policy are all OpenTofu resources, so `destroy` removes them, in the order the [teardown runbook](../../AWS-APPLY-AND-TEARDOWN.md) already follows. Received messages in B05 are data, not resources: like every bucket (`force_destroy = false`), B05 must be emptied of all versions in runbook step 4.4 before `destroy`. The SES domain identity and its DKIM records stay, because they are owned outside OpenTofu (M5). The runbook gets these additions when the slice is implemented.

## D-CH5 The diagram takes precedence (decided 5 November 2026)

Where the manifest, the IaC guards or this slice's plan differ from `architecture/option2-fixed-resource-baseline.drawio`, the diagram wins. For this slice:

1. **S3 → SQS for email.** The diagram's "ObjectCreated enters MIME queue" becomes one `aws_s3_bucket_notification` on B05 (`s3:ObjectCreated:*`, prefix `raw/`) to `mime-q`. It comes with a `mime-q` queue policy for `s3.amazonaws.com` (source account and B05 ARN) and the KMS grant S3 needs to send to the encrypted queue. The blanket notification guard in the deploy script's `check`, in `.github/workflows/crm-checks.yml` and in the `tofu/storage.tofu` comment is narrowed to allow exactly this notification and still fail on any other. It cannot loop, because `email-adapter` only reads B05.
2. **Email-adapter writes.** The diagram sends formal attachments to the F5 gate and audio to Raw Audio S3. The manifest row for `email-adapter` therefore gains `buckets_write = { evidence = "*", audio = "audio/*" }` with the matching KMS use. This is a permission change; resource counts are unchanged. Attachments are stored through separate `S3PrivateObjects` instances for B08 and for B06 `audio/`, not the single `AWS_PRIVATE_BUCKET`.
3. **Audit through Capture.** The diagram shows each adapter invoking Capture asynchronously (Invoke(Event)), so both manifest rows gain `invokes = ["capture"]`. The Capture Lambda's invoke path is not built yet: it handles only the REPAIR schedule, and Core and the imports workers capture in-process with `audit.capture` in a separate transaction after the business commit. The adapters do the same for now, so the grant is unused (as processor's already is). Building the Invoke(Event) path is a core-audit change for every slice, not part of this one. Update 7 November 2026: Core's `REVISION` invoke path now exists (PROPOSED, `8c44266`); the adapters still capture in-process.
