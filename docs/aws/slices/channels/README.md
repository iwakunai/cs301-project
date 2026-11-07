# channels cloud slice (diagram F4.1) — 5 November 2026

> **Proposed shared-email release, 7 November 2026:** use [the current rollout and acceptance guide](SHARED-EMAIL-ROLLOUT-2026-11-07.md). It supersedes this dated document's single activation switch, whole-subdomain recipient, KMS grant, sender-selected document type, S3 original-access limitation, transaction shape and refusal-acknowledgement guidance. The implementation adds staged receiving, Agent guidance/origin/refusal UI and KYC-only shared Reply-To. It is not yet deployed or live-tested. The remaining text is historical evidence, not a current operator checklist.

> **Status update, 6 November 2026 (checked at `main` `53750d6`):** merged through PR #6 at `f42603e`, and `channels` is in `deploy/slices.txt`. The text below keeps its original date and scope. Current deployment status: [AWS status](../../AWS-STATUS-AND-NEXT-STEPS.md).


**PROPOSED on `feat/channels-slice` at `71098ce` (code); nothing planned, applied or run against AWS.** Branched from `feat/imports-slice` at `719e495`. Decisions: [DECISIONS.md](DECISIONS.md) (D-CH1 to D-CH5). Points for the documents-audio teammates: [DOCUMENTS-AUDIO-HANDOFF.md](DOCUMENTS-AUDIO-HANDOFF.md).

The slice turns inbound client email and signed WhatsApp test messages into interaction sources on AWS, with the same normalization, dedupe, sender binding and current-owner checks the local adapters apply. It adds no resources: `email-adapter`, `wa-adapter`, `mime-q` and its DLQ, B05, the `channel_signing` secret container and the webhook route already exist in the manifest and in OpenTofu. It gives them handlers, adds the inbound-email wiring (behind a foundation switch, off by default) and changes two function roles.

## Flow

```
Client mail ─SMTP─> MX inbox.<domain> ─> SES receipt rule (scan on, TLS required)
                                             │ S3 action, KmsKeyArn unset
                                             v
                                   B05 raw/<SES object key>  (bucket SSE-KMS, versioned)
                                             │ ObjectCreated (the one allowed S3 notification)
                                             v
                                          mime-q ──> email-adapter
                                                       │ read exact version (≤ 15 MiB)
                                                       │ topmost SES verdicts: spam/virus not FAIL,
                                                       │   DMARC pass or DKIM pass aligned with From:
                                                       │ one From: address = one client, ACTIVE Agent owner
                                                       │ Message-ID dedupe, trace-free fingerprint
                                                       v
                         one SQL transaction: EMAIL source + attachments ─> audit (in-process)
                                attachments: B08 originals/<uuid> or B06 audio/<uuid>, exact version bound
                                refusals: EMAIL_REFUSED audit (reason code, B05 object), raw MIME kept

Operator script ─HTTPS─> API Gateway POST /api/v1/channels/whatsapp (auth NONE) ─> wa-adapter
                           HMAC(key, ts + "." + raw body), ±300 s, schema, phone binding, ACTIVE owner,
                           replay with different bytes 409, media 422 ─> WHATSAPP_MESSAGE source ─> audit
```

## What changed

