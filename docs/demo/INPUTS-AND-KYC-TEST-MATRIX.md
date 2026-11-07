# Inputs, KYC findings and safe demo expectations

Reviewed 8 October 2026 against `backend/app/features.py`, `media.py`, `reconciliation.py`, the channel/source/worker paths, and the full selected F4–F6 brief. **Expected outcomes below are code-based cases, not a claim every row has been executed.** Review [test evidence](../project/TEST-EVIDENCE.md) for actual receipts.

## What the application consumes

| Input | Where to use it | What it actually becomes |
|---|---|---|
| Passport or identity card + proof of address, PNG/JPEG/PDF/TIFF | Owning Agent → Evidence; matching category | Private registered original → real OCR → profile candidates with quote/page/box/confidence; mandatory checklist |
| Bank statement, payslip, source-of-wealth declaration and UHNW supporting documents | Evidence with exact category | Registered supporting evidence and recognized text; not automatically verified financial facts |
| Source-of-funds/source-of-wealth text and supported declared profile fields | Evidence declarations | Recorded human declarations, deterministic comparison findings |
| Voice WAV/WebM/Ogg or microphone recording | Interactions/audio | Private original → actual Whisper transcript → normalized source → optional AI proposal |
| Manual note, synthetic email or signed mock WhatsApp | Interactions/channel sender | Normalized source, stable message identity, dedupe; allowed attachments reuse evidence/audio pipeline |
| Independent manifest/export | Admin import, completed date | Verified source bytes → account snapshots/transactions; reference JSON is not a browser arbitrary-import feature |
| Candidate/proposal/risk/contact/response decisions | Current owning Agent workflow | Authoritative versioned human decisions, tasks/review/history and separate audit |

Thirteen accepted document categories: `IDENTITY_CARD`, `PASSPORT`, `PROOF_OF_ADDRESS`, `BANK_STATEMENT`, `INCORPORATION_DOC`, `PAYSLIP`, `SOURCE_OF_WEALTH_DECLARATION`, `BROKERAGE_STATEMENT`, `PROPERTY_SALE_DOC`, `BUSINESS_OWNERSHIP_DOC`, `COMPANY_FINANCIAL_STATEMENT`, `INHERITANCE_GIFT_DOC`, `EMPLOYER_LETTER`. Categories are routing metadata, not authenticity detectors or a complete bank evidence policy. They reuse the same storage/recognition pipeline; no additional Lambda is implied.

`Scrooge-CRM-Demo-Pack/01-client-documents/<client-ID-name>/` contains each client's passport, address proof, bank statement, payslip, wealth declaration and incorporation sample. Use only the matching client's folder. Upload `04-payslip.png` as PAYSLIP and `05-source-of-wealth.png` as SOURCE_OF_WEALTH_DECLARATION; do not call them bank statements to get past a selector.

## Good, bad and boundary cases

