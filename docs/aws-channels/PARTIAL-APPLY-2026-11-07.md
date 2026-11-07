# Shared email partial apply and SES deployment permission - 7 November 2026

Operator Console readback,7November approximately12:04Asia/Singapore: project receipt set Active; rule Disabled; TLS Required; spam/virus scanning Enabled; one S3 delivery action. Recipient and bucket/prefix values were not included in the reply. Those values, direct Lambda trigger state and current queue/DLQ counts remain pending. No setting changed during this readback; do not enable receipt or publication yet.

## Recovery checkpoint - recorded7November approximately11:59Asia/Singapore

The user supplied a subsequent recovery plan showing only foundation3SESadditions/0changes/0deletions and workloads0/1/0mail pause, then proceeded with the reviewed manual apply. The new excerpt starts inside foundation outputs and ends `deploy apply finished`. It reports `stack.inbound_email.provisioned=true`, `accepting=false` and the shared address; no pending migrations; unchanged backend image reused under `backend-82b1ffc8ea9ceb4406df91145c103375d5dc72d2`; and **workloads Apply complete:0added/1changed/0destroyed**, with the mime-q mapping disable completed. Workload `email_intake.available=false`, address empty. No SPA release is shown/needed for this IaC recovery. Fetched main remains04224fc.

The exact foundation creation/completion lines and run ID/timestamps are absent from this excerpt. Workflow continuation reports that stage did not stop the run, but an exact foundation applied-resource count is not independently asserted. Read-only Console confirmation of the active project set, disabled exact-recipient receipt rule/TLS/scan/S3raw destination is pending. Direct IAM/state/Lambda reads remain unavailable through the connector; the saved inline-policy contents were not independently read back. Prior failure below remains historical, superseded for the now-completed workload pause only. No live receiving/provider acceptance is claimed.

Before changing acceptance or queue controls, verify the paused SES configuration and mapping, inspect current queue/DLQ counts and choose an operator-controlled fictional-client canary. Retain receipt acceptance=false, email availability=false and mime-q=false until the next reviewed controlled-test plan. Existing rules/policies/objects remain; no purge or duplicate recreation. Ordinary receiving/DNS/storage/test-event costs can apply; no capacity/image/allocation change is evidenced in this recovery. The role-only permission correction is part of the operator-directed recovery, not an assistant cloud write.

---

Recorded approximately **11:43 Asia/Singapore (03:43 UTC)**; exact operation/run timestamps and GitHub run ID were not supplied. This is a curated receipt and recovery procedure, not a raw plan/state/log export.

## Source, authorization and observed outcome

The user proceeded with the reviewed paused receiving plan through the post-merge Deploy workflow. Fetched course main verifies PR37 merged as **`04224fcf6ba69552e562e6723c2d5123f2386553`**, containing correction **`ffeb316ad84badfa550f4dc8db6608be96477e38`**. Account/environment/region:426909276917/production/ap-southeast-1; IAM is global. Slices remain core-audit,imports,channels,transcribe,reminders-kyc-notify,ai,textract. No assistant direct cloud write occurred.

The supplied foundation plan was6additions/2changes/0deletions. The apply log confirms these operations completed before failure:

| Resource | Material before → completed change |
|---|---|
| `aws_route53_record.inbound_mx` | Absent → `inbox.itsag1t7.com` MX10 Singapore SES endpoint, TTL300 |
| Existing MIME bucket policy | Adds scoped SES PutObject to raw/* for this account/exact receipt rule; existing TLS deny retained |
| Existing bucket KMS key policy | Adds scoped SES GenerateDataKey*/Encrypt/Decrypt for this account/exact receipt rule |
| Existing mime-q policy | Adds S3 SendMessage for this account/exact MIME bucket |
| Existing MIME bucket notification | Adds raw/ ObjectCreated → existing mime-q |

`ses:CreateReceiptRuleSet` returned403 AccessDenied for the assumed `g4t1-crm-gha-deploy` role: no identity-based policy allows that action. Rule-set creation did not complete; the dependent receipt rule and active-set association were not reached. The workflow stopped in foundation **before migrations, images, workloads or SPA**. The mail mapping disable was therefore not applied; its last observed configuration was enabled. The prior code-release digest remains the last supplied image receipt, not a new Lambda readback. Do not describe the whole staged apply as successful or the consumer as paused.

