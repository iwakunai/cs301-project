# Document review corrections - 6 November 2026

Status: PROPOSED on `fix/document-review-issues-2026-11-06`. Implementation commit `5b58d1a`; main `8062f55ca8e56b091b04f1e12ae54473f1faee47` integrated through merge `20cd6a0`. This receipt describes local code and isolated tests, not deployed acceptance.

## Reported issues and resulting behavior

| Issue | Correction | Verification |
| --- | --- | --- |
| DOC-01 Hidden State | Client creation displays a required, initially blank State / region field instead of silently choosing Central Region. | Desktop/mobile form tests check missing-state refusal and the submitted value. |
| DOC-02 Retry count | Batch feedback gives both the cumulative saved count in the selection and the count for this attempt. Previously saved originals are not registered or transferred again. | Real uploader/HTTP adapter with a partial batch, repeated registration failure and eventual success. |
| DOC-03 Size error | Oversize feedback states the exact byte overage and selected/maximum bytes, even for a one-byte excess. | Boundary contract at 20 MiB + 1 byte. |
| DOC-04 Unsupported advice | Failed processing offers inspection and the existing reject/reopen/replacement workflow. It no longer advertises a processing retry button that does not exist. | Public receipt test checks actionable text and private-error redaction. |
| DOC-05 Candidate clutter | Pending decisions and reconciliation findings remain visible. Saved decisions and raw source locations are behind separate disclosures. | Browser visibility, saved reason and narrow-screen checks. |
| DOC-06 Payslip cells | Explicit monthly earnings columns map basic salary, allowance and gross pay separately from deductions and net pay. | Textract CELL fixtures, reversed columns, ambiguity refusal and native OCR of the reported specimen. |
| DOC-07 Earlier cycles | A read-only history section exposes retained originals, prior review reasons and saved candidate decisions. It does not satisfy the current checklist. | API ownership/reassignment, pagination, original bytes, no business-record mutation and browser navigation tests. |
| DOC-08 Waiting explanation | Queued, preparation, uncertain-start check, provider wait and collection stages have distinct copy, plus elapsed time since the original was saved. | Durable provider-state projection and browser tests; no fabricated percentage, queue position or ETA. |

DOC-08's presentation is corrected. **The cause of the reported production delay remains unconfirmed.** No queue timing, admission limit, concurrency, visibility timeout or repair schedule is changed.

## Contracts and limits

- Core adds `GET /api/v1/clients/{client_id}/onboarding/history?page=1`. Only the currently authorized owning Agent can read it. Each page has up to ten originals and ten review decisions, newest first; `hasMore` covers either list.
- History selects retained, uploaded originals excluded from the current cycle. Original access and document-job reads retain their existing authorization. Future reopen decisions record the exact newly excluded evidence IDs. Legacy originals with no recorded cycle are labelled as such; no guessed cycle or data backfill is introduced.
- Active OCR receipts add `acceptedAt` and a bounded `processingStage`. Provider IDs, raw errors and leases remain private. Local and cloud pending originals are visible while extraction is unfinished.
- `monthlyAllowance` and `monthlyGrossPay` are separate approved-fact keys. They do not become annual income, change client activation or bypass candidate approval. New table candidates retain page/quote/geometry/source links and are low-confidence proposals. No old candidate or original is rewritten.
- The local table fallback requires monthly context and explicit printed labels. A total needs a clear earnings column/header; ambiguous earnings headers or mixed currencies are refused. This covers the supplied specimen, not every payslip layout or authenticity verification.
- No schema migration, IAM permission, new worker, AWS resource, provider request or rollout setting is introduced. Backend and SPA code need the normal reviewed release. No AWS configuration or live record was changed during this task.

## Local validation

- TypeScript and Vite production build passed.
- Upload/selection contracts: 8 passed; review-model contracts: 8 passed; Transcribe upload contracts passed.
- Focused document/client/upload/staff-copy browser selection: 28 passed, 0 flaky.
- After integrating main `8062f55`: full isolated backend suite **1,334 passed, 58 skipped** (host native OCR and explicitly gated/provider/live checks); browser fixtures **109 passed, 0 flaky** across feedback, brand, cloud-security, review workspace, client, demo-capability, staff-copy, MFA, document upload/history and KYC-contact checks. A final copy/visual-capture follow-up passed the production build and all 25 document/client/upload cases.
- Release build excludes demo modules; upload, review, Transcribe and cloud-auth/token/assessment contracts passed. Tracked-file safety and its 4 negative tests passed; Compose configuration and `git diff --check` passed. These are bounded checks, not comprehensive security certification.
- Native Tesseract ran in an isolated media container with no network, read-only source/input mounts and temporary scratch storage. The reported `CL-2026-0204-Amelia-Tan/04-payslip.png` (SHA-256 `07857dccbf38d57ec075171990fd153aa8af007629b4b87032c7d4646cd479e1`) yielded SGD 6,000 basic, 500 allowance, 6,500 gross and 5,600 net, with no invented annual income. The same specimen is a regression test; it skips when the host has no Tesseract.
- Rendered client creation at 390px, document review at 390px and the saved-decisions dialog were inspected: State is visible, pending fields/findings remain visible, saved decisions/source coordinates are collapsed, processing copy wraps and history stays separate from current decisions.

Full local-stack browser scenarios, real Textract extraction/recovery and deployed Agent/Admin/cross-owner acceptance are separate checks. No AI draft was requested during this task.

## Remaining queue investigation

During a separately authorized read-only production check, correlate one synthetic job's accepted time, publication/start, durable provider state, completion event and collection time. Compare queue oldest-message age/depth, worker errors/throttles, concurrency and the DLQ. Determine whether the wait occurs before publication, before provider start, inside Textract or during collection; do not infer a capacity failure from elapsed time alone. Record safe timings and fixed error codes rather than raw originals, tokens or provider payloads. Retry/replay or capacity changes require a reviewed follow-up.
