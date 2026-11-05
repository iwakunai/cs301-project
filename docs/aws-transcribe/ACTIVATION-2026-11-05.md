# Audio intake activation - 5 November 2026

## Confirmed failure

Course PR13 merged at c198fa9; current inspected main is 4181bce (also includes the reminders/notification slice). The operator reports the Transcribe release was applied. Source merge alone does not prove every cloud setting or installed migration.

A user-signed-in owning Agent browser session on the hosted site reproduced HTTP503 AUDIO_UNAVAILABLE at audio registration with a published 15-second synthetic WAV. No upload registration, original S3 transfer or provider job was created by that refused request. In the signed-in Singapore console, Core TRANSCRIBE_INTAKE_ENABLED was observed as0 and Publisher ENABLED_JOB_KINDS as AUDIT,IMPORT. This is the initial staged rollout, not a media-format failure.

## Minimal correction

Activation must coordinate both audio SQS consumers, both repair schedules, AUDIO publication and Core intake. Keep all selected slices in deploy/slices.txt. A current-main active rollout can preserve the observed AUDIT,IMPORT publisher baseline by adding AUDIO; review the fresh plan before applying. The TRANSCRIBE_ROLLOUT repository Actions variable selects staged or active; unset means staged. Changing that variable alone does not update AWS: an approved main apply is required. No SPA build is required solely to enable these existing backend flags.

This follow-up also replaces the profiles' hard-coded complete enabled_job_kinds list with a nullable transcribe_publication_enabled override. Null preserves legacy enabled_job_kinds behavior exactly. A rollout override retains the known AUDIT/IMPORT baseline (including stale private AUDIT-only defaults), retains other configured non-audio kinds, then adds/removes AUDIO. It requires the corresponding deployed consumers; Core intake cannot be enabled while AUDIO publication is suppressed. This avoids suppressing the newly merged reminder/KYC/notification publishers during an audio rollout. Queue/schedule settings and unrelated handlers remain unchanged.

## Operator sequence

1. Inspect current deployed audio functions/matching SQS mappings, migration/deployment receipts, queues and repair schedules. Resolve missing resources or unexpected drift before activation.
2. Repository Settings -> Secrets and variables -> Actions -> Variables: set TRANSCRIBE_ROLLOUT to active. Do not edit secret values.
3. Actions -> Deploy -> Run workflow: branch main, mode plan, ref empty, slices empty (use the complete committed list), SPA unchecked, allow_destroy unchecked.
4. Review both stack plans. Intended audio activation updates Core intake0->1, Publisher adds AUDIO, audio-q/audio-result-q mappings Disabled->Enabled and both audio repair schedules Disabled->Enabled. No resource deletion, new permission grant or unrelated feature disable is needed solely for activation. Investigate any other changes rather than bypassing the guard.
5. After the reviewed plan and authorization, run main mode apply with the same inputs and no SPA release. Confirm the actual applied image/source/settings; do not equate a workflow's green status with provider acceptance.
6. Refresh the signed-in synthetic Agent browser, upload one short speech WAV, verify accepted original -> pending -> completed transcript, playback/timing and separate manual review. Do not approve changes to authoritative client data during this canary.
7. If it fails, retain the accepted original/job and diagnose safe status/error metadata. Stop new intake first if needed; allow result reconciliation for outstanding provider work. Do not purge queues or delete media to retry.

## Verification status

Local follow-up workloads mock validation:54 passed, including retention of existing non-audio kinds, old behavior with null override, stale import baseline and rejection of intake with publication off. Targeted release/Transcribe checks:48 passed. Cloud activation/provider success remains pending; no AWS configuration was changed while preparing this source fix. Earlier dated implementation/planning receipts remain historical.
