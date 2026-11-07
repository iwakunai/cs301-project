# Cloud AI complete-source and summary recovery - 7 November 2026 (PROPOSED)

Scoped implementation on `fix/ai-cloud-source-and-summary-retry-2026-11-07`, based on main1afd740. Reviewed Core/provider admission parity, saved-task preservation, source/proposal/owner/job fences, bounded calls and PII limitations; isolated backend/browser/build receipts are recorded. No independent teammate review, deployment, live model quality or AWS security/retention acceptance is claimed. No model/IAM/infrastructure change. [Implementation, validation and remaining gates](../changes/ai-task-drafts/CLOUD-SOURCE-SUMMARY-2026-11-07.md).

# Onboarding candidate safety - 7 November 2026 (PROPOSED)

User selected only mapping safety, currency conflict preservation and accurate confidence labels. Author implementation on a fresh main6eecee6 branch; geometry/currency/legacy/score regressions and rendered desktop/mobile checks are scoped in [the contract](../changes/document-review-fixes/CANDIDATE-SAFETY-2026-11-07.md). No independent teammate review, merge, deployment, real OCR-quality or AWS acceptance is claimed. Deferred investigation findings remain deferred.

# Agent task-origin labels - 7 November 2026 (PROPOSED)

Author implementation/isolated verification from refreshed main04d5350; PR38 extraction code is already merged, deployment unverified here. This separate follow-up adds bounded public outcome/origin projection and brief Agent notices, with neutral legacy behavior and private diagnostics retained. [Contract and remaining release review](../changes/ai-task-drafts/TASK-ORIGIN-LABELS-2026-11-07.md). No independent teammate approval, merge, deployment or live UI acceptance claimed.

# Email task source spans - 7 November 2026 (PROPOSED)

Focused correction from fresh main04224fc; prior PR32 merged and observed running. Wrapped-source/quote-validation defects reproduced; no captured per-rejection reason for live objects. [Contract and actual checks](../changes/ai-task-drafts/EMAIL-WRAPPING-2026-11-07.md). Author implementation/regressions only; no independent teammate approval or new live Nova acceptance. Standard reviewed backend release, fresh unapproved draft and new safe diagnostic line remain required. No AWS IAM/model setting change.

**Status note, 6 November 2026:** dated entries below keep their original scope, and PROPOSED or local-only wording may predate a later merge. Current deployment state: [AWS status](../aws/AWS-STATUS-AND-NEXT-STEPS.md).

## Shared email intake - 7 November 2026 (PROPOSED)

Follow-up: operator's foundation plan6/2/0 matched paused receiving, but workloads no-change exposed profile/base-map precedence. Proposed audio-only profile inputs preserve the mail pause and other queue controls. Review both active/staged behavior and the new actual plan before merge/automatic apply. [Scope and acceptance](../aws/slices/channels/QUEUE-ROLLOUT-PRECEDENCE-2026-11-07.md). No cloud apply occurred for this correction.

The user's shared-email request is implemented on `feat/shared-email-intake-2026-11-07`, based on course main `760bc98`. Review focuses on sender/current-owner binding across object staging, immutable retry recovery, independent refusal durability, cloud-only UNCLASSIFIED documents, safe source projection, configured Agent availability and KYC-only Reply-To. All new receiving/publication switches default off. [Contracts and staged AWS acceptance](../aws/slices/channels/SHARED-EMAIL-ROLLOUT-2026-11-07.md). Author and delegated implementation checks do not constitute independent teammate approval. No deployment, live mail or live provider acceptance is claimed.

## DOC-01 through DOC-08 - 6 November 2026 (PROPOSED)

The eight reported document-review findings have scoped corrections and regression coverage on `fix/document-review-issues-2026-11-06`; [behavior, contracts and limits](../changes/document-review-fixes/README.md). DOC-08 now explains observed stages and elapsed time, but the production latency cause remains unconfirmed. This is the author's implementation review, not independent teammate approval. No AWS or live client change was made; review and deployed acceptance remain separate gates.
## Interaction note minimum - 6 November 2026 (PROPOSED)

