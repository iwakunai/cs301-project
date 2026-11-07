# Shared client email intake — 7 November 2026 (PROPOSED)

> **First live email,7November recorded12:35Singapore:** operator reports controlled plain-text email visible in the intended client sources, Awaiting review. This verifies arrival for one case, not all provider/permission/role/attachment/AI behavior. Publication remains off; PDF test pending. [Bounded receipt](EMAIL-CONTROLLED-TEST-2026-11-07.md).

> **Controlled-test activation,7November recorded12:32Singapore:** supplied workflow finished; mime-q false->true completed0/1/0, foundation outputs acceptingtrue, CRM availabilityfalse. Foundation completion lines/run SHA omitted. Prior paused destination/backlog readback passed; no real email acceptance yet. [Receipt and remaining tests](EMAIL-CONTROLLED-TEST-2026-11-07.md). Earlier paused checkpoints retain their dates.

> Operator Console readback,7November approximately12:04Asia/Singapore: project receipt set Active; rule Disabled; TLS Required; spam/virus scanning Enabled; one S3 delivery action. Recipient and bucket/prefix values were not included in the reply. Those values, direct Lambda trigger state and current queue/DLQ counts remain pending. No setting changed during this readback; do not enable receipt or publication yet.

> **Recovery checkpoint,7November recorded11:59Singapore:** supplied workflow finished and the mail consumer pause completed0/1/0, with availabilityfalse and configured foundation acceptingfalse. Exact foundation completion lines were omitted; Console SES verification is pending before controlled activation. [Receipt and remaining gates](PARTIAL-APPLY-2026-11-07.md). Live receiving remains untested.

> **Partial apply,7November recorded11:43Singapore:** PR37 merged04224fc; foundation completed MX/S3/SQS/key-policy changes then failed deployment-role `ses:CreateReceiptRuleSet`. Workloads mail pause has not applied. [Recovery and exact permission scope](PARTIAL-APPLY-2026-11-07.md). Preserve completed resources; review a fresh plan after the role correction. No successful receiving activation is claimed.

> **7 November queue precedence correction (PROPOSED):** the first provisioning plan exposed the active Transcribe profile replacing the private queue override map, so mime-q remained enabled. The new audio-only profile input preserves the mail pause. Hold the old plan; review/deploy [this focused correction](QUEUE-ROLLOUT-PRECEDENCE-2026-11-07.md) before relying on the pause control. Existing operator tfvars stay as instructed.

Implementation branch: `feat/shared-email-intake-2026-11-07`, based on freshly fetched course main `760bc9861a3dab3a6a4fc1e965cf33e2e193c6f1`. This document describes the proposed release and operator gates. It does not establish cloud deployment or live acceptance. The implementation commit and actual offline receipts are recorded in the final branch handoff; older dated channel documents remain historical evidence.

## Product contract

One shared receiving address, `crm@inbox.itsag1t7.com`, links an authenticated incoming sender to the unique saved client email and that client's current active Agent. Agents and Admins do not receive personal mailboxes. SES is not an IMAP/webmail service. An email match and transport authentication do not prove the sender's personal identity or complete onboarding/KYC.

Received messages become unapproved EMAIL sources with no automatic AI request. The Agent refreshes Interactions, prepares a draft or writes a summary, and separately reviews/approves it. Tasks, profile changes and KYC responses retain their existing explicit actions. Manual staff notes still need eight words; short real incoming replies do not inherit that composer rule. Admin content access is unchanged.

The server publishes receiving guidance only to Agents when configured available. Received email and staff-entered email notes have separate origin labels and filters; legacy messages have no invented origin. Refused attachments are visible even if none was accepted. Filenames and bounded reason codes are projected; transport metadata, raw object references and arbitrary diagnostic text are not.

Only eligible KYC contact notifications receive the configured shared Reply-To. Deletion notices do not. The worker supplies this address from server configuration, never a request field. Sending acceptance is not proof of delivery, and UNKNOWN send outcomes retain the existing no-automatic-resend behavior. A reply creates an interaction source, not a recorded KYC response.

## Supported messages and files

