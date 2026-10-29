# AI reliability improvements - 17 October 2026

Qwen2.5 **3B is unchanged**. The configured speech model, provider selection, model weights and AWS model allowlist are unchanged. This increment changes evidence handling, validation, recovery and evaluation; it does not upgrade the model or approve machine output automatically.

## Result

The address conversation can now produce a concise, reviewable draft containing the address mismatch, recent-bill request, explicit submission deadline and check/callback after receipt. It does not turn availability into an appointment. AI wording receives stronger checks and one targeted repair; if it still fails, narrowly recognized statements can produce a clearly labelled **source-based draft** with cited controlled paraphrases. Unsupported cases still require manual summary.

The source-based route is deliberate and visible. It is not evidence that the LLM generated a correct paraphrase. It cannot infer missing speakers, guess objects or quietly omit an unresolved date. It declines when a separate request or conflicting action would be omitted. All drafts remain editable and require separate explicit Agent approval.

## Changes

- `ai_quality.py`: typed rejections, negation/action/arrangement/request checks, bounded source partitioning and concise task labels. These checks address demonstrated failure modes; they are not a general entailment engine.
- `ai_runtime.py`: ordinary two-stage generation, at most one summary repair, redacted per-stage metrics, input-token preflight and a finite one-minute warm model window. Repair receives the actual rejected draft plus specific corrective guidance. Example dates were removed after an observed example-day leak.
- `ai_fallback.py`: controlled source paraphrases for recognized requests, explicit-date submissions, address mismatches, cancelled submissions, pending bills and callbacks after receipt. Declines unknown objects and unresolved relative/yearless/conditional dates. It never copies dialogue as a pretend summary or selects tasks.
- `ai.py`: natural sentence wording, a hard 1,200-character/160-word summary ceiling instead of the arbitrary source-length ratio, citation/claim checks, explicit action-deadline coverage and reversible masking offsets. Authorized quotes map back to original source text; masking maps remain private and are not persisted or sent to the browser.
- Source processing covers all admitted passages in up to four chunks (each at most 60 passages and approximately 3,400 characters), rather than sampling the first/last 40. Over-limit inputs decline explicitly before job enqueue. The minimized-text bound remains 12,000 characters; source capture may retain longer originals for manual review.
- Each chunk's extraction output is bounded to 1,200 tokens, followed by at most 900 + 900 tokens for summary/repair. The local child still has a 180-second wall deadline, a 165-second working budget and 240-second worker lease. Full coverage means passages were supplied, not that every semantic fact was extracted. Candidate/category caps still receive review warnings.
- `POST /clients/{clientId}/ai-proposals/{proposalId}/summary-jobs` reuses saved evidence. It fences source, profile, owner, proposal, job identity and status; refuses an already-saved summary; blocks competing edits/decisions while pending; and changes only summary/citation/diagnostic fields. Task selections, dismissals and issue resolutions are retained. Duplicate/lost-ack requests reconcile through the saved job ID.
- UI **Retry summary** preserves saved task choices and local approval notes. Dirty task/resolution edits must be saved first. Progress, failure and saved-result recovery are explicit. Generation does not create approved interactions/tasks or send client messages.
- Transcription retains the original model and text, adding a replay notice when speech-library recognition indicators suggest review. Raw probability/count diagnostics remain backend-only; these indicators are not calibrated correctness scores.
- Prepared Bedrock applies the shared validation/source-draft/quote mapping behavior. Its existing two-call contract explicitly declines multi-chunk inputs until cloud orchestration is integrated. No AWS calls, native-schema rollout, cross-region inference, resource changes or model switch occurred.
- `scripts/evaluate-ai-quality.py` exports a 120-record synthetic corpus (24 families, five variants each; 60 development/60 holdout), with an explicit opt-in local inference mode and pending human-review fields. Lexical indicators are not semantic grades. No holdout model trials or automated release approval occurred.

Private diagnostics retain stage/reason, elapsed/load/token measurements and prompt/pipeline/validator fingerprints. Public proposal responses expose only useful summary notices/retry state and the necessary saved job reference, not provider traces or telemetry.

## Actual model evidence

[RESULTS.json](RESULTS.json) records six direct synthetic trials over five distinct texts, one repeated. The baseline had two READY and four unavailable results, including an unsupported request in a READY result. The revised pipeline produced six reviewable drafts: **one model draft and five labelled source-based drafts**. Small diagnostic review found the known address/appointment, cancellation and pending-bill errors corrected in these outputs. This is not a representative model-quality pass or proof of multilingual support.

Direct elapsed range was **6.342–19.299 seconds**, median **10.875 seconds**. Final omission/negation guards were replayed against the captured provider outputs without another model call; the times describe the original inference runs. Extra repair work and cold/warm ordering differ from baseline, so this does not establish a throughput or latency SLA improvement. The model name/digest stayed the same. No raw saved CRM proposal was regenerated or approved by these trials.

## Verification

Full isolated backend: **460 passed, one native OCR skipped** in 38.03 seconds after final omission/negation and malformed-provider regressions. Review browser suite: **41 passed**; rebuilt production artifact/login/read-only smokes: **2 passed**. Final-head CI is linked in the PR; the top-level test receipt records scope. Scoped checks include the full isolated backend suite, 41 review browser cases, frontend TypeScript/Vite build, eight transcript contracts, normal-bundle demo exclusion, repository guard tests and Compose validation. New backend tests cover the semantic counterexamples, deadline omission, masking-to-original linkage, bounded repair, source-based abstention and summary-only owner/source/profile/proposal fencing. Desktop/mobile retry states were visually inspected: [desktop](ai-quality-desktop.png), [phone](ai-quality-mobile.png). Test fixtures use page-memory synthetic data; a favicon 404 is not a product runtime exception.

The local API/workers/frontend were rebuilt without resetting volumes or changing models. Production artifact/login/read-only smoke checks are separate from component fixtures; no business approval was exercised in the shared demo.

## Plan coverage and remaining acceptance

| Investigation IDs | Implemented decision |
|---|---|
| AI01, AI13, AI17 | Typed private failure reasons and version fingerprints; finite request budgets; at most two transient AI job attempts; saved retry identity. Broad result caching is deliberately avoided until its privacy/semantic invalidation policy is independently validated. |
| AI02–AI06 | Demonstrated contradiction checks, removed style-only rejection, corrected length policy, bounded repair with the rejected draft, conservative source-based draft and greeting/context handling. No arbitrary partial summary is shown as complete. |
| AI07–AI09 | Complete admitted passage coverage, consistent preflight, preserved explicit action dates, short source-derived task labels and retained cancellation/owner clarification. Server category/candidate limits remain visible. |
| AI10–AI12 | Recognition review indicators, original-quote restoration, source comparison, actionable retry/failure states and retained edits. Original transcripts remain immutable; a separate transcript-correction/annotation editor is not included. |
| AI14–AI16 | Warm-window/output-budget controls, runnable corpus/evaluation tooling and shared prepared-provider checks. Model selection experiments are excluded by the user's instruction. |

Release acceptance still needs independent human annotation/adjudication of the corpus, a representative 12-recording speech benchmark, broader semantic evaluation and cloud/load/cost acceptance. The 120 records are agent-authored and only 24 distinct families, not 120 independent cases or a completed human-reviewed benchmark. A general semantic verifier, persistent speech-model reuse and a transcript annotation workflow require separate measured design; they are not claimed implemented by these narrower checks. No new generative KYC/risk or document-authenticity authority is introduced.
