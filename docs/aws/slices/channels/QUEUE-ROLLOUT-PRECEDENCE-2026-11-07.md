# Mail queue override precedence - 7 November 2026 (PROPOSED)

Branch `fix/email-queue-rollout-precedence-2026-11-07`, based on fetched course main `68bbeaef42de75688343fd7f11a6de2e5efd398e`. No AWS operation was performed for this correction. The user's new provisioning plan was inspected, not applied.

## Diagnosis

The supplied plan correctly proposed foundation **6 additions, 2 in-place policy updates, 0 deletions**, with exact recipient, TLS/scanning and the receipt rule disabled. Workloads unexpectedly reported **no changes** despite `event_source_state_overrides = { "mime-q" = false }` in the private base settings and an earlier enabled mapping.

`scripts/deploy.sh` loads the private workload var file first, then the selected Transcribe profile. Both shipped profiles assigned the entire `event_source_state_overrides` map. OpenTofu selects the later value; it does not merge these maps. The profile's two audio entries therefore erased the mail-only pause. This was a deployment-input issue, not a Lambda failure or lost AWS change. The initial operator guidance missed this precedence.

## Correction and contract

The profiles now set an audio-only `transcribe_event_source_state_overrides` map. Its validation allows only `audio-q` and `audio-result-q`. The effective queue map merges the operator map first, then that profile map. Audio stage/activation remains authoritative for those two queues, while mail and other queue controls survive. With no profile input, the existing operator map/master fallback behaves as before. Textract's dedicated processing switch remains unchanged.

Both the event-source mappings and email-availability precondition use the same merged map. Publishing email while mime-q is paused still fails the plan. No function code, image, UI, schema, IAM permission, provider, slice, schedule or resource allocation changes are introduced. Schedule-profile map precedence is outside this queue correction; do not assume private schedule overrides are merged.

Keep the operator's current inputs in BOTH GitHub environments:

```hcl
# FOUNDATION_TFVARS
inbound_email_enabled    = true
inbound_email_accepting  = false
inbound_email_subdomain  = "inbox"
inbound_email_local_part = "crm"
```

```hcl
# WORKLOADS_TFVARS; retain all other settings/map entries.
email_intake_available = false
event_source_state_overrides = {
  "mime-q" = false
}
```

Operators do not need to add the new profile input to private tfvars; the checked-in profile supplies it. Preserve the full deployed slices and the active Transcribe/assessment rollout variables. Avoid manually toggling Lambda triggers, which would leave configuration precedence unresolved.

## Validation and release gate

New mock-provider cases exercise active/staged profiles preserving mail and other pauses, audio authority over stale audio base settings, master fallback, rejection of non-audio profile keys and rejection of advertised email while the merged consumer is paused. The actual profile files are checked for the audio-only input. The staged-profile fixture follows the shipped profile contract. Exact validation receipts are in [test evidence](../../../project/TEST-EVIDENCE.md).

This is an infrastructure-input correction; backend/browser tests are not rerun for unchanged application code. Local mocks do not establish provider/IAM/SES behavior.

Keep the old plan unapplied. Review a fresh PR plan before merging, since merging this IaC path triggers the existing automatic apply and the operator's receiving-presence settings are already prepared. Expect the reviewed foundation **6/2/0** plus a workloads **0 added / 1 changed / 0 destroyed** mail mapping disable, with other queue settings unchanged and email availability false. Actual drift can alter counts and must be reviewed. A successful apply is still paused provisioning, not live mail acceptance.

After applying, verify the owned receipt rule is disabled and mime-q mapping disabled. Recheck active regional SES set ownership before any apply. Future controlled acceptance explicitly sets receipt acceptance and mime-q true, keeps availability false through canaries, then publishes after acceptance. The change adds no fixed service cost; existing SES/S3/KMS/SQS resources and storage/processing charges remain governed by the [staged rollout](SHARED-EMAIL-ROLLOUT-2026-11-07.md). Pause retains resources and queue contents; no purge/deletion/replay is authorized.