- **Shared intake, `backend/app/channels.py`.** The local routes (`features.email_intake`, `features.mock_whatsapp`) and both Lambdas use one module for the source record and Message-ID dedupe, phone and email binding through `client_identities`, the owner check, attachment registration, the HMAC and timestamp checks, MIME parsing, the trusted-verdict check and the trace-free fingerprint. Local behaviour is unchanged.
- **`email-adapter`.** Consumes S3 events (not the publisher's job envelope) from `mime-q`: one bounded record per message, queue ARN, bucket and `raw/` prefix checked; the S3 test event and the SES setup object are acknowledged. Refusal codes: `MESSAGE_TOO_LARGE`, `VERDICT_MISSING`, `SPAM`, `VIRUS`, `SENDER_UNAUTHENTICATED`, `SENDER_INVALID`, `MESSAGE_ID_REQUIRED`, `PLAIN_TEXT_REQUIRED`, `INVALID_MIME`, `CHANNEL_IDENTITY_MISMATCH`, `CHANNEL_CLIENT_UNAVAILABLE`, `MESSAGE_REPLAY_CONFLICT`, `CHANNEL_ATTACHMENT_LIMIT`. Other errors fail the record, so SQS redelivers (5 receives, then `dlq-mime-q`).
- **Attachments (D-CH1).** Up to 5, 10 MiB in total. Evidence IDs are derived from the B05 object (uuid5 of bucket/key/version/index), so a retry reuses its keys and `write_once` returns the stored version. Documents go to B08 `originals/`, audio to B06 `audio/`; the evidence gets `acceptedVersion` = S3 VersionId, `s3Key`, `sha256`, `attachmentStatus = STORED_AWAITING_PROCESSING`; `uploads.accepted_path` = `s3://bucket/key?versionId=…`. Unsupported format, wrong bytes, over 20 MiB or a closed review cycle refuses that attachment only (`attachmentRefusals` on the source). Jobs and outbox rows stay PENDING until documents-audio enables DOCUMENT/AUDIO.
- **`UNCLASSIFIED`.** An attachment without a supported `X-Document-Type` (all real mail) is stored as `UNCLASSIFIED`: job `WAITING_CLASSIFICATION`, outbox `HELD`, so nothing processes it. New Agent route `PUT /api/v1/clients/{id}/evidence/{evidenceId}/document-type` (`{documentType, expectedVersion}`) sets the category and releases the same job and outbox row. The onboarding view lists `unclassifiedEvidence`; the evidence tab shows a category picker above the checklist. Browsers still cannot upload as `UNCLASSIFIED`.
- **`wa-adapter`.** API Gateway REST proxy event; key from Secrets Manager (`CHANNEL_SIGNING_SECRET_NAME`), cached 5 minutes; 503 `CHANNEL_NOT_CONFIGURED` until a value of at least 32 characters exists. Dedupe key is the message ID alone (adapter `SIGNED_WEBHOOK`), as for the local mock.
- **Original access.** `GET /evidence/{id}/access` for an `s3://` original returns 409 `ORIGINAL_VIEW_UNAVAILABLE` (viewing S3 originals belongs to documents-audio) instead of a misleading integrity error.
- **Audit.** `audit.capture` takes an optional bounded `reason` code. Ingested messages are captured per revision under `EMAIL_SOURCE_INGESTED` / `CHANNEL_SOURCE_INGESTED` (as Core does); refusals as `EMAIL_REFUSED`, outcome `DENIED`, entity `raw/<key>?versionId=<v>`, stable event ID per object version, no sender, subject or body. Classification: `EVIDENCE_CLASSIFIED`.
- **IaC.** `tofu/email_inbound.tofu` (foundation, `inbound_email_enabled`, default false; `inbound_email_subdomain`, default `inbox`): MX, the stack's own receipt rule set (made active), one rule (recipients `inbox.<domain_name>`, scan on, TLS required, S3 action to B05 `raw/`, KmsKeyArn unset) and the B05 → `mime-q` notification. Scoped grants: B05 bucket policy (SES `PutObject` on `raw/*`, source account and rule ARN), KMS key statement (SES `GenerateDataKey*`/`Encrypt`, same conditions), `mime-q` queue policy (S3 from B05 only). The S3-notification guard in the deploy script and `crm-checks.yml` now allows exactly `aws_s3_bucket_notification.mime` in `email_inbound.tofu`.
- **Roles (manifest).** `email-adapter`: read B05 `raw/*`, B08 `originals/*`, B06 `audio/*`; write B08 `originals/*`, B06 `audio/*`; invoke Capture. `wa-adapter`: invoke Capture (no bucket access). The Capture grants are unused for now: the Capture Lambda has no invoke path yet, so both adapters audit in-process like Core and imports.
- **Configuration consumed:** `AWS_QUEUE_URL_MIME_Q`, `AWS_BUCKET_MIME`, `AWS_BUCKET_EVIDENCE`, `AWS_BUCKET_AUDIO`, `AWS_KMS_KEY_ARN`, `CHANNEL_SIGNING_SECRET_NAME` (all already generated by the workloads stack).
- **Operator scripts (review-only, not run):** `scripts/channels/send-test-email.sh`, `scripts/channels/send-signed-whatsapp.sh`.

## Offline evidence (5 November 2026, `feat/channels-slice` at `71098ce`)

- Backend `pytest`: 848 passed, 51 skipped (`backend/.venv`, Python 3.12.14). `tests/test_channels_slice.py` (37 tests) runs the real Data API adapter over the SQLite fake: aligned DKIM without a DMARC policy accepted; DMARC pass for an external domain; redelivery and an SMTP retry with different trace headers are duplicates; same Message-ID with different content refused; spam, virus, DKIM fail, foreign authserv-id and missing verdicts refused; a forged verdict below the SES header ignored; unaligned DKIM, two `From:` addresses and a foreign `Sender:` refused; unbound sender refused and audited once without the address; disabled owner; missing Message-ID and HTML-only mail; typed PDF and WAV bound to exact versions with PENDING jobs the publisher leaves alone; untyped and unknown-type documents `UNCLASSIFIED` and held; unsupported and wrong-bytes attachments refused alone; closed review cycle refuses only the document; transient S3 failure retried with the same evidence IDs; attachment total bound; queue/bucket/prefix checks; S3 test event and SES setup object; oversized object refused before reading; classification (Admin 403, other Agent denied, `UNCLASSIFIED` 422, stale version 409, release to PENDING, second attempt `ALREADY_CLASSIFIED`, S3 original access 409); WhatsApp good, replayed, base64 body, conflicting replay, bad/stale signature, wrong key, unbound phone, bad schema, media 422, disabled owner, missing key 503, wrong route 404, oversized 413; secret caching and an empty container. `tests/test_lambda_entry.py`: both handlers implemented, foreign envelopes refused, the Lambda image imports them and `app.features` without local heavy dependencies.
- Foundation `tofu test` (mock providers): 42 passed, including `tests/email_inbound.tftest.hcl` (off by default; subdomain, scan, TLS, `raw/`, KmsKeyArn unset; the one notification; scoped SES, KMS and queue grants). Modules: s3-bucket 8, sqs-work-queue 3, lambda-function 4 passed. `tofu validate` passes for the foundation. The guard pattern was checked against the tree (passes) and against a second notification (fails).
- `scripts/deploy.sh check` (run by the team on 5 November, outside the session sandbox): all offline checks passed, including the narrowed S3-notification guard. Workloads `tofu test`: 43 passed, 0 failed, including the new `channel_adapters_reach_only_their_prefixes`; foundation 42, modules 4, 8 and 3 passed.
- Frontend: `tsc --noEmit`, `npm run lint`, `npm run build`, `npm run test:uploads` passed. **The rendered evidence tab was not inspected** (an `UNCLASSIFIED` document only arrives through cloud email).
- Not run: the Runtime Interface Emulator image check, both operator scripts.

Not proven offline: SES receipt into the KMS-encrypted bucket with this key policy, that SES adds `X-SES-Spam-Verdict`, `X-SES-Virus-Verdict` and `Authentication-Results: amazonses.com; …` at the top of every stored message in the format parsed here, the S3 event shape and URL-encoded keys on `mime-q`, API Gateway raw-body fidelity for the HMAC, IAM, Aurora locking.

## Operator steps

The pipeline has since replaced the `--slices` commands below: `deploy/slices.txt` already lists `channels`, and a merge or manual Deploy run reads it. No in-account result is recorded for these steps. Inbound email (step 4) is still to do, by setting `inbound_email_enabled = true` in `FOUNDATION_TFVARS`.

Prerequisites: core-audit triggers on and the imports slice deployed. Deploy with `scripts/deploy.sh` from a clean checkout of the reviewed commit. Once channels is deployed, **every later `plan`/`apply` must include it**, or the plan removes the channel functions. `deploy/slices.txt` now does this by default.

1. **Workloads first, mail still off.** `AWS_PROFILE=<profile> scripts/deploy.sh plan`, then `apply`. Expect: additions for the two functions with roles, policies and log groups, the `mime-q` event source mapping, the `/channels/whatsapp` method, integration and Lambda permission, the `channel_signing` secret container; in-place image updates for the other functions (`backend/` changed). Foundation: no changes. `event_sources_enabled` is already true, so the `mime-q` trigger is live, but nothing writes to `mime-q` yet. The webhook answers 503 until step 2. Anything replaced or destroyed is a reason to stop.
2. **Signing key (M10).** `aws secretsmanager put-secret-value --secret-id g4t1-crm-prod/channel-signing --secret-string "$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"`. The value never enters state or the repository; share it only through an approved channel. Within 5 minutes (cache) the webhook accepts signed requests.
3. **Demo client.** Set one Agent A demo client's approved email to an address on the verified domain (for example `amelia.demo@itsag1t7.com`) and note its phone, through the CRM.
4. **Inbound email.** Set `inbound_email_enabled = true` in the foundation variables, then `scripts/deploy.sh plan`/`apply`. Expect foundation additions only: `aws_route53_record.inbound_mx`, `aws_ses_receipt_rule_set.inbound`, `aws_ses_receipt_rule.inbox`, `aws_ses_active_receipt_rule_set.inbound`, `aws_s3_bucket_notification.mime`, `aws_sqs_queue_policy.this["mime-q"]`; in-place updates to the B05 bucket policy and the bucket key policy. If the rule fails to create with an S3 or KMS permission error, stop: that is the unproven SES/KMS path.
5. Run the acceptance checks below. Job kinds no longer need holding back for this step: `enabled_job_kinds` is set in `WORKLOADS_TFVARS`.

## Acceptance checks to run in the account

Record each with a timestamp, request IDs, B05/B08/B06 object version IDs (not contents), the image digest and the commit SHA.

1. **Verdict headers (D-CH2 open check), first.** `scripts/channels/send-test-email.sh --from amelia.demo@itsag1t7.com`, then download that B05 object and confirm the top of it carries `X-SES-Spam-Verdict`, `X-SES-Virus-Verdict` and `Authentication-Results: amazonses.com; … dkim=pass header.i=@itsag1t7.com …`, above the sender's headers. If the format differs, stop and adjust `channels.check_verdicts` before relying on refusals.
2. The message appears on the demo client's Interactions tab as an EMAIL source with the right text; audit has `EMAIL_SOURCE_INGESTED` rows. `dlq-mime-q` is empty.
3. Re-sending with the same `--message-id` creates nothing new.
4. Sending from an address that is no client (`--from stranger.demo@itsag1t7.com`) creates nothing and leaves one `EMAIL_REFUSED` audit row with `reasonCode = CHANNEL_IDENTITY_MISMATCH` and no address.
5. `--attach statement.pdf --type BANK_STATEMENT`: the evidence is UPLOADED with a real VersionId; `originals/<evidenceId>` in B08 has that version; its DOCUMENT job is PENDING. Without `--type`: the evidence tab lists it under "Emailed documents need a category"; saving a category moves its job to PENDING.
6. From a team member's Gmail to `crm@inbox.itsag1t7.com` (address not bound to a client): refused `CHANNEL_IDENTITY_MISMATCH`, which shows DMARC/DKIM passed for an outside provider. Optionally bind it to a demo client and repeat: ingested.
7. `scripts/channels/send-signed-whatsapp.sh --client-id <id> --phone <approved phone>`: 201 and a WHATSAPP_MESSAGE source. An unsigned `curl -X POST https://api.itsag1t7.com/api/v1/channels/whatsapp` gets 401; a wrong phone 403.
8. Audit events reach B10 (audit DLQ empty; look up one `EMAIL_SOURCE_INGESTED` and one `EMAIL_REFUSED` event).

## Teardown additions

`destroy` (foundation) removes the MX record, the active-set setting, the receipt rule and rule set, the B05 notification, the `mime-q` policy and the added bucket and key policy statements. Set `inbound_email_enabled = false` and apply first if you want mail to stop before the full teardown. Received messages in B05 and channel attachments in B08/B06 are data: empty every version in runbook step 4.4 like any other bucket. The SES identity and DKIM records stay (M5). The `channel_signing` secret goes with the workloads stack (7-day recovery window).

## Known limits

- Verdict trust depends on SES always prepending its headers: the rule always scans (tested), and a message without them is refused. If SES ever omitted one, a sender-written copy would be the topmost. Check 1 confirms the format once.
- Any principal allowed `ses:SendEmail` on the identity (including `notify-worker`) can produce mail that passes the sender rule for an `@itsag1t7.com` client: fine for synthetic demo clients only.
- DKIM alignment is relaxed by suffix (`d=example.com` aligns with `mail.example.com`), without a public-suffix list.
- HTML-only mail is refused (`PLAIN_TEXT_REQUIRED`); most clients send a plain-text part.
- An emailed original cannot be viewed on cloud until documents-audio adds S3 original access; the Agent classifies from the file name.
- A refusal whose audit capture fails is acknowledged without a record (capture never fails business work, as elsewhere). The raw message is still in B05.
- WhatsApp is the signed test webhook only (D-CH3); no Meta integration, no media.
- Classification has no undo; a wrong category is corrected through the normal review (reject the candidate, ask for a new document).