| Selected case / input | Actual finding or refusal | Expected allowed/blocking behavior | Human role | Status/evidence scope |
|---|---|---|---|---|
| Priya's matching passport/address PNGs + complete declarations | Candidates may match; confidence depends on real OCR | Upload/recognition alone does not verify; explicit disposition of all candidates permits approval if remaining guards pass | Owning Sarah inspects originals and decides | Implemented; execute this client-specific rehearsal |
| Passport omitted or proof of address omitted | `MISSING_EVIDENCE` | Approval blocked422 | Owner obtains missing original | Implemented checklist/approval guard |
| No declared source of funds or wealth | `MISSING_SOURCEOFFUNDS` / `MISSING_SOURCEOFWEALTH`; approval `INCOMPLETE_DECLARATIONS` if submitted but empty | Approval blocked until both nonblank declarations exist | Owner records actual synthetic declaration | Implemented; naming reflects current code |
| Amelia normal address + `02-discrepancy-and-failures/amelia-conflicting-address.png` | `CANDIDATE_MISMATCH`; multiple distinct values also `CONFLICTING_DOCUMENT_VALUES` | Accepting inconsistent same-field candidates blocks with `CONFLICTING_CANDIDATES`; reject/correct independently | Sarah explains current vs old address and candidate reasons | Implemented deterministic review, not fraud certification |
| OCR candidate confidence below85% | `LOW_CONFIDENCE` when not also mismatch; mismatch flag otherwise and low-confidence boolean retained | Candidate remains `PENDING_REVIEW`; explicit accept/reject/correct required. Colon-free/vertical labelled layouts are capped conservatively at80%; repeated labelled values also require inspection. Low confidence is not an automatic rejection | Owner compares quote/box to original | Implemented; no supplied image guarantees this confidence; use actual observed provider result |
| Duplicate exact document bytes registered as separate evidence IDs | `DUPLICATE_DOCUMENT_BYTES` via matching source SHA-256 across active jobs | Surface duplicate-original finding; it is not proof of two independent supporting documents or automatic fraud. No approximate-text-match promise | Owner inspects originals/dispositions | Implemented deterministic flag; use final test receipt after validation |
| Blank/unreadable labelled profile extraction | May yield no mapped candidates; no approved-profile value is fabricated | Do not infer authenticity or complete extraction from zero candidates; inspect original | Owner | Bounded typed mapper; extraction accuracy still depends on originals/provider |
| Declaration `Employment salary`, document labelled `Source of funds: Property sale` | `DECLARATION_SOURCE_MISMATCH` | Finding requires explanation; it is not independently an automatic blocking fraud score. Review acknowledgement records finding codes | Owner resolves/dispositions with reason | Structured source-category evidence and typed comparisons implemented; explicit label comparison remains one finding |
| Lucas ownership/company financials; Daniel brokerage/employer letter; Priya estate distribution; Amelia property sale in `07-uhnw-scenarios/` | Typed financial/date/ownership candidates and raw OCR/supporting evidence | Human inspection allowed; no automatic net-worth/inheritance/property authenticity calculation | Relevant owner | Bounded typed extraction/reconciliation implemented; exhaustive financial extraction and evidence legitimacy checks remain outside current acceptance |
| `corrupt-document.png` or `corrupt-recording.webm` | Format/decoder failure | No fabricated successful candidate/transcript; job/error path visible | Owner corrects input | Implemented validation/provider failure; not antivirus |
| Job processing completes after owner/profile/evidence version changes | Current-owner/source/version fencing | Stale result cannot silently replace current state | Current owner retries/reviews safely | Implemented guards; specific race receipt must be recorded |
| Another Agent opens Amelia; Admin asks for monetary/evidence/AI payload | Authorization denial | No private original/money leak | Owner or permitted operational role only | Implemented role/owner guards, distinct from cloud IAM |
| Same signed/channel message ID + same payload | Existing normalized source returned | No duplicate interaction/evidence job | Owner | Implemented dedupe; changed bytes with same identity409 conflict |
| Lucas ambiguous voice memo: tomorrow/next week | Actual transcript/model may expose ambiguity; relative date has no safely invented calendar deadline | Agent must clarify; only approved task creates authoritative action | Wei Ming | Grounding/date safeguards implemented; model recall/quality still needs case evaluation |
| New proposal/recognition pending or failed | Pending/error status, no authoritative promotion | Human may use manual interaction; no fake success fallback | Owner | Actual provider async behavior implemented |
| All six factors explicitly determined/current; zero or one known point | LOW0–1, nonprovisional only when provenance/evidence/profile are current | Staff still confirms the proposal; no automatic compliance decision | Owner | Current risk-policy tests and Daniel HTTP receipt |
| Known risk factors produce2–4 points | MEDIUM; default90-day interval | Reasons, evidence links and current confirmation required | Owner | Controlled policy tests, not live sanctions screening |
| Known risk factors produce5+ points | HIGH; default30-day interval | Current staff decision/override reason; no automated adverse client decision | Owner | Controlled policy tests |
| Any factor unknown, stale or unverified profile | Provisional proposal / missing input reasons | Cannot confirm a supposedly complete LOW assessment | Owner | Scoped risk tests and actual unknown-input refusal |
| Confirm risk, then edit client, then complete | `STALE_RISK_INPUT` | Recalculate and reconfirm before completion | Owner | Implemented optimistic-version guard |
| Email accepted by Mailpit, no recorded actual response | `ACTUAL_RESPONSE_REQUIRED` at completion | Acceptance/contact does not mean client response | Owner records response linked to attempt | Implemented; local mailbox is not SES delivery feedback |
| Review on HOLD | `CANNOT_COMPLETE_ON_HOLD` | Resolve with reason before completion | Owner | Explicit HOLD/resolve implemented; adverse document does not automatically invoke HOLD |
| Response exists, but no approved evidence/current verification | `APPROVED_EVIDENCE_REQUIRED` | Completion blocked | Owner | Implemented evidence reuse guard |
| Confirmed current risk + approved evidence + actual response + no HOLD | Completed review/history/next date | Completion allowed under owner/version guards | Owner | Implemented; rehearse actual joined workflow |
| First qualifying contact then repeat attempts | One saved deadline14 days after qualifying date | Retry cannot extend anchor; local email ACCEPTED may anchor, phone/in-person requires evidence | Owner | Implemented prototype semantics; real delivery qualification needs cloud policy |
| PEP/sanctions, beneficial ownership, financial fraud, document forgery, expired identity/date checks | No supported automated rule asserted | Do not promise automatic detection/rejection; person reviews supporting documents | Owner | **Gap**, not concealed by category labels or model output |

