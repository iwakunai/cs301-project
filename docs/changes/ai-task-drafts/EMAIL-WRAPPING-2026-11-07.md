# Email task extraction follow-up - 7 November 2026 (PROPOSED)

Branch fix/email-task-extraction-2026-11-07 starts from freshly fetched course main04224fcf6ba69552e562e6723c2d5123f2386553. The earlier task-fields fix3395097d6440775db2beaa5428601fd98ff52754 was pushed and merged by PR32 (dfa15aa); it is in current main. No missing merge is inferred from the screenshot.

## Diagnosis and evidence limits

The operator's counts-only worker line at2026-11-07T04:40:37Z (12:40:37Asia/Singapore), requestf7862065-8896-54f5-956c-430d2565716a, reports pipeline2026-11-06.task-drafts/facts5/task_candidates4/model_task_drafts0/rejected_task_drafts2/summaryUNAVAILABLE. It confirms the previous pipeline is executing and two returned task objects were rejected. It does not identify their contents or individual reasons, prove why summary failed, or establish all model quality. No payload logging was enabled or raw email/provider content retained.

A synthetic reproduction shows source_sentences splitting every newline, including MIME hard wrapping. Model category tags can then turn interior noun fragments into candidates; missing/rejected task objects leave those source-derived titles visible. An otherwise grounded model quote with spaces instead of the original wrapping was rejected by exact substring validation. These are confirmed code paths/reproductions, not a captured explanation of both live rejections.

## Focused correction

- Keep clear soft-wrapped continuations inside exact source spans. Paragraphs, explicit speakers, list markers and new instructions stay separate. This is a bounded English line-continuation heuristic, not general semantic segmentation/diarization; original source bytes are not rewritten.
- Rebind whitespace-only differences in a model task quote to a unique original span within its server-supplied passage. Changed/missing words, ambiguous matches, repeated source quotes and overlong spans remain rejected. The stored quote retains original line breaks; masking/restoration stays authoritative.
- Reject interior non-action fragments even if given request/commitment category tags; preserve independently split actions and recovered dated clauses. Context negation cannot be removed by citing only its inner action.
- Request all eight extraction arrays consistently and give a complete JSON example, with explicit action/object/citation and no greeting/signature/line-fragment tasks. Model titles/descriptions/dates remain editable, validated suggestions. Missing model fields can still yield source-based fallback; its limited meeting-title helper shortens arrange/schedule/book meeting requests without inventing details. A fallback is not AI-generated wording or a guarantee of useful descriptions.
- Add fixed rejection-code counts and summary reason to the existing safe outcome log. Never log validation exception text, source, task wording or provider payloads. New pipeline version2026-11-07.email-task-spans.

No model/profile, SDK request shape, inference call count, output budget, IAM, schema, API, queue, schedule or resource allocation change. Existing two-call limits2400extraction/900summary tokens remain; clearer prompt/input spans can change token usage, and real cost/latency/quality remain unmeasured. Ownership/version/lease/masking/approval boundaries remain; no automatic task or profile mutation.

## Validation and rollout

Validation results are recorded in TEST-EVIDENCE.md. New tests cover wrapped MIME->stubbed Bedrock->task fields, exact citations, source-only fallback, noun fragments, negation, independent action/speaker/list boundaries, whitespace ambiguity and logging privacy. Provider fixtures prove contract behavior, not actual Nova quality. SummaryUNAVAILABLE remains a separate observed issue; this change does not claim a live summary fix.

Normal teammate review/merge and the existing backend image deployment are required. Merging backend changes triggers the existing release; review its actual plan, preserve all deployed slices and current receiving/publication settings. No new Console IAM or model setting is needed. Existing saved/approved drafts are not rewritten. After deployment explicitly prepare a fresh unapproved draft from the retained source; do not reupload originals or discard unsaved work automatically. Verify new pipeline version, complete titles/descriptions, supported dates, no fragments and reason counts if rejected. Leave publication off while shared-email acceptance continues.

The operator reports the PDF email arrived, original access worked and classification started processing; processing then completed and extracted candidates appeared. No approval was submitted. They also manually requested AI. This is distinct from the earlier no-AI canary scope. No new assistant cloud write, deployment or actual Nova call occurred during implementation.

Prompt formatting follows [Amazon Nova structured-output guidance](https://docs.aws.amazon.com/nova/latest/userguide/prompting-structured-output.html); explicit formatting is not a semantic accuracy guarantee.

[Related controlled-email receipt and remaining acceptance](../../aws/slices/channels/LIVE-EMAIL-CHECKS-2026-11-07.md).
