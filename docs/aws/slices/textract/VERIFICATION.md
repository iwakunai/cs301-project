# Textract verification

Implementation branch `keane/textract-document-processing`, base main941e33b. Results are local/synthetic unless explicitly stated otherwise. No AWS session or deployment was used.

Completed during implementation:

-22synthetic OCR tests: verified upload/finalization/viewing, current owner, duplicate result, uncertain start/idempotency, six stale-state fences, two-job admission/generation, failed/partial/warning results, result expiry, completion envelope, disabled intake, corrupt input, missed notification repair, classification handoff, PDF/TIFF page limits and paginated form relationships.
-108affected integration cases passed, including actual isolated PostgreSQL document/audio admission and generation locks, channels, cloud API and migration contracts. The SQL-backed SDK fake alone does not prove Aurora behavior; the PostgreSQL cases run in a disposable loopback database/schema.
-94provider/reconciliation/document checks passed after form/line deduplication. Earlier existing provider/transcription/Lambda regression95passed/1skip.
-Frontend TypeScript/Vite production build and existing upload, Transcribe-upload and cloud-auth contracts passed. Three isolated browser cases passed using the actual uploader/HTTP adapter with synthetic endpoints at1440/390/320px; screenshots inspected by the primary agent. This is not an independent reviewer or live browser canary.
-Foundation OpenTofu42mock tests passed; planned resource counts/storage/notification allocation remain unchanged. Final workloads run and final broad suite are recorded below when complete.

An initial broad run had1073passes/48skips and three obsolete expectations: the migration list stopped at0004, the publisher rejected DOCUMENT, and the channel test expected original viewing to be unavailable. Those assertions were updated to the new implemented behavior; the channel viewing fake remains network-isolated. The first mock workload failures likewise reflected newly explicit document staging/concurrency. They were corrected with explicit tests that retain all other workloads; no checks were disabled.

Remaining acceptance: real AWS account/quota/IAM/S3/KMS, Textract extraction accuracy on the varied demo layouts, actual SNS/SQS/recovery, live roles/approval, shared-image smoke checks, paid cost measurement and full load/failover/teardown. Do not describe local checks as these acceptances.

## Final broad / integration results

- Broad backend suite:1084passed,46skipped, one existing Mangum warning,299.58seconds, with actual disposable PostgreSQL admission/generation tests enabled. This was followed by134passing document/privacy/channel/provider/reconciliation cases after the polling response and result-role replay fix; the broad count is not claimed to include those later edits.
- Final workload OpenTofu64mock runs passed; foundation42passed. The new staging, activation, slice isolation and publisher-kind preservation checks pass.
- Final frontend TypeScript/Vite build and upload/Transcribe/review/cloud-auth contracts passed after processing-status/expiry integration. Three desktop/mobile upload cases passed with horizontal-overflow and keyboard submission checks.
- Repository guard regression4passed and tracked-file safety passed before staging newly added files; final staged scan is recorded with the delivery receipt.

The image build is a first local arm64 build of the existing FFmpeg stage plus the new PDF/image dependencies; its result is recorded separately when complete. No image has been uploaded to ECR.

## Requested UI cleanup checks

The top demo banner and synthetic-data footer were removed from workspace/cloud/local sign-in presentations. The staff-copy test now checks their absence; all3staff-copy cases and16Cognito password/MFA/recovery cases passed after removal. Final desktop workspace/sign-in screenshots were inspected. Session warnings and asset attribution remain. These changes do not authorize real-data use or alter the synthetic-only project policy.

## Final arm64 image / delivery checks

The first actual arm64 runtime check found a JPEG-specific Pillow issue (`JpegImageFile` has no n_frames). The decoder now defaults single-page images to one frame, with added PNG/JPEG regression coverage. Rebuilt image source hashes match every current application Python file. Network-disabled, read-only container checks pass: PNG/JPEG/TIFF/PDF decoding, page-count refusal, the existing WAV/FFmpeg decoder and all21Lambda handler imports. Local image ID: sha256:2a14eb8cae64b19a4ef89bcc325a4b785a52aededfea91cf5888377a75164a3a (arm64;931672858bytes). This is a local image ID, not an ECR deployment digest. No image was pushed.

Final scoped OCR/provider/privacy/reconciliation98passed; after the JPEG correction the document/Lambda check45passed/1skip. The standalone document suite includes explicit approval and SQL-size failure regression; its final result is25passed. The broad1084/46 result above retains its original point in the edit sequence. All46skips and the Mangum warning were not converted into acceptance claims.

Staged-file safety scan:957source files passed the path/common-key guard before adding the four selected synthetic screenshots. Guard regression4passed. No secrets, state, runtime databases, caches, Docker images or private configuration were staged. These guards are not a comprehensive security certification.

Screenshots inspected by the primary agent (synthetic fixtures only): [desktop upload](screenshots/upload-desktop.png), [320px upload](screenshots/upload-mobile.png), [sign-in footer removed](screenshots/sign-in-footer-removed.png), [workspace demo banner removed](screenshots/workspace-banner-removed.png). Mobile upload is vertically scrollable; controls stay readable without horizontal overflow. No independent visual reviewer is claimed.

## Latest-main integration

During implementation main advanced to8dd650a (PR18 performance work). Merge main normally, preserving the teammate's client/dashboard batching, last-sign-in/audit indexes, frontend refetch reductions and local compression. The only textual conflict is the migration-list test. Main owns0005_perf_indexes.sql; our never-applied migration is now0006_textract_jobs.sql. No deployed migration was renamed. Earlier source/image/test receipts retain their point-in-time scope; refreshed merge checks and final source identity are recorded with delivery.

Latest-main merge checks:129backend/performance/document/transcription/runtime/migration cases passed,1native-OCR skip and the existing Mangum warning;4actual PostgreSQL document/audio locking cases passed with both0005performance indexes and0006Textract schema installed. The first immediate PostgreSQL retry ran before startup completed; adding a readiness wait fixed the harness startup, and no source change was needed. Frontend build and upload/Transcribe/auth contracts passed. Rebuilt arm64 image's source hashes, all four document formats, WAV decoding and all21handler imports pass with network disabled. Updated local image ID: sha256:6f1b4df9ee01e652941d758282c596388a376eae6e9d579d8e438c93e15c5017,931680701bytes. Teammate core/database/main/dashboard/client-shell/KYC-loading/nginx files match main exactly; no overrides or reverted performance changes.