The log says the state lock was released, but partial state bindings were not independently inspected. A fresh plan must reconcile completed operations; do not delete resources or edit state to force the old plan. New notification test events may have been emitted; their processing is not verified here. No live client message/record change or provider acceptance is inferred.

## IAM correction and scope

The operator reports no permissions boundary on `g4t1-crm-gha-deploy`. Its listed shared managed policies include `g4t1-crm-tofu-d-edge-iam`, attached to two entities; existing inline assessment read and migration permissions remain unchanged. Actual policy JSON/tags/trust were not retrieved: the AWS connector requires reauthentication.

The repository bootstrap example grants `ses:*` against SES ARNs, which does not cover receipt-management APIs lacking resource-level IAM support. This explains the failure if the live policy follows that example; the live statement itself was not inspected. AWS's [programmatic SES service reference](https://servicereference.us-east-1.amazonaws.com/v1/ses/ses.json) was queried for the named receipt operations, supported resources and conditions; [IAM Resource rules](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_elements_resource.html) explain the required wildcard for unscoped APIs.

Prepared policy: [SES-RECEIPT-DEPLOY-PERMISSIONS.json](SES-RECEIPT-DEPLOY-PERMISSIONS.json). It grants the four receipt-management actions needed by provisioning and later explicit activation/pause, and three reads needed by provider refresh. It is restricted by RequestedRegion=ap-southeast-1 and PrincipalAccount=426909276917. Resource=* is required for these APIs: IAM cannot limit this permission to only the named rule set, so it covers those receipt actions across the account's Singapore receipt configuration. It grants no deletion, IAM administration, send-email or other service action. The stack introduces no SES action execution role; S3/KMS access remains service-policy based.

Operator steps:

1. IAM → Roles → `g4t1-crm-gha-deploy` → Add permissions → Create inline policy → JSON.
2. Review/paste the complete linked JSON, then create it as `shared-email-ses-receipts-sg`. Attach it only to this deployment role; preserve existing shared managed policies and OIDC trust.
3. Keep receipt acceptance=false, availability=false and mime-q override=false in both environments. Do not enable receiving or send a canary during partial recovery.
4. Run Deploy **plan** from current main, ref/slices blank, all checkboxes unchecked. Review the actual partial-state reconciliation before another apply. If the completed operations are all recorded and no drift exists, expect foundation3additions/0changes/0deletions for the SES set/rule/active association, plus workloads0/1/0 for the mail mapping disable. Counts are expectations, not an authorization to ignore other actions.
5. After the new plan is reviewed, apply through the normal workflow. Inspect every failure before retry; this patch addresses the reported role permission, not proof of successful SES→KMS/S3 delivery. Verify the receipt rule disabled, mapping disabled, exact recipient/TLS/scan, notification/policies and queue contents before controlled activation/canaries.

No saved-policy confirmation or recovery-plan receipt has arrived at this checkpoint. The inline grant is prepared/instructed, **not claimed applied**. Another source PR/redeployment is not required to attach this manually owned bootstrap-role permission. The bootstrap documentation is corrected separately; it does not change the live role automatically.

## Verification, cost and recovery limits

Completed operations and failure are supplied workflow evidence; merge ancestry is locally verified. No live IAM policy simulation, independent state readback or notification delivery was performed. Existing mock tests50foundation/80workloads passed in the failed run, but did not test this deployment-role authorization. No local backend/UI behavior changed in this documentation/permission proposal.

Existing storage/key/queue settings remain; MX/DNS/notification operations and ordinary storage/KMS/SQS/Lambda usage can incur charges. No compute capacity or new bucket/queue was introduced. Keep resources and retained originals; no purge/rollback deletion/state rewrite. Removing a later-applied role-only inline grant revokes its extra permissions but does not undo resources. Reconcile forward using the saved paused configuration and actual plan. Record permission-save, retry, partial/failure and final verification outcomes separately.