- Plain-text mail or multipart mail containing a plain-text body, bounded to 32,000 characters. HTML-only and bodyless attachment-only messages are refused. There is no rich-mail reader, mailbox synchronization or general reply composer in this release.
- Raw MIME is bounded to 15 MiB; at most five attachments, at most 10 MiB combined. Existing byte/format validation remains in force. Unsupported files are refused individually when the body can be accepted.
- Cloud email document attachments are always `UNCLASSIFIED`, including mail carrying `X-Document-Type`. The owning Agent selects a category before the existing DOCUMENT job/outbox is released. Audio uses the existing AUDIO pipeline and separate source. Classification never implies approval.
- Originals use deterministic immutable S3 keys and exact returned versions/digests. S3 staging happens outside SQL transactions. A final user-then-client lock rechecks sender binding, current owner, duplicate identity and document cycle before committing source/evidence/job records. A retry recovers the same receipts. A changed identity/cycle may leave an unreferenced staged original: reconcile privately; never automatically delete retained versions.
- Refused mail is acknowledged only after its bounded refusal audit and AUDIT intent are durably recorded. Persistence failures retry through the existing partial-batch/DLQ path. Ordinary post-outcome audit remains independent of successful business work.

## Configuration and stages

Keep the existing complete slice list: `core-audit,imports,channels,transcribe,reminders-kyc-notify,ai,textract`. Preserve all existing publisher kinds, rollout profiles, queue/schedule overrides and unrelated settings.

| Setting | Stack | Default | Purpose |
|---|---|---|---|
| `inbound_email_enabled` | foundation | `false` | Resource presence: MX, project receipt set/rule, active-set association, raw-MIME notification and queue grant |
| `inbound_email_accepting` | foundation | `false` | Enables the owned receipt rule without removing resources; requires presence |
| `inbound_email_subdomain` | foundation | `inbox` | Receiving subdomain |
| `inbound_email_local_part` | foundation | `crm` | Exact recipient, not a catch-all |
| `event_source_state_overrides["mime-q"]` | workloads | follows master switch | Pause/resume only the mail consumer; merge into the existing map |
| `email_intake_available` | workloads | `false` | Publishes Agent guidance and KYC Reply-To after acceptance |

Foundation exports `inbound_email_address` and `stack.inbound_email` (`provisioned`, `accepting`, `address`). Workloads fail closed with old/missing outputs. Enabling availability requires provisioned/accepting foundation metadata, the deployed email-adapter and the effective mime-q trigger enabled; blocking output preconditions reject an inconsistent plan. This is configured availability, not a health probe.

Workloads derive Core `EMAIL_INTAKE_AVAILABLE` / `EMAIL_INTAKE_ADDRESS` and notify-worker `SES_REPLY_TO_ADDRESS`. Do not independently edit Lambda environment variables. No new table, migration, Lambda, bucket, queue or API is introduced. A backend change normally updates the shared image on all 21 deployed functions; that is different from adding infrastructure.

| Stage | Presence | Accepting | mime-q consumer | Available |
|---|---:|---:|---:|---:|
| Deploy reviewed code first | false | false | explicitly paused while checking backlog | false |
| Provision receiving infrastructure | true | false | paused | false |
| Controlled acceptance | true | true | enabled after backlog review | false |
| Advertise accepted service | true | true | enabled | true |
| Non-destructive pause | true | false | false if processing also needs pausing | false |

Even the paused provisioning stage makes this project's receipt rule set active. SES allows only one active set per region, so recheck the current set immediately before apply. `inbound_email_enabled=false` is removal, not the routine pause control.

## Operator preflight — inspect before making changes

The operator reported on 7 November 2026 (Singapore): SES in `ap-southeast-1` had no receipt rule sets; `itsag1t7.com` identity was Verified, DKIM Successful/Enabled with 2048-bit signing; no MX for `inbox.itsag1t7.com`. The MIME bucket had versioning Enabled, SSE-KMS with Bucket Key Enabled and no event notifications. mime-q used SSE-SQS and its existing DLQ with max receives 5; the email-adapter's SQS trigger was Enabled. User-supplied queue-row screenshots showed 0 available / 0 in flight for both mime-q and its DLQ. The supplied SES dashboard showed Singapore Sandbox, Healthy, 200 emails per 24 hours and 1 email/second. These are operator-reported/screenshot observations, not independent API verification. No AWS setting was changed during these checks. Backlog absence is a point-in-time observation, not delivery acceptance; live permission/header/delivery checks remain open. Reconfirm at deployment time. For an outbound KYC canary while sandboxed, use a controlled verified recipient; do not request production access merely to complete this preflight.

