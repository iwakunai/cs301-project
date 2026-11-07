# Channels → documents-audio: what the channels slice hands over (5 November 2026)

> **7 November 2026 correction:** this is the original handoff, not current implementation status. Existing document/audio repositories now claim channel attachments using their exact original versions; scoped S3 original access already exists. The [proposed shared-email release](SHARED-EMAIL-ROLLOUT-2026-11-07.md) stages immutable writes outside SQL, rechecks current owner/cycle before binding, and always holds cloud email documents as UNCLASSIFIED regardless of sender headers. Rejected final bindings can leave retained staged originals; there is no compensating deletion. Offline worker-claim tests are not live Textract/Transcribe acceptance.

**For the documents-audio (Textract/Transcribe) teammates.** Written on `feat/channels-slice` before the channels handlers merge, so both slices agree on one shape. Decisions behind each point are in [DECISIONS.md](DECISIONS.md) (D-CH1, D-CH5). Nothing here is deployed. Please reply on the branch or in the team chat if any point does not fit your worker; the channels slice will adjust before merge.

## 1. One accepted state, whatever the source

Email attachments are stored by the email-adapter, not the browser. They end in **the same accepted state** as a browser upload finalized through your presigned path:

| Where | Field | Value |
|---|---|---|
| `evidence` record | `uploadStatus` | `UPLOADED` |
| | `sha256` | lowercase hex SHA-256 of the stored bytes |
| | `acceptedVersion` | existing field. Locally it is `1`; on cloud it holds the exact S3 `VersionId` string returned by the write (never `null`). |
| | `s3Key` | existing field; on cloud the real object key (below) instead of `local/...` |
| | `channelSourceId` | the interaction source the email created (existing field) |
| | `attachmentStatus` | `STORED_AWAITING_PROCESSING` until your worker picks it up (new, informational) |
| `uploads` row | `digest` | the same SHA-256 |
| | `accepted_path` | on cloud `s3://<bucket>/<key>?versionId=<VersionId>` (no new column; locally it is a file path) |

Objects:
- **Documents:** B08 (`evidence`), key `originals/<evidenceId>`, where `evidenceId` is the canonical UUID (`S3PrivateObjects` default prefix). SSE-KMS, written once (`If-None-Match: *`).
- **Audio:** B06 `audio/<evidenceId>`. The email-adapter never writes `processing/`; that stays yours (the bucket policy already denies everyone else).

**Please confirm:** the prefix you use for browser documents in B08, and that you read the version from `acceptedVersion` and `accepted_path`. If you chose differently, tell us and the channels slice will switch, so there is one shape.

## 2. The job and outbox rows already exist

Each stored attachment is registered through the existing `storage.register_upload` path, so it has:
- a `jobs` row of kind `DOCUMENT` or `AUDIO`, status `PENDING`;
- an `outbox` row, status `PENDING`.

The publisher leaves kinds outside `ENABLED_JOB_KINDS` untouched. **When your slice adds `DOCUMENT`/`AUDIO` to `enabled_job_kinds`, the publisher sends this backlog automatically**, with no migration or extra step. Your consumers therefore receive jobs that may be days old, so they must:
- re-check the current owner and that the client is not deleted (the owner may have changed since the email arrived);
- re-check the review cycle is open for documents;
- verify the exact version and digest before using the bytes, as for browser uploads.

Job payload (unchanged from local): `{"evidenceId": ..., "actorId": ..., "ownerId": ...}`. For channel attachments **`actorId` = `ownerId` = the client's owning Agent at the time of receipt**; there is no staff actor. **Please confirm** your worker accepts that, or tell us what it needs instead.

## 3. A new document type: `UNCLASSIFIED`

Real email carries no `X-Document-Type` header, so the email-adapter stores such attachments as `documentType = "UNCLASSIFIED"` (new stored value; browsers still cannot choose it). The owning Agent sets the real category before F5 review. Until then:
- its job is `WAITING_CLASSIFICATION` and its outbox row is `HELD`, so **the publisher never sends it** and your worker will not see it;
- when the Agent classifies it, the job goes to `PENDING` and the same outbox row to `PENDING`, so you receive it once, as an ordinary DOCUMENT job (one job, no second registration);
- the checklist already ignores it (it matches only `acceptedTypes`), and it has no OCR job, so reconciliation ignores it too.

Your worker only needs to keep its usual rule: process a job only when it is `PENDING`.

## 4. Things the channels slice will not do

- It never writes B06 `processing/`, never calls Textract or Transcribe, and never moves a job past `PENDING`.
- WhatsApp attachments are refused with `422` on cloud for now. Only email produces attachments in this slice.
- A document attachment to a closed review cycle is refused (that attachment only) and never stored, so you will not see it.
- It does not serve S3 originals to the browser. `GET /evidence/{id}/access` for an `s3://` original returns 409 `ORIGINAL_VIEW_UNAVAILABLE` until your slice adds scoped S3 access; please replace that check with your presigned GET (or equivalent) for both browser and channel originals.

## 5. Open questions for you

1. B08 key prefix and the version fields (§1).
2. Is `actorId = ownerId` acceptable for system-received attachments (§2)?
3. Does the `HELD` → `PENDING` release for `UNCLASSIFIED` fit your worker (§3)?
4. Who builds S3 original viewing (§4)? We assume your slice, for every original.
5. Will your browser finalize step use the same `S3PrivateObjects` helpers (`write_once` / exact-version verify)? If you add an originals-specific writer, we will switch to it.
