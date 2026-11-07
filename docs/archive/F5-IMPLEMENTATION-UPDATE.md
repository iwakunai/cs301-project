# Feature 5 implementation expansion — 8 October 2026

The governing source is the complete uploaded Feature 4–6 brief, attachment `dfb1c0e3-68f1-4e03-8676-642031dffe47/Pasted text.txt`. Distinct workflows share approved data; this change preserves Option 2 and its existing Core API/document workers. It adds no AWS services or another OCR pipeline. This is local implementation evidence, not Textract/cloud/bank-compliance acceptance.

## What now works

1. Register and upload an actual supported original through Documents / Onboarding, email or the mock chat adapter. Existing size/MIME/hash, current-owner and source-version guards remain.
2. The local Tesseract adapter reads actual bytes and proposes label-bound profile/date/identity/employment/money/company/ownership/SOW/SOF candidates. Each candidate retains the raw extracted value, normalized typed value where safely parsed, currency, confidence, page, pixel bounding box, source quote, exact hash and accepted version. Unsupported layouts remain recognizable text; no approved-profile values are invented to fill gaps.
3. The Agent records sources of funds/wealth, six optional wealth categories and bounded amounts/currency/owner/ownership percent. Each selected category adds a prototype supporting-evidence requirement. Identity and address remain required, with passport or identity card alternatives. These are project assumptions, not statutory bank rules.
4. Reconciliation identifies missing checklist evidence, missing compared fields, profile/declaration mismatch, common-applicant conflicts, exact-byte duplicates, low confidence, unparsed values, monetary/ownership discrepancy and incompatible currencies. Different document issue dates and unrelated source-specific amounts do not need to agree. A gross sale amount is distinct from net sale proceeds. Corporate profit is not received personal funds.
5. Only an explicit Agent candidate-ID decision promotes information. Ambiguous dates, unparsed money and percentages must be corrected or rejected. Ordinary profile fields still pass the existing full profile validation; extra verified facts remain separate approved onboarding information with exact candidate/original lineage. Different originals are not collapsed into one financial fact; monthly and annual income remain distinct dimensions.

## New additive contracts

`PUT /clients/{id}/onboarding/declarations` accepts `wealthSources`, one entry per prototype category, maximum six:

```json
{
  "category": "PROPERTY_SALE",
  "declaredAmount": "4000000.00",
  "currency": "SGD",
  "ownerName": "Amelia Tan",
  "description": "Gross proceeds from the declared sale"
}
```

Categories: `EMPLOYMENT_INCOME`, `INVESTMENT_PORTFOLIO`, `PROPERTY_SALE`, `BUSINESS_OWNERSHIP`, `INHERITANCE_GIFT`, `OTHER`. Optional `ownershipPercent` is bounded to 0–100; amounts are nonnegative decimal strings with a supported currency. Employment comparison uses labelled annual gross income, not net/monthly salary. Monthly base salary/net pay are separate facts; different or ambiguous periods produce UNCOMPARABLE_PERIOD rather than a guessed annualization. Plain source narratives remain supported for the existing simple demonstration; selecting a category activates its extra checklist.

Candidates add `valueType`, `normalizedValue`, `currency`, `parseIssue`, and `documentType`. Existing fields/disposition routes remain compatible. Approved `client.approvedOnboardingFacts` and `review.approvedFacts` retain `{fieldKey,value,valueType,currency,candidateId,evidenceId,sourceSha256,sourceVersion,reviewedBy,reviewedAt}`. Common full name/nationality use field keys; document-specific facts use `evidenceId:fieldKey`, with `:incomePeriod` added for income so monthly and annual gross amounts remain separate. `review.approvedWealthSources` stores Agent-reviewed categories separately from unapproved declarations. Feature 6 may reuse these verified facts and current reconciliation; it must not run another document pipeline.

## Actual checks

