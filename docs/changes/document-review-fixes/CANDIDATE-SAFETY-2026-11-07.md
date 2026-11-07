# Onboarding candidate safety - 7 November 2026

Status: PROPOSED on `fix/onboarding-candidate-safety-2026-11-07`, from fetched main `6eecee6` (includes the Agent task-label PR #40). This increment implements only the three fixes selected by the user after the onboarding investigation.

## Resulting behavior

1. **Label/value pairing.** A blank label may use the next OCR LINE only on the same page and within the LINE collection, with positive finite geometry, a nearby position below, aligned left edges, horizontal overlap and compatible text heights. Multi-label rows and form/LINE/table boundaries cannot borrow the following line. Explicit Textract form relationships remain preferred; form/LINE duplicates also need overlapping source locations. Combined-line candidates retain both source block identities and the combined quote/box. Unsupported layouts keep their recognized text for original review rather than inventing a field value.
2. **Currency preservation.** Approval compares an earlier accepted fact using that fact's own stored currency. Equal numbers in SGD and USD for the same document fact are conflicting; the entire decision rolls back with `CONFLICTING_CANDIDATES`. The Agent must reject or correct the conflicting candidate. Equivalent same-currency amounts still work; facts from separate originals retain their existing separate keys. No exchange conversion or automatic resolution is introduced.
3. **Review explanations.** New candidates preserve OCR recognition scores (the minimum contributing score for joined sources), with separate bounded `reviewReasons`: `LOW_OCR_CONFIDENCE`, `LAYOUT_REVIEW`, `REPEATED_FIELD`, `CONFLICTING_VALUES`, `PARSE_ISSUE`. The existing 85 threshold applies only to recognition confidence. A profile match never increases the score. Colon-free/table/narrative mappings remain flagged for mapping review without capping recognition scores.

Agent cards use short labels: **Low OCR confidence**, **Check field mapping**, **Repeated field**, **Conflicting values**. Existing profile-mismatch and parse explanations remain. Missing legacy reason metadata is shown neutrally as **Review required** with **recorded confidence**; old scores may have been capped or flagged for unrelated reasons and are not reinterpreted as raw OCR confidence.

## Compatibility and release

- `reviewReasons` is an optional additive OCR candidate response/JSON field. Existing records, candidate IDs, dispositions and original bytes are not migrated, rewritten or reprocessed. New mapping rules apply when a future extraction runs.
- Explicit Agent decisions, accepted-original hash/version binding, current ownership, review/client versions, transactional rollback and separate client manual verification remain authoritative. A high score or matching name never approves evidence or establishes document authenticity.
- The geometry fallback is deliberately conservative, not a general layout/semantic model. Even explicit provider relationships can be wrong and require original review. No Bedrock call, prompt or provider-request change is added.
- Normal reviewed backend/SPA release is required. No schema migration, IAM, resource, queue, concurrency, visibility, schedule, slice, receiving or publication setting changes. No AWS configuration or live client data changed during implementation.
- Leave other audit findings (expiry/coverage policy, standalone draft saving, comparison targets, resolved-warning history and queue latency) to separate authorized work. Do not repair prior records or replay provider work automatically.

## Validation

- Focused backend/provider selection: **144 passed, 2 skipped**; final media/safety selection after lineage/reason-list review: **31 passed, 2 skipped**. Native Tesseract cases are skipped on this host.
- **5 browser cases passed**: two new candidate-warning cases at 1440/390 px plus three existing document-review/history/waiting regressions. Matching-name cards inspected at both sizes; no horizontal overflow or automatic selection.
- Normal and Cognito TypeScript/Vite release builds and Cognito fixture/auth-path bundle exclusion passed.
- Full isolated backend: **1,487 passed, 51 skipped**. The final focused run above additionally covers two subsequently added legacy/reason-isolation tests and the reason-list copy correction. Repository guard, its four negative tests and whitespace checks passed.

Tests use synthetic OCR geometry and SQL/object/provider doubles. They do not establish real Textract accuracy, Aurora concurrency, deployed UI acceptance or live queue performance. Fresh controlled original-document acceptance remains a post-release check.
