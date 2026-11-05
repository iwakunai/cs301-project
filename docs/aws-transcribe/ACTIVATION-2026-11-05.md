# Audio intake activation - 5 November 2026

## Latest public-policy check - 22:16 Singapore

The earlier canary succeeded while both global bucket aliases were present. A final fresh public check of / and /index.html at CloudFront SIN2-P11 no longer contained either alias. The source of this later policy drift was not verified; do not claim the console correction remains durable or that every fresh page can upload. Review/merge this matching IaC correction and inspect its subsequent deployment before repeating the canary. The saved original/transcript from the successful test remains unapproved.

## Confirmed failure

Course PR #13 merged at c198fa9. The activation below used main 4181bce, including the reminders/notification slice. The follow-up branch also incorporates main ccd27eb (AI slice PR #16); that later source merge is separate from the activation receipt.

A user-signed-in owning Agent browser session on the hosted site reproduced HTTP 503 AUDIO_UNAVAILABLE at audio registration with a published 15-second synthetic WAV. No upload registration, original S3 transfer or provider job was created by that refused request. In the signed-in Singapore console, Core TRANSCRIBE_INTAKE_ENABLED was observed as0 and Publisher ENABLED_JOB_KINDS as AUDIT,IMPORT. This is the initial staged rollout, not a media-format failure.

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

## Applied activation and live transfer diagnosis

The operator set repository Actions variable TRANSCRIBE_ROLLOUT=active. [Plan #38](https://github.com/cs301-itsa/project-2026-27T1-g4-t1/actions/runs/42037600103) was reviewed before [Apply #39](https://github.com/cs301-itsa/project-2026-27T1-g4-t1/actions/runs/42039114109). The supplied apply receipt confirms account 426909276917, ap-southeast-1, source4181bce, slices core-audit,imports,channels,transcribe,reminders-kyc-notify, no foundation changes, migrations pending:none, and exactly 0 added / 6 changed / 0 destroyed. Core intake0->1; Publisher AUDIT,IMPORT->AUDIT,IMPORT,AUDIO; both audio queue mappings and both audio repair schedules disabled->enabled. The existing backend-9175d32fe61f2a83dac93b60561cd8fbe7fe2d81 image tag was reused; its immutable digest was not separately captured. No SPA release or new permission grant occurred.

After activation, Playwright in the user-authenticated Agent session registered the published 15-second synthetic WAV with HTTP 202. Its S3 PUT was blocked by CSP before bytes reached S3: the signed host was g4t1-crm-prod-audio-426909276917.s3.amazonaws.com, while the actual page connect-src allowed only the regional audio/evidence hosts. Completion 404 ORIGINAL_UNAVAILABLE was consistent with no stored original; the first completion 404 is also a normal pre-transfer check and must not alone be treated as the final outcome. The UI retained the uncertain registration; expiry allowed a normal renewal. No accepted original or provider completion was established by these attempts.

The proposed fix adds only the exact global virtual-hosted audio/evidence bucket aliases alongside their existing regional origins in the CloudFront response headers policy. It changes no bucket permissions, CORS, handler, database or image. Playback already fetches the authorized bytes into a bounded blob, so media-src stays self/blob only. Never rewrite a signed URL or disable CSP to get a passing canary. The AUDIO publication override now also has preservation coverage for the newly merged AI publisher kind.

### Optional operator console correction

For an explicitly authorized immediate correction, CloudFront -> Policies -> Response headers -> g4t1-crm-prod-security-headers -> Edit -> Security headers -> Content security policy. Keep Origin override enabled. In the existing connect-src directive append exactly these two origins before its terminating semicolon:

```text
https://g4t1-crm-prod-evidence-426909276917.s3.amazonaws.com https://g4t1-crm-prod-audio-426909276917.s3.amazonaws.com
```

Preserve every other directive/header and the existing regional/Cognito origins; save only that policy. This is a managed-setting change: record the actual outcome and reconcile with the matching source PR. Wait until a public response contains both added origins, then reload the application document to receive its new policy. Use the existing upload recovery flow; do not force a second accepted original. A reviewed infrastructure apply is the alternative to this console edit. Because main subsequently gained AI, inspect the fresh complete plan rather than assuming another main apply changes only this header. At approximately 22:08-22:09 Asia/Singapore, the operator confirmed saving that exact policy. Public responses contained both added hosts, and the application was reloaded to receive the new document policy. This manual change was verified at canary time; the later22:16 public check above found the aliases absent again. Matching IaC review/merge and deployment reconciliation are required.

## Verification status

Before the main/AI integration and CSP correction, local follow-up workloads mock validation: 54 passed, including retention of existing non-audio kinds, old behavior with null override, stale import baseline and rejection of intake with publication off. Targeted release/Transcribe checks after integrating current main:48 passed. Updated workloads validation: 59 passed, including the exact connect-src host set, unchanged media restrictions and AI publisher preservation. OpenTofu format and validate passed. Activation and the console CSP correction are applied. At 22:09-22:12 Asia/Singapore the normal signed-in Agent flow accepted the 15-second synthetic WAV: registration 202, preflight completion 404, S3 PUT 200, final completion 200. One source progressed from Processing to Awaiting review with a delivered transcript and native segment 0.0-14.8s. Original playback loaded an authenticated blob, duration 15.321451s, readyState 4, advanced beyond 0.2s and had no media error. Approved timeline stayed 0; no summary/AI request or approval was submitted. This establishes this short-WAV owning-Agent canary only; other formats/durations/roles, duplicate event recovery, load and full provider/account acceptance are not newly verified. AWS Transcribe console job metadata was not separately read. Earlier dated implementation/planning receipts remain historical.