Direct user request: show a minimum-eight-word hint below interaction notes and prevent short submissions. Implemented both UI and existing Core staff-source validation, preserving ownership and separate approval. Local boundary/regression checks passed; independent teammate review and deployment remain pending. [Contract and receipt](../changes/upload-experience/README.md#staff-note-minimum---6-november-2026-proposed).

## Structured AI task fields - 6 November 2026 (PROPOSED)

User-reported full-sentence titles, blank descriptions and omitted terse meetings traced through extraction, task gates, quote restoration and editor prefill. Proposed source-cited model task objects preserve generated wording and validate dates before entering the existing unselected/human-approved flow. [Evidence and limits](../changes/ai-task-drafts/README.md). Counts-only worker diagnostics support later investigation; no real model-quality, deployment or independent reviewer approval is claimed.

# Textract document slice - 5 November 2026 (merged through PR #19 at `952f5a8`; activation not recorded)

`keane/textract-document-processing` from main941e33b implements Feature5 cloud document upload/finalization/viewing, durable Textract start/result/repair, source/owner/cycle fences and existing candidate/reconciliation/human approval. Adds migration0006 and the document-only textract selection alias; preserves Transcribe, AI, reminders/KYC, channels and imports. `deploy/slices.txt` includes textract, but intake/publication/processing defaultoff. Real AWS acceptance remains open. [Integration and staged rollout](../aws/slices/textract/README.md) · [Verification](../aws/slices/textract/VERIFICATION.md).

# Custom sign-in review — 5 November 2026

- AUTH-UI-01: Cloud UI redirected away from the existing password/MFA design. Prepared custom SDK connection and shared cloud presentation, retaining hosted rollback.
- AUTH-UI-02: SDK-issued access tokens would fail the openid-only API scope. Prepared compatible method scopes plus API deployment hash; live acceptance remains open.
- AUTH-UI-03: CSP blocked the regional Cognito API. Prepared the exact Singapore origin; deployed-header verification remains open.
- AUTH-UI-04: SDK configuration initially reset the custom storage adapter. Fixed initialization order and checked actual SDK storage with synthetic browser tests.
- AUTH-UI-05: Pending SDK metadata and refresh races needed cleanup. Clear pending metadata after each transition/cancel; stale success/failure cannot replace/end a newer session. Token regression checks pass.
- Open: real Cognito pool/client/MFA/recovery/refresh/throttling, current staff mappings and deployed roles/security acceptance. [Evidence and limits](../auth/custom-sign-in/VERIFICATION.md). No independent reviewer or AWS modification is claimed.

# AI reliability review - 17 October 2026

The user authorized implementation with no model change. Semantic counterexamples, source/date coverage, private diagnostics and guarded summary-only retry have regressions. Source-based drafts are labelled and remain unapproved; metrics and schema validity do not certify semantic quality. [Scope, evidence and open gates](../changes/ai-quality/IMPLEMENTATION.md). Role lenses are not independent human approval.

# Review action hierarchy - 17 October 2026

Removed misleading mode selection and duplicate approval chrome after scoped requirements/backend/UX agent reviews. Save draft and approval stay separate; rejection moves to More actions with confirmation. Ordinary clarification does not imply a nonexistent notification/handoff pipeline. API/legacy-state compatibility, audit and approval guards remain. [Rationale and verification](../changes/uiux-cleanup/REVIEW-ACTIONS.md). Another teammate still reviews the PR; these role lenses are not merge approval.

# Agent workspace cleanup scope review — 16 October 2026

U01–U26 have implementation and regressions in [the cleanup receipt](../changes/uiux-cleanup/IMPLEMENTATION.md). Requirements retain soft deletion, distinct booking/value dates, current ownership/version guards, immutable originals and separate human approval. Public projections remove unused data across reads and writes; they do not replace authorization. Typed issue resolution replaces generic filler-note prompts for new proposals, with legacy rules preserved. Project procedures and scoped agents informed the work; no independent teammate approval or bank-policy acceptance is claimed. Review/merge and representative model/cloud acceptance remain separate gates.

# Transcript workspace scope review - 16 October 2026

Frontend-only F4 increment checked against current source/version/ownership/human-approval contracts. [Receipt](../changes/interaction-review/TRANSCRIPT-WORKSPACE.md): 51 scoped browser passes, nine isolated backend review/task passes, 24 frontend contracts and successful local/Docker builds. Query/update skills and role lenses informed the implementation; no independent reviewer approval is claimed for this increment. Source text is immutable, unknown audio intervals are not invented failures, and backend code is unchanged. Main merge remains for a teammate; no new PR is created under the user's instruction.

# Implementation review register

Review scope: received frontend and first local build,7October2026. Initial findings below refer to the **received browser mock**, before integration. The mock was useful as a UX prototype but cannot be used as backend/security evidence. Resolved statuses require actual replacement code and tests; do not treat a proposed fix or diagram as a pass.

## Received frontend findings

| ID | Severity | Evidence / before behavior | Requirement impact | Required change | Initial status |
|---|---|---|---|---|---|
| R01 | Critical | `src/auth/AuthContext.tsx` initially authenticates Agent and switches identity locally | Staff authentication/MFA and trusted identity | HTTP mode requires server session; no client-selected user privilege; demo identity switch explicitly isolated | Backend/UI integration required |
| R02 | Critical | `src/api/index.ts` supplies singleton mock for every call; all arrays/maps live in browser memory | No authoritative database, async durability, audit or implementation | Typed HTTP client with fail-closed unavailable/error state; persist domain/jobs outside browser | Backend/UI integration required |
| R03 | High | `mockClient.updateUser()` merges arbitrary `Partial<AppUser>` without caller role authorization; `disableAndReassign()` lacks actor guard | Root/Admin/Agent lifecycle restrictions | Server command allowlists, target role restrictions, Root protection and transactional reassignment | Server guard/test required |
| R04 | High | `mockClient.updateClient()` calls read-only `getClient()` then spreads arbitrary profile fields | Admin must not mutate; current owner/role/version integrity | Agent-owner-only command; immutable owner/ID/status/risk fields; conditional version update | Server guard/test required |
| R05 | High | `getInteractionJob()` returns a hardcoded successful proposal for unknown job; several child-ID methods do not bind resource to requested client | Cross-client isolation and honest job result |404 unknown; load child and check parent before read/update/result | Server guard/test required |
| R06 | High | `registerAudioUpload()` completes transcription with `setTimeout`; `queueAiJob()` uses process/browser maps and hardcoded due date | Durable bounded provider stages and grounded proposal | Save source/job before202; worker fixture explicitly labelled; restart/retry/duplicate tests; no invented deadline | Durable worker/test required |
| R07 | High | `simulateDirectUpload()` writes no actual file bytes and supplies canned OCR; synthetic S3 URLs imply cloud access | Original evidence retention/version/MIME/checksum and real upload flow | Actual local upload/retrieval, registered byte/version binding, secure bounds; do not advertise real OCR | Object adapter/test required |
| R08 | High | `recordContactAttempt()` instantly claims DELIVERED and invents a SES message ID for every channel | Notification ambiguity, deadline and actual-response semantics | Persist REQUESTED; asynchronous explicit fixture outcomes; separate response; anchor once using qualified policy | Notification/state test required |
| R09 | High | `ApiClient`/`AccountsTab` omit create-account capability | Brief Feature2 create-account requirement | Typed create-account command/form; ownership and decimal/server validation | Core/UI implementation required |
| R10 | Medium | Short timestamp/random IDs, shallow copied arrays, fixed2026 age and per-field partial validation | Unique identities, exact age, integrity and repeatability | Server UUIDs, DB constraints, normalized email/phone, actual date/birthday validation | Database/schema tests required |
| R11 | High | Inline mock `appendAudit()` contains staff names/arbitrary reason text; history ephemeral, missing several outcomes | Major actions/recommendations, before/after and PII-safe protected audit | Independent post-operation durable capture, minimized payload/retained revisions, Admin query, retry/repair and outage tests | Audit implementation required |
| R12 | Medium | `AccountsTab` uses `parseFloat` to infer zero; freshness only a seeded flag | Decimal financial integrity/fresh-authoritative closure | String/decimal display check; closure decided only by current backend balance/freshness guard | Backend/UI verification required |
| R13 | High | UI alone cannot enforce Root staff-only, Admin profile-only, Agent owner-only financial/evidence/AI/KYC rules | Original Q&A permissions | Denial at every HTTP route and worker result application; no current-owner cache as authority | Negative integration tests required |
| R14 | High | Required automated email on client-information update is absent from received mock | Q&A LCC E14 | Persist notification intent with actual change, separate asynchronous send/outcome, no send for no-op | Core/notification test required |
| R15 | Medium | Account/transaction DTO states differ from brief Deposit/Withdrawal and Completed/Pending/Failed examples | Traceable mapping to required fields | Preserve explicit domain/DTO mapping; don't silently drop failed states or reinterpret CRM as money-moving | Contract mapping required |

## Local/cloud acceptance register

| Gate | Evidence needed | Status at initial review |
|---|---|---|
| Runnable local stack | Actual API/frontend/worker startup; health; database/object persistence; fresh install steps | Implementation in progress; Docker run not yet reviewed |
| Core vertical slice | Authenticated create/read/update/account-create; wrong-owner/role/version denial; restart persistence | Implementation in progress; test output pending |
| F3 independent import | HTTP source + exact file bytes/hash/version; partial rejects; duplicate/crash checkpoint test | Pending code/test review |
| F4 real workflow | Actual retained source/upload; durable job; grounded proposal; stale and human decision tests | Pending code/test review |
| F5 real workflow | Actual bytes/original access; durable candidates; human approval and mismatch/version tests | Pending code/test review |
| F6 real workflow | Versioned suggestion, qualified deadline once, HOLD, response, expiry/completion tests | Pending code/test review |
| Audit nonrollback and recovery | Successful business commit survives capture/sink failure; retained revision repair; denied query test | Pending code/test review |
| PII coverage | Synthetic corpus; prompt/log redaction tests; restricted originals; explicit coverage limits | Pending; no real-bank compliance claim |
| Load and UI performance |1,000 monthly population sizing;100 concurrent/assumed100req/s; input/event→actual UI render timings | Not tested; small fixture performance not acceptance |
| Cloud service parity | Actual Cognito/TOTP/IAM/OAC/DataAPI/S3/provider/SQS/SES/adapters | Deployed; in-account acceptance incomplete |
| HA/backup/recovery | Two-AZ AWS failover and restoration evidence; timestamps/RTO/RPO/data verification | Not tested |
|21/11/29 baseline allocation | IaC deployment/resource inventory matching manifest and chosen policy | `tofu/` defines the allocation and offline tests assert the counts; live inventory not recorded |
| Cost ceiling | New measured usage/retention, paid Calculator inputs/screenshots, USD400 total | Historical report; latest implementation not repriced |
| Teardown | Scoped IaC ownership, guarded local reset, no-retention AWS cleanup and residual inventory | Plan only; no cloud deletion run |

The17 remaining policy/deployment gates and media/runtime/security selections in the current architecture are not silently resolved by starting this implementation. In particular SQL grants/KMS/secrets, risk/contact/deletion/freshness policies and deployment tuning need explicit recorded selections and tests.

## Actual new source review, before integration test acceptance

The review inspected the new `backend/app/db.py`, `records.py`, `auth.py`, `jobs.py`, `core.py`, `features.py`, `storage.py`, `audit.py`, seed and feature test code while they were being integrated. The following are actual source observations, not a runtime pass:

- SQL-backed records/revisions, sessions, credentials, jobs, leases/outbox, uploads and idempotency now exist. PostgreSQL and isolated-test SQLite are explicitly different local adapters. The generic record store is an initial local schema; it does not yet establish the complete canonical domain/table design or Data API parity.
- Password hashing, TOTP verification/replay tracking, HttpOnly session cookies, CSRF, current active staff and owner/role checks are now server code. Local fixture credentials and unencrypted local HTTP cookies must remain local-only; real Cognito/OAuth2/TOTP is still pending.
- Core commands now use strict input models, UUIDs and expected versions. Account creation/closure routes and database-owned client operations exist. Unverified client creation was corrected to INACTIVE, with manual verification activating it.
- F4–F6 now use persistent child IDs and explicit version/current-parent guards. Unknown job/proposal no longer returns a fabricated success. Human review remains separate from machine candidate generation.
- Local object registration accepts actual bounded bytes, checks declared MIME and header signature/size, binds a SHA256 and rejects a second accepted upload. Authenticated original reads verify the retained digest. This is not a full parser, malware scanner, encryption-at-rest or versioned S3 security proof.
- AI is an explicitly labelled deterministic extractive fixture, with pattern-masked text and no invented client field updates or tasks. Document output is explicitly labelled a zero-confidence fixture derived from synthetic profile values: **no OCR ran**. Audio cannot be called real transcription. F4 AI value/quality and F5 extraction/reconciliation completeness remain provider/feature acceptance gates.
- A local email acceptance is not SES delivery or an actual client response. The local email acceptance policy deliberately does not anchor the KYC response deadline. Human qualifying contact evidence anchors once. Deadline/cycle policies remain prototype selections, not bank policy.

An independent `backend/tests/test_security.py` was added for actual HTTP session/CSRF/role/owner/unknown-resource/stale-version/duplicate-identity/concurrent-update/inactive-before-verification tests, then expanded for actual audit outage, PII, no-op and stale notification findings. Its final scoped result is recorded below.

### Additional findings escalated during new code integration

| ID | Severity | Finding | Required action / honest limitation |
|---|---|---|---|
| N01 | High | PostgreSQL concurrent identity creates need database uniqueness; scanning JSON records alone is insufficient | Add normalized email/phone uniqueness and verify duplicate creation; SQLite serialization is not PostgreSQL race proof |
| N02 | High | Current-owner authorization can race with parent reassignment before child writes | Lock/conditionally bind the authoritative parent on writes and worker application; test concurrent reassignment in PostgreSQL |
| N03 | High | Independent normal audit IDs and revision repair IDs initially differed, risking duplicate repair events and lost original time/lineage | Correlate retained revision/capture identity, preserve source timestamp and filtered before/after semantics; no full recovery claim until tested |
| N04 | Medium | Frontend HTTP method/field names initially disagreed with actual F5/F6 routes | Reconcile PUT/POST and documentType naming; run browser against actual API |
| N05 | High | Actual upload PUT needs CSRF but new XHR initially only sent registration MIME headers | Send same-origin CSRF; never forward it to an external S3 origin; test real browser upload |
| N06 | High | F5 candidate overrides initially bypassed Core validation, and refreshed body versions could hide a stale AI baseline | Share Core field validation; compare proposal baseline client/source versions as well as current request versions |
| N07 | High | Actual HTTP-created revisions initially had `actor_id=NULL`; synchronous auth dependency ContextVar updates did not reach the endpoint's separate worker context | Set actor context in the actual command execution context or pass it explicitly; preserve actor for repair; independent HTTP test initially failed |
| N08 | High | An unexpected capture-adapter exception escaped middleware after a successful client commit, replacing the successful response | Catch dispatch failure around independent capture; preserve201/200 domain result; independent outage test initially failed |
| N09 | Medium | No-op client update initially incremented version and queued a notification despite Q&A LCC E18 | Compare normalized business fields before saving; suppress change audit/notification; independent no-op test initially failed |
| N10 | High | Queued notification initially performed SMTP after the client was reassigned | Check queued/current owner, actor, version and current contact state before the external side effect; independent stale-owner test initially failed |
| N11 | High | Audit criticalChanges initially persisted raw client first/last names | Filter sensitive before/after values, retain changed field/source revision metadata and keep exact business values under separate restricted access; independent PII test initially failed |
| N12 | High | Unexpected worker capture failure initially turned a completed job back into PENDING | Separate audit dispatch errors from domain job failure/status; independent completed-job outage test initially failed |
| N13 | Medium | Optional `+` phone representation initially bypassed the database's duplicate-identity guard | Apply one canonical phone representation to validation, unique DB projection and signed-channel lookup; independent normalized-duplicate test initially failed |

These findings were sent to the Core, feature and frontend owners. Current source and independent runtime checks confirm N04/N05 HTTP/upload adapter corrections in source, and N07–N13 guard/outage/PII/normalization corrections in the tested local scope. N01 database identity uniqueness exists; the independent suite verifies it on SQLite, while PostgreSQL race acceptance remains separately scoped. N02 current parent locking exists in the updated PostgreSQL authorization path; simultaneous SQLite updates passed, but a complete PostgreSQL reassignment race matrix was not executed by this reviewer. N03 ordinary HTTP revisions now share a stable capture identity and original actor/time, but full late-commit/retention/repair/no-loss acceptance remains open. N06 baseline/version and shared schema corrections are visible and tested by the feature owner; this reviewer did not rerun that owner's full provider/domain suite. No independent source reviewer has approved code merely because an owner said it was fixed.

### Independent test receipt

Final independent run: `../.venv/Scripts/python.exe -m pytest tests/test_security.py -q` from `crm/backend` **passed19 tests in9.06seconds**, with one Starlette/httpx dependency deprecation warning. This is actual isolated SQLite/TestClient evidence, not PostgreSQL/Docker/browser/AWS verification.

The tests cover anonymous/forged identity denial, password/TOTP and replay, CSRF, Agent staff/cross-owner denial, Admin profile-only/no money or sensitive feature access, Root protection, browser recovery/owner field rejection, stale writes, unknown jobs/proposals, normalized unique email/phone, a simultaneous update race, INACTIVE→manual-verification→ACTIVE, actual retained actor lineage, independent HTTP/worker capture outages, no-op suppression, stale-owner notification suppression before SMTP and removal of client names from audit payloads.

Earlier tests actually found failures N07/N08/N09/N10/N11/N12/N13. They were reported, corrected by the code owners and rerun; the final pass supersedes the earlier failing snapshot for this bounded scope. No failing test was removed to achieve the pass. Source/Docker/browser/provider/HA/load acceptance remains separate.

## Current bounded implementation verdict

**Pass for the independently tested local authorization/integrity/outage scope. Not an AWS migration or whole-project final approval.** The received browser-only mock has been replaced by actual Core/database/session/object/job/worker code and a typed HTTP client. F1–F6 workflow code now exists, with manual evidence review and candidate decisions kept explicit. New F4 MIME intake and signed mock-channel handling, reminder dispatch and KYC due/expiry methods were reviewed in source; the signed adapter now binds sender through the unique approved phone projection, checks claimed client, deduplicates provider message identities globally and retains its system actor. These remain local adapters, not SES receipt rules or a real WhatsApp integration.

The following remain required before claiming the whole project ready for AWS:

- Actual provider adapters and quality evaluation: deterministic extractive text is not an AI model; synthetic zero-confidence candidates are not OCR; the audio fixture is not transcription. Full SOW/SOF declaration reconciliation also needs accepted feature evidence.
- Complete schema/migration/indexing and pagination validation for the20–40k client population; generic JSON record projections and Python-side scans are a local foundation, not proved performance acceptance.
- All remaining policy/deployment gates, permitted SQL/KMS/secret allocations, IAM/event/provider boundaries, real Cognito MFA and source SigV4/S3/Data API behavior.
- Cloud failover/backup/restore, measured end-to-end browser performance/load, PII coverage beyond regex fixtures, real provider completion/recovery and latest paid cost/teardown evidence.
- Final integrator's exact Docker/PostgreSQL/browser results, including real uploads, mail and restart persistence, recorded separately. This review does not adopt an uninspected screenshot or another reviewer's run as its own evidence.

## Source receipt

Read actual received `frontend/src/auth/AuthContext.tsx`, `api/index.ts`, `api/mockClient.ts`, `api/types.ts`, domain types and client/account feature screens. Read current shared context/ledger/resume, local-build skill, D/E/M/K/C dossiers, shared delivery/test contracts, fixed resource manifest and retained requirement/Q&A extracts. Directly opened original project DOCX and full Q&A workbook in the synced CS301 Project folder; confirmed **UM E5/E8, TM E15, LCC E7/E8/E15 and NF E7**. R09 comes from the brief's Feature2 Create Account action; R14 comes from LCC E14. No complete original lecture/rubric pass, new diagram visual pass, cloud deployment, production security or load pass is claimed.

# Staff authentication review - 17 October 2026

[Implementation and role/evidence coverage](../auth/auth-2fa/IMPLEMENTATION.md). Shared account locks replace the IP+email failure boundary and stale counter reads; lifecycle changes revoke pending authentication. Separate investigation, test and candidate-review workstreams identified and corrected concurrent initial enrollment, outstanding reset links after factor replacement, and stale recovery-method UI state. Existing role/ownership/current-staff and independent audit semantics remain. These scoped assistant reviews are not teammate approval, cloud acceptance or bank security certification.