1. Confirm the expected AWS account and Singapore region privately. In SES → Email receiving → Rule sets, inspect the active set and all existing rules. Stop for unrelated receiving configuration: activating this project set would displace it.
2. In SES → Verified identities → `itsag1t7.com`, check identity and DKIM status. In Route 53 inspect the existing hosted zone and inbound-subdomain MX. Do not change apex web/DNS records, ownership or identity resources.
3. In the MIME bucket, inspect versioning, SSE-KMS, bucket key, public-access block and existing event notifications. An existing notification requires reconciliation because the IaC notification resource owns the bucket notification configuration. Do not export raw policies/state/mail contents into an issue or chat.
4. In SQS inspect mime-q and its DLQ counts and oldest-message age; in Lambda inspect the email-adapter mapping and current image. Review any backlog privately before enabling consumption; old accepted mail can otherwise process immediately. Never purge queues as setup.
5. Inspect the current SES sending production/sandbox status, notify sender configuration, KYC notification behavior and existing failure/feedback alarms. Sandbox restrictions on outbound recipients are separate from inbound external sender authentication. Use a controlled recipient for the canary.
6. In GitHub → Settings → Environments, identify the effective `FOUNDATION_TFVARS` and `WORKLOADS_TFVARS` variables in both `plan` and `production`. The current workflow reads `vars.FOUNDATION_TFVARS` / `vars.WORKLOADS_TFVARS`, not same-named secrets; inspect repository/environment variable precedence before editing. Preserve other values and keep both environments consistent. Do not paste whole private configuration. Leave slices/ref blank, SPA/allow_destroy unchecked unless the reviewed release specifically calls for the SPA build. The workflow releases backend and SPA together on a reviewed main merge; verify both artifacts, not just source merge.

## Reviewed deployment sequence

1. Review/merge the code PR with receiving gates still off. Verify the backend image includes this change and the deployed SPA includes the guidance/origin/refusal UI. Keep `mime-q` paused until backlog review. Foundation runs before workloads in the existing pipeline, so do not enable infrastructure before the corrected adapter is deployed.
2. Configure presence=true, accepting=false and available=false. Run Deploy in plan mode from the reviewed main, complete slices preserved, no destroy permission. Expect six optional foundation resources when all were previously absent, plus scoped existing MIME bucket/key policy updates and output metadata. Review the actual names and action summary. No database, Cognito, bucket, key replacement or unrelated notification is expected; stop if present. Do not manually duplicate these resources in Console.
3. After reviewing that exact scope, run the authorized apply and verify each result. SES creation may test its S3 permissions even while the rule is disabled. A partial/failed apply requires inspection and reconciliation before retrying; never paper over it with broad IAM grants or bucket deletion.
4. Inspect the resulting MX, active project set, exact recipient, disabled rule, TLS Require, scan enabled, S3 `raw/` action, one raw/→mime-q notification and scoped policies. Receipt-action `KmsKeyArn` remains unset: it enables SES client-side encryption, which differs from bucket SSE-KMS. SSE-KMS needs the documented scoped SES `GenerateDataKey*`/`Decrypt` permissions. Do not replace this with wildcard service grants.
5. Review backlog, enable only mime-q consumption and the owned receipt rule in configuration, leave availability=false, then plan/review/apply. Reconfirm existing AUDIO/DOCUMENT consumers and publication before file canaries. Receiving may now accept mail although the UI still does not advertise it.
6. Run the acceptance matrix below with controlled fictional-client data and a real address the operator owns. Keep grading exercise clients untouched. Inspect provider logs privately and record safe stage/count/reason results, image digest, commit, timestamps and request identifiers. Do not publish message bodies, addresses or raw MIME.
7. Only after acceptance, set available=true, plan/review/apply. Expect derived Core and notify-worker environment changes (plus ordinary reviewed deployment changes). Sign out/in or refresh session capabilities, then verify the Agent guide and an eligible KYC notification's Reply-To. Keep normal staff MFA and assessment identity isolation unchanged.

