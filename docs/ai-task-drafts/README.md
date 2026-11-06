# Structured interaction task drafts - 6 November 2026

PROPOSED implementation `bbbb5d737fafd4fbc25752e28a6fa28dc83319b2` on `fix/ai-task-drafts-2026-11-06`, based on fetched course main `8062f55`. No AWS operation or live proposal edit was performed. This branch is separate from the pending document-review corrections.

## Diagnosis

The current extraction prompt asks for sentence IDs in seven fact categories. `ai.assemble` turns accepted source quotes into optional task candidates, initially using the quote as title/description. `restore_original_quotes` then resets both fields: its small `quality.task_title` helper only shortens certain explicit action/object phrases. The task editor intentionally clears a description identical to the quote, because the quote is already shown separately. Therefore a full-sentence title and blank description are expected with many existing proposals; the browser is displaying the stored output.

"Next meeting on 10 November" has a separate reproducible omission: if returned only as DEADLINE, the action-word filter rejects it. The screenshot does not reveal the actual provider classification, so this explains a reproducible path, not a confirmed capture of that production model reply. Requests/commitments, concerns, ambiguity, negation, dates and fallback detection previously controlled what survived; a useful source could still yield no candidates.

## Input and output

The first existing inference stage now requests the seven category arrays plus `taskSuggestions`, with up to twelve entries:

```json
{
  "sourceSentenceId": "sentence-0",
  "sourceQuote": "Next meeting on 10 November",
  "title": "Prepare for the next client meeting",
  "description": "Prepare for and attend the next meeting noted in the source.",
  "dueDate": "2026-11-10"
}
```

This is a task-list item, not the complete model response. The input retains indexed, minimized source passages. When available, `sourceReferenceDate` contains only the saved/recorded source date in Singapore time. A missing year may use that same year with a visible confirmation notice. It must not roll forward or invent a year. This example assumes a source recorded on 6 November 2026; it is not a template date for other inputs.

The prompt independently checks for actionable requests, commitments, instructions and upcoming meetings, including terse notes without an imperative verb. Titles are concise action phrases; descriptions state the supported action/context. Dates, objects, actors, completed actions and confirmed bookings must not be invented. Priority retains the existing MEDIUM default.

The server validates the bounded object, exact sentence ID/quote and source linkage; rejects obvious negated/completed/document-date/cancelled or unsupported numeric/material claims; and checks the proposed date against the existing contextual date resolver. A conflicting or unsupported date becomes blank with a clarification reason. These checks do not prove semantic entailment. Rejected/missing model task drafts retain the existing conservative source-based candidates where available; model omissions or rule gaps can still require manual tasks.

Validated wording replaces overlapping source-only candidates and their obsolete task guidance; independent summary/source issues remain. Distinct action clauses can remain separate. There are at most 24 optional candidates, with a coverage notice if bounded. Quote restoration preserves the generated title/description and restores only the source anchor. Local chunk assembly retains wording and rebinds sentence IDs; summary-only restoration does not overwrite task fields.

## Approval, compatibility and deployment

- Task fields prefill the existing editable task editor. The Agent must check the action, responsible person and date, add the task to the draft, save, and separately approve the interaction. No authoritative task or client update is created by inference.
- Existing proposals, reviewer edits and approved interactions are not rewritten. An Agent may explicitly discard/reject an unapproved old draft and prepare a fresh draft from the retained source. Never regenerate an approved interaction automatically or reupload an original to refresh its task wording.
- No new API route, SQL migration, IAM permission, model change, resource, queue, schedule or rollout flag. Existing JSON proposal fields gain optional task-drafting metadata. The current Bedrock model/profile selection is unchanged.
- Bedrock keeps the existing maximum two stages, 2,400 extraction output tokens and 900 summary output tokens. The richer prompt can increase input/output usage within those bounds; real cost/latency/quality remain unmeasured. Local extraction output increases from 1,200 to the same bounded 2,400 tokens. No additional inference stage is introduced.
- Normal reviewed backend/image deployment is required. The task form already accepts the fields. TypeScript changes document optional metadata; fixture/test changes do not ship in the normal entry graph.

## Verification

Full isolated backend suite: **1,354 passed, 57 skipped**, including the task-guidance cleanup. Browser task/editor/workspace regressions: **48 passed**. Production and Cognito release builds/bundle checks, review/upload contracts (8 each), repository guard/4 negative tests and Compose configuration passed. A final prompt clarification identifies the example as a task-list item and explicitly requires the complete JSON response; the follow-up passed **374 focused backend tests and all4 editor cases**, including scrolling to the visible prefilled date. Synthetic provider replies demonstrate both reported examples, supported/unsupported dates, exact quote restoration, local chunk preservation, distinct actions, malformed/unsupported task rejection and worker persistence with owner/approval guards. Actual Nova quality, long real meetings, other languages and full deployed behavior are not established by those fixtures.

Rendered 1440px/390px task editors were inspected. Four browser cases verify distinct generated title/description/date, editability, mandatory confirmation, saved descriptions/source excerpts and no approval call. The first browser run used a nonexistent test-only result locator; the fixture observer was corrected and all four passed. No application failure was hidden by that correction.

## AWS troubleshooting after the reviewed release

No console change is needed to implement this correction. Do not enable model invocation payload logging or widen IAM access for diagnosis.

1. In the application, use a synthetic client and create a **new** unapproved note: `client wants to meetup at 17 December , will bring address proof and proof of income as well`. Prepare a fresh draft. Repeat with `Next meeting on 10 November`. Use dates appropriate to the recorded source date when testing later; do not expect a past date to prefill.
2. Confirm title/description are separate useful wording, date matches the source and inferred year notice, no task is selected automatically, and all fields remain editable. No approval is necessary for this check.
3. If no task appears, open AWS Console > Lambda > Singapore (`ap-southeast-1`) > `g4t1-crm-prod-ai-worker`. Check the deployed image/release matches this branch's reviewed release; reading current main alone does not prove the worker was updated.
4. Open Monitor > View CloudWatch logs. Choose the time of the new draft and search for `AI draft outcome`. It reports only pipeline version, fact/candidate counts, accepted/rejected model-task counts and summary status. Pipeline should be `2026-11-06.task-drafts` after this release. Keep the selected Lambda request/time context for correlation.
5. `task_candidates=0`, `model_task_drafts=0`, `rejected_task_drafts=0` means no usable task object was returned and no source fallback survived. A positive rejected count means at least one task object failed validation; it does not prove which semantic error occurred. A positive candidate count with an empty screen points toward stored proposal/version/frontend handling. These counts report generated output before the final database save; a later lease/version error can still prevent saving.
6. If no outcome line appears, inspect the same invocation's existing fixed error code and normal execution/timeout result. Share only the pipeline/count/status line, fixed code, approximate test time and the synthetic note used. Do not paste tokens, raw provider payloads or customer records. A missing line alone does not identify IAM, quota or prompt failure.

These log fields are newly proposed code; they are not expected on the currently deployed older image. Fresh real-Nova output and deployed UI validation remain acceptance gates, not claimed passes.

Structured JSON prompting follows [Amazon Nova's output guidance](https://docs.aws.amazon.com/nova/latest/userguide/prompting-structured-output.html). Schema/citation validation and Agent review remain necessary; prompt instructions alone do not guarantee valid or correct model output.