- `tests/test_reconciliation.py` + `tests/test_media.py`: **20 passed, 1 native OCR skip**, one existing TestClient deprecation warning. Test doubles explicitly test orchestration/reconciliation rather than provider accuracy. They cover SGD 4m vs 3.5m, currency mismatch, missing category evidence, explicit disposition, DOB normalization, approved fact provenance, ambiguous-date refusal, semantic percentages, unrelated issue dates, monthly/annual income compatibility and column/date uncertainty.
- `F5-Real-OCR-Expansion-Receipt.json`: actual Linux Tesseract read all six existing UHNW PNG originals and four passports. Required candidate fields were present for portfolio SGD 3m; gross property sale SGD 3.5m and separate net proceeds; Lucas 60% ownership; corporate revenue SGD 8m and separate profit; inheritance SGD 1.95m; employment annual gross SGD 78k plus employer/title/status/start date. Passports produced DOB/document-number/expiry candidates; two had genuinely garbled/ambiguous date values requiring manual correction. PASS means field presence/lineage, not perfect recognition. This receipt proves provider→candidate mapping, **not** a joined HTTP onboarding approval or financial authenticity.
- The cap table initially lost its third column in automatic page segmentation. A bounded second OCR pass using PSM6 on shareholder pages recovered the actual printed applicant row. Narrative mentions initially looked like extra field labels; label-bound filtering fixed that misleading extraction. All such candidates still require staff review.
- The first actual Daniel HTTP approval correctly refused incompatible monthly/annual amounts that shared a field key. The implementation was corrected to retain income-period dimensions; a regression test proves both values can be reviewed without choosing or annualizing either. The pending originals were preserved for a resumed actual HTTP test rather than duplicated.
- The integrated frontend/container build and visible browser review are owned by the parent integrator. No browser/HTML QA PASS is claimed in this report until that actual review occurs.

## Migration and remaining limits

Move the same typed mapping/reconciliation contracts to the existing Textract Result worker; keep paginated source blocks, confidence/page/version binding, candidate-ID decisions and currency semantics. Update the API/DB schemas and frontend DTOs together. The local table segmentation behavior is not Textract result parsing. Per-document facts are stored in the current JSON record adapter; typed/indexed financial and provenance tables remain cloud migration work.

Extraction is a bounded prototype, not universal document interpretation. Employer narrative handling supports the supplied synthetic letter grammar, not arbitrary legal text. Missing or ambiguous layouts require clarification/manual evidence inspection. No authenticity, expiry policy, sanctions screening, bank-grade OCR quality or statutory SOW sufficiency is asserted. No AWS deployment, resource-count change, new budget acceptance or full-feature compliance approval occurred.

## Final integration corrections — 8 October 2026

The integration reviewer reproduced an approval race: completed identity/address result records were visible, but a third accepted optional document remained queued. The approval command previously checked only existing OCR result records and returned APPROVED without seeing that unfinished original.

Approval now checks **every accepted document in the current evidence cycle**, including optional and channel documents, for its own completed result bound to the accepted hash/version. Queued, running or failed work with no completed result returns `EXTRACTION_NOT_READY` and does not promote any profile/candidate decision. After processing finishes, the Agent must refresh and explicitly decide the complete current candidate set. Unaccepted registrations do not block approval; accepting their bytes after closure is refused.

Byte acceptance, evidence decisions and document-result enrollment lock the same persisted review row on PostgreSQL. This prevents an upload accepted halfway through an approval from escaping the check. A late result presented to an APPROVED/REJECTED cycle fails `REVIEW_CLOSED` before an OCR record is saved. Existing excluded-cycle/source/owner guards remain. These are local transaction fences; equivalent conditional/versioned cloud behavior must be retained in the Data API/Textract Result adapters.

**Feature 5 evidence approval no longer changes Feature 2 verification or activation state.** It still promotes explicitly reviewed profile candidates and separately approved facts, with provenance. An UNVERIFIED/INACTIVE client stays UNVERIFIED/INACTIVE until the Agent invokes the existing Core Manual Verification command. A previously verified client retains its current state. Feature 6 requires that separate verified client state plus approved evidence and current human risk determinations. This implements the governing brief's distinct workflows without another document pipeline or AWS resource.

Six added regression cases cover PENDING/RUNNING/FAILED accepted optional documents, successful approval after their completed result, late results against both closed outcomes, and an initially unverified client followed by the separate Core manual-verification command. These use explicit OCR test doubles, not invented provider-accuracy evidence. The combined Feature/reconciliation run passed **51 checks in 4.64 seconds** on isolated SQLite; the complete reconciliation suite passed **17 checks in 6.98 seconds** using disposable PostgreSQL schemas through IPv4. Both emitted the existing TestClient deprecation warning. An initial localhost PostgreSQL invocation stalled and was interrupted; it is not a passing receipt.

`scripts/local/F5-runtime-acceptance.py` now asserts unchanged verification/status immediately after evidence approval and records a separate explicit Core verification action when needed. This changed script was not run against the live demo by this reviewer. Earlier live receipts retain their historical behavior; root owns the rebuilt runtime, screenshots and current end-to-end acceptance. No local reset, live staff login or AWS action was performed here.