## Live acceptance still required

| Check | Expected result |
|---|---|
| Saved-client sender, active owner, plain-text body | One unapproved EMAIL source for current owner; no automatic AI/tasks/KYC change |
| Actual SES stored verdict/header shape | Trusted topmost verdicts parsed; authentication failures refused; no reliance on forged sender headers |
| Another Agent / Admin access | Existing ownership/role denial preserved, including filenames and original access |
| Duplicate/replayed SMTP Message-ID | No second source/evidence/job; conflicting content refused |
| Unknown sender / inactive owner / deleted client | Durable bounded refusal; no interaction/source attached elsewhere |
| Plain text + PDF | Exact-version original opens via existing document access; UNCLASSIFIED/HELD until Agent classification; no header-selected category |
| Classify PDF and inspect document result | Existing worker processes current cycle once; candidate review remains explicit |
| Plain text + supported audio | Existing worker reads exact bound original, creates transcript for review, no automatic approval |
| Unsupported / wrong-byte / excess file | Body retained where valid; bounded per-file refusal visible, including all-refused case |
| Short real reply; HTML-only/bodyless mail | Short plain reply accepted; unsupported body format durably refused |
| Queue/S3/KMS/SQL failure | Partial retry/DLQ behavior; deterministic original recovery; no duplicate committed source or assumed cleanup |
| KYC Reply-To and response distinction | Shared address only for eligible KYC contact; received reply does not mark KYC complete; deletion notices have no Reply-To |
| UI desktop/mobile, refresh during draft | Origin/filter/refusal guidance usable; no lost draft or automatic AI request |

Offline fakes cannot establish SES verdict ordering, actual S3/KMS permission evaluation, Aurora lock behavior, provider throughput/delivery or runtime costs. Structured adapter diagnostics expose stage, counts, bounded result/error codes and safe object-reference hashes, never raw provider exception text or message content. Investigate stalled mail using queue age/depth, mapping status, stage diagnostics and refusal audit before adjusting concurrency.

## Pause, recovery and reporting

First set availability=false to stop advertising/reply instructions. Pause the owned receipt rule with accepting=false, retaining resources. If processing must stop, set only the mime-q override=false; preserve all other queue overrides. Review/apply the resulting plan. Already accepted raw objects/messages and in-flight work remain; pausing does not retract delivery or undo committed sources. Decide explicitly whether to drain or retain backlog. Do not replay or delete retained originals automatically.

Keep encrypted raw MIME/originals and existing retention/versioning policies. Each message/file adds SES, S3/versioned storage, KMS, SQS, Lambda, SQL and audit work; document/audio processing adds Textract/Transcribe and their retained outputs. No new fixed mail-server cost is introduced, but no free-tier or budget guarantee is claimed. Use measured usage/current pricing and existing budget alarms before scaling.

Record every authorized AWS change session, including partial failure: actor/authorization, timestamp/timezone, account/environment/region, material before/after settings, code/image/slices, execution result, actual verification, pending acceptance and rollback/cost/security implications. Store safe receipt summaries only. A green local test, merged PR, applied infrastructure and successful real mail are four separate checkpoints.

## Primary AWS references

- [SES receiving concepts](https://docs.aws.amazon.com/ses/latest/dg/receiving-email-concepts.html): envelope recipient routing, receiving rules and limitations.
- [SES receiving permissions](https://docs.aws.amazon.com/ses/latest/dg/receiving-email-permissions.html): scoped S3/KMS grants, including SSE-KMS permissions.
- [SES S3 receipt action](https://docs.aws.amazon.com/ses/latest/dg/receiving-email-action-s3.html): receipt-action client-side encryption versus bucket encryption.
- [SES regional endpoints](https://docs.aws.amazon.com/general/latest/gr/ses.html#ses_region): Singapore inbound endpoint.
- [SES SendEmail API](https://docs.aws.amazon.com/ses/latest/APIReference-V2/API_SendEmail.html): ReplyToAddresses and send API semantics.