## Interpreting the algorithm correctly

F5 reconciliation explains typed discrepancies or missing evidence. F6 uses policy `LOCAL-PROTOTYPE-2026.2`: PEP3, high-risk geography2, complex ownership2, multiple wealth sources1, material unresolved discrepancy2 and missing important evidence1. LOW0–1/MEDIUM2–4/HIGH5+ (maximum11). Defaults LOW180/MEDIUM90/HIGH30 and response14 days are configurable bounded project assumptions. Explicit boolean factors require Agent notes and current profile/evidence/input provenance; unknown is not false. The code does not independently screen sanctions/PEP lists or certify document authenticity.

F5 categories now drive required supporting evidence for employment, investment, property sale, business ownership, inheritance/gift and other sources. Typed candidates preserve original quote/page/box/hash, currency and income period. Compatible declaration amounts can produce mismatch findings; USD is not silently converted to SGD, monthly is not silently annualized, net is not silently treated as gross. Actual Daniel four-original OCR→14 approved facts is documented in F5-Runtime-Acceptance-Receipt.json. Remaining imperfect passport date/name OCR needs explicit human correction.

F5 approvals require mandatory registered originals/completed jobs, submitted nonblank declarations and decisions for every candidate. It waits for every accepted current-cycle document to have completed extraction, checks accepted candidates agree and validates typed values. It preserves F2 verification state; use the separate manual-verification command. Mismatch/low-confidence findings support review; their mere presence is not universally a hard stop after justified human disposition. Reopening creates a new review cycle and excludes old evidence from the new checklist while preserving history.

No real NRIC field is required by the clarified project scope. Identity-card evidence must remain synthetic; category support does not authorize collecting real identifiers. Raw voice/documents remain sensitive even when AI prompt text is minimized. AWS migration must separately establish Cognito/IAM/KMS/S3/provider permissions and residency.


## December 2026 audio and optional follow-ups

Use regenerated files under `Scrooge-CRM-Demo-Pack/03-voice-memos` and `03-meeting-audio`. Amelia’s progress update is 14 December 2026; the payslip is 15 December 2026. These are new synthetic future-dated inputs, not edits to already uploaded originals. Real Whisper receipts bind the revised bytes. Model omissions/category mistakes still require Agent review.

Demonstrate an explicit date recommendation, change it, then save only useful tasks. Demonstrate dismissal without entering any date and approval with zero tasks. A generic remark such as “I’ve been wondering where things stand” must not become a task; relative/tentative/multiple/invalid dates remain unresolved. Any assumed capture year is displayed for verification, never a verified meeting year.
