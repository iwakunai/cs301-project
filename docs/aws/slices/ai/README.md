> **7 November 2026 proposed correction:** branch `fix/ai-cloud-source-and-summary-retry-2026-11-07` removes the one-local-chunk cloud admission limit and implements the existing summary-only retry route. Cloud accepts the whole masked source up to12,000 characters/240 passages within a16,000 estimated prompt budget; saved task decisions remain intact. Pipeline `2026-11-07.cloud-source-summary`. Operator-supplied Lambda configuration identifies Nova Pro APAC. No deployment/model/IAM/AWS setting changed during this implementation. [Full contract, privacy limitations, tests and live acceptance gates](../../../changes/ai-task-drafts/CLOUD-SOURCE-SUMMARY-2026-11-07.md). Older v1 limits below retain their historical date.

# ai cloud slice — 5 November 2026

> **Status update, 6 November 2026 (checked at `main` `53750d6`):** merged through PR #16 at `ccd27eb`, and the slice is in `deploy/slices.txt`; `AI` is on and the `ai-q` mapping is enabled, as read from Lambda on 6 November. The Phase 2 quality run is not recorded. The text below keeps its original date and scope. Current deployment status: [AWS status](../../AWS-STATUS-AND-NEXT-STEPS.md).
>
> **Correction, 6 November 2026:** a live draft on a synthetic note later failed. The same first request with the user's role returned `AccessDeniedException` about an AWS Marketplace subscription, so "M6: done" below no longer holds. The project rules forbid Marketplace subscriptions, so Claude Sonnet 5 is dropped as the choice, and no replacement model is decided. AI jobs fail visibly until the replacement below is deployed, and Write summary is the working path until then.
>
> **Model decision, 6 November 2026 (PROPOSED on `fix/live-crm-blockers-2026-11-06`):** Amazon Nova Pro through the system profile `apac.amazon.nova-pro-v1:0`, called from Singapore. The user reports the team accepts APAC processing; the spec owner's confirmation is not recorded. Text masked by `ai.minimize_mapped` may be processed in `ap-southeast-1`, `ap-southeast-2`, `ap-northeast-1`, `ap-northeast-2`, `ap-northeast-3` or `ap-south-1`. Where each older line below names Claude Sonnet 5, read it as history.
>
> Recorded from the operator's output: the profile is `ACTIVE` and `SYSTEM_DEFINED` with those six model ARNs, invocation logging is off (empty response), and one synthetic Converse call with the profile ARN returned `end_turn` (16 input, 13 output tokens). That call shows access only, not quality. It wrapped its JSON in a Markdown fence, so the adapter now removes one fence around a whole answer. **Open:** whether Singapore's retention mode was set to `none` before that call, Nova's retention behaviour (AWS's docs do not state it), the Nova price, and the Phase 2 quality run. No Amazon PII service is used, by the user's decision: `ai.minimize_mapped` is the only masking.
>
> **Masking limits:** it masks the client's stored fields, emails, NRIC-shaped and labelled identifiers, card-shaped numbers and long digit runs. It cannot reliably catch third-party names or free-text addresses, so those can reach the model.


Written when this slice was proposed on `feat/ai-slice`, branched from `main` at `4181bce`. Its evidence here is offline tests only (see [Offline evidence](#offline-evidence-5-november-2026)). The plan this follows is the team-reviewed AI slice migration plan (Phases 0–3); this page is its runbook.

The slice gives the `ai-worker` function a working handler: it drafts one interaction proposal per `AI` job with Amazon Bedrock Converse, in place of the local Ollama subprocess. It adds no AWS resource: `ai-worker`, `ai-q` and its DLQ, the Bedrock grant on one model ARN and `BEDROCK_MODEL_ARN` already exist in the manifest and in OpenTofu. The adapter (`BedrockProposals`: masking, grounding, source-based fallback, quote restoration) already existed; the worker wraps it with the shared `_jobs` lease pattern used by the reminders-kyc-notify workers.

## Flow

```
Agent "Prepare draft" -- Core POST .../interaction-sources/{id}/ai-jobs
   checks owner, versions, source text; on cloud refuses multi-chunk input (422 AI_INPUT_LIMIT)
   -> source aiStatus=AI_REQUESTED + AI job (PENDING)            -- publisher --> ai-q (only once AI is enabled)
ai_worker (ai-q, batch 1, at most 2 at once, lease 270 s):
   Tx 1: lease still ours; saved result? -> acknowledge (duplicate); owner, source and client versions
   build BedrockProposals (model must be in APPROVED_BEDROCK_MODELS)
   Bedrock Converse, no transaction open (extraction, then at most one synthesis call)
   Tx 2: lease still ours; features.execute_job re-checks and saves the DRAFT proposal;
         source aiStatus=PROPOSAL_READY; job COMPLETED                   -> audit AI_COMPLETED
   terminal failure: job FAILED "<CODE>: <fixed message>", and in the same transaction the source
         aiStatus=FAILED with aiError (only if the source is still the queued version and AI_REQUESTED)
                                                                         -> audit AI_FAILED
Agent reviews, edits and approves the draft in Core (unchanged; approval is never automatic)
```

Summary retry (`POST .../ai-proposals/{id}/summary-jobs`) is refused on cloud with 422 `AI_SUMMARY_RETRY_UNAVAILABLE` in v1. A summary job that was queued before this change fails with the same code and leaves the source alone.

### Failure handling

| Cause | Code stored in `jobs.error` | Attempts |
|---|---|---|
| Malformed, truncated or non-text answer | `AI_INVALID_OUTPUT`, `AI_INCOMPLETE_OUTPUT`, `AI_OUTPUT_LIMIT` | 1 (one billed call) |
| Bedrock refusal: AccessDenied, Validation, ResourceNotFound, ModelError, any other client error | `AI_PROVIDER_REJECTED` | 1 |
| Throttling, ServiceUnavailable, ModelNotReady, InternalServer, ServiceQuotaExceeded, connection failure | `AI_TRANSPORT` | 2 |
| Read or connect timeout, ModelTimeout | `AI_TIMEOUT` | 2 |
| Model not in `APPROVED_BEDROCK_MODELS`, or a bad ARN | `AI_CONFIGURATION` | 1 |
| Owner changed, source or client changed, source no longer `AI_REQUESTED` | `STALE_JOB_OWNER`, `VERSION_CONFLICT`, `STALE_JOB_STATE` | 1 |
| Two deliveries died without recording anything (timeout, out-of-memory, crash) | `AI_TIMEOUT: The worker stopped before finishing; request a new draft.` | failed by the 3rd delivery without calling Bedrock |
| Anything else | `AI processing failed; retry or review the source manually.` | 3 |
| Agent takes over a stale source (see [Stuck sources](#stuck-sources)) | `AI_TIMEOUT: The worker stopped before finishing; request a new draft.` | set by Core, no Bedrock call |

Messages are fixed text: never source text and never the provider's own message. A retried failure goes back to `PENDING` and SQS redelivers it after the 1440 s visibility timeout, so a transient Bedrock error delays the draft by about 24 minutes. That is accepted for v1.

Timing: the SDK makes no retries, so the worst case is 2 × (75 s read + 3 s connect) = 156 s, inside the 240 s function timeout and the 270 s lease. The adapter skips the synthesis call if extraction took more than 85 s.

## What changed

| Area | Change |
|---|---|
| `app/lambda_handlers/ai_worker.py` | The handler described above (was a stub). |
| `app/lambda_handlers/_jobs.py` | Keyword-only, backward-compatible hooks: `terminal=` (replaces `is_terminal`), `on_terminal=` (runs in the failure's transaction), `reclaim_limit=` (fails a job whose expired lease is found at that many attempts), callable `failure_message`. KYC, reminder and notify workers are unchanged and their tests pass unchanged. |
| `app/aws/providers.py` | The extraction Converse call maps Bedrock errors to `AIError` codes (table above); other adapters keep `_call`. New `APPROVED_BEDROCK_MODELS` (the reviewed allowlist: Claude Sonnet 5 only) and `BEDROCK_MODEL_ARN` pattern, which now allows `_` like the tofu validation. Per-model Converse settings: for Claude Sonnet 5 no `temperature` (it rejects a non-default value) and `additionalModelRequestFields` `{"thinking": {"type": "disabled"}}` (otherwise adaptive thinking spends the output cap and bills as output); other models keep `temperature: 0`. |
| `app/runtime.py` | The `ai` role refuses to start without `BEDROCK_MODEL_ARN`. |
| `app/features.py` | On cloud: `execute_job` never saves the deterministic fixture for AI; `request_ai` refuses multi-chunk input with 422 `AI_INPUT_LIMIT` (the adapter's text, `ai.CLOUD_INPUT_LIMIT`) and replies "AI draft queued"; summary retry is refused with 422 `AI_SUMMARY_RETRY_UNAVAILABLE`. Local behaviour is unchanged. |
| `app/lambda_handlers/publisher.py` | `QUEUE_ENV`: `AI` → `AWS_QUEUE_URL_AI_Q`. |
| `scripts/evaluate-ai-quality.py` | Opt-in `--live-bedrock MODEL_ARN` mode for Phase 2 (latency, token usage and proposed tasks against the expected ones, per record). Never run by CI. |
| OpenTofu | `enabled_job_kinds` accepts `AI`, only with the `ai` slice; the `ai` slice needs `bedrock_model_arn`; `ai-worker` has `max_queue_concurrency = 2`. No resource is added or removed by these rules. |
| `deploy/slices.txt` | Appends `ai`. Merging deploys `ai-worker` (see Operator steps). |

Audit: `AI_COMPLETED` / `AI_FAILED` per job (stable event IDs), plus `AI_STATE_RETAINED` revision events for the proposal and source changes. The B10 copy follows through the existing audit queue.

## Offline evidence (5 November 2026)

- Backend `pytest` (`backend/.venv`, Python 3.12): **1037 passed, 53 skipped, 0 failed**. `tests/test_ai_slice.py` (33 tests) drives the real Core routes, the real Data API adapter over the SQLite fake and the real `BedrockProposals` over a fake Converse client: publisher routing; neutral cloud reply; multi-chunk and summary-retry 422s; no fixture on cloud; one draft from one call, approval left to the Agent, Agent B refused; duplicate and replayed deliveries; foreign queue, wrong kind and malformed envelopes as partial failures; changed owner, changed source (before and during the call) and replaced lease; `max_tokens`, malformed JSON and tool output each cost one call; throttling retried once then failed or succeeded; five refusal codes fail at once; timeouts and connection failures retried; unexpected errors keep three attempts; empty allowlist and out-of-region model fail the job and free the source; reclaim at the limit fails without Bedrock, frees the source and lets the Agent request again; a single dead delivery is reclaimed and run; summary jobs leave the source alone; the entry point refuses to start without a model. `tests/test_aws_providers.py`: each Bedrock error class through botocore's Stubber, a read timeout, the `_` ARN, and the exact Claude Sonnet 5 request on both calls (no `temperature`, thinking disabled; shape checked against the botocore service model, not against Bedrock). `tests/test_runtime_guard.py`: the `ai` role needs its model. `tests/test_lambda_entry.py`: `ai_worker` is no longer a stub and imports without local-only packages.
- `scripts/deploy.sh check` (offline: `fmt -check`, `validate` and `test` for both stacks and every tested module), run by the operator on their machine: **all offline checks passed**. Foundation: 42 passed. Workloads include the five new runs (`ai_jobs_need_the_ai_slice`, `ai_slice_needs_a_model_arn`, `model_arn_must_be_an_in_region_foundation_model`, `ai_worker_gets_its_queue_its_model_and_only_that_model`, `ai_deploys_without_traffic_under_the_staged_transcribe_overlay`), the file-level placeholder `bedrock_model_arn`, `scaling_is_off_by_default` now excluding `ai-q`, and `unreviewed_job_kinds_are_refused` now using `DOCUMENT` (the first run failed because it still used `AI` as its unreviewed example). The session sandbox could not run OpenTofu itself (it cannot read the git-ignored `*.tfvars` files OpenTofu loads).
- **Not run:** the Lambda image under the Runtime Interface Emulator, frontend checks (no frontend change), `tests/live`.

Not proven offline: Bedrock itself (model access, quotas, real error shapes, latency, cost, draft quality), IAM, SQS redelivery and DLQ behaviour, Aurora locking.

## Before deploying (Phase 0, team; needs AWS access)

The Phase 1 pull request adds `ai` to `deploy/slices.txt`, so **its merge deploys `ai-worker`**. Do these before opening it:

Recorded 5 November 2026 from the operator's read-only CLI output:

1. **Model: done.** On-demand text models in `ap-southeast-1`: `anthropic.claude-sonnet-5` (ACTIVE), `anthropic.claude-3-haiku-20240307-v1:0` and `anthropic.claude-3-5-sonnet-20240620-v1:0` (both LEGACY). Chosen: **Claude Sonnet 5**, `arn:aws:bedrock:ap-southeast-1::foundation-model/anthropic.claude-sonnet-5`.
2. **Allowlist: done.** That ARN is the only entry in `APPROVED_BEDROCK_MODELS`.
3. **M6: done.** `get-foundation-model-availability` first returned `authorizationStatus` AUTHORIZED, `entitlementAvailability` AVAILABLE, `regionAvailability` AVAILABLE and `agreementAvailability` NOT_AVAILABLE (AWS: "access doesn't exist"; Anthropic models need the First Time Use form). A synthetic on-demand test call then succeeded: `aws bedrock-runtime converse --region ap-southeast-1 --model-id anthropic.claude-sonnet-5`, prompt "Reply with OK", `--additional-model-request-fields '{"thinking":{"type":"disabled"}}'`, no `temperature` → `stopReason` `end_turn`, 12 input and 4 output tokens. This shows the account can invoke the model and that Bedrock accepts the adapter's thinking setting; it is not the Phase 2 quality run. Quota: **3,000,000 on-demand tokens per minute** for Claude Sonnet 5 (no requests-per-minute row was listed); 2 workers × 2 calls use well under 1% of it.
4. **Invocation logging: done.** `get-model-invocation-logging-configuration` returned empty, so it is off.
5. **`bedrock_model_arn`** set in `WORKLOADS_TFVARS` in both the `plan` and `production` environments. The new validation fails the PR's plan without it. The transcribe overlays do not set it, so the variable's value is used.
6. **Deployment hold** (`docs/project/REVIEWED-INTEGRATION.md`, transcribe docs) is lifted.

## Operator steps

Steps 1 and 5 are done, in the 5 and 6 November deploys. Steps 2 to 4 and 6 are not recorded, and they wait for Nova to be deployed.

**To switch to Nova:** just before the merge, set `bedrock_model_arn` in `WORKLOADS_TFVARS`, in both the `plan` and `production` environments, to `arn:aws:bedrock:ap-southeast-1:426909276917:inference-profile/apac.amazon.nova-pro-v1:0`, and re-run the pull request's plan. Expect only the `ai-worker` setting and policy to change, plus the image roll, with 0 destroyed. The validation accepts the old and new formats, so the plan works before and after the change.

1. **Deploy `ai-worker` (the Phase 1 merge).** Read the PR plan. Expect: `ai-worker`, its role, its policy (Bedrock on the one model ARN only) and log group, and the `ai-q` mapping (`enabled = true` because the overlay sets `event_sources_enabled = true`; max concurrency 2) to be added; existing functions to roll to the new image at apply (the PR preview shows them unchanged, because it uses the live Core digest); **0 to destroy**; and no foundation change other than the known budget drift. Nothing reaches Bedrock: `AI` is not in the overlay's `enabled_job_kinds`.
2. **Smoke test.** Invoke `ai-worker` directly with a synthetic SQS event for a job on a seeded manual note: `eventSource` `aws:sqs`, `eventSourceARN` = `ai-q`'s ARN (checked), body `{"schemaVersion":1,"kind":"AI","jobId":"<id>"}`. Expect `{"batchItemFailures":[]}`, a DRAFT proposal and `AI_COMPLETED` in the audit log.
3. **Quality gate (Phase 2).** `AWS_ADAPTERS_ENABLED=1 python scripts/evaluate-ai-quality.py --live-bedrock <model ARN> --split development --output ...`, then `--split holdout`: 120 synthetic records. Compare with the Qwen baseline in `docs/changes/ai-quality/RESULTS.json`; record latency, tokens and cost per request below. Step 5 waits on an acceptable result.
4. **Pre-check.** Count the AI jobs waiting since go-live: `SELECT count(*), min(created_at) FROM jobs WHERE kind='AI' AND status='PENDING';` (select on `jobs`, not `outbox`). They are sent as soon as `AI` is enabled; one whose owner, source or client has moved since fails at once with its code (`STALE_JOB_OWNER`, `VERSION_CONFLICT`, `STALE_JOB_STATE`) without calling Bedrock, and frees its source if the source is still the queued version. Default: let them run (concurrency 2 bounds the burst; one Bedrock request each). Only if the count is large or old, mark them FAILED instead, in one transaction, with the `on_terminal` guard (source version equal to the payload's `sourceVersion`, `aiStatus` still `AI_REQUESTED`, not a summary job). Record the count and the choice here.
5. **Turn on `AI`:** the operator adds `"AI"` to `enabled_job_kinds` in `WORKLOADS_TFVARS`, in both the `plan` and `production` environments. The overlays no longer set this list (`tofu/workloads/functions.tofu:7-13`). It takes effect on the next manual Deploy run or the next merge that touches a deploy path. The plan should change only the publisher's `ENABLED_JOB_KINDS`.
6. **In-account checks** (record here and in `docs/project/TEST-EVIDENCE.md`): Agent A gets a draft from a manual note, Agent B is refused; approval stays a separate step; a stale source fails with its code; a malformed answer costs one call; a refusal fails on the first attempt with its code; throttling is retried once; a duplicate creates no second draft; a DLQ replay is handled; a delivery killed mid-call ends `FAILED` by the third receive and the Agent can request again; `jobs.error` shows the code; multi-chunk and summary-retry requests get 422; no source text in logs or audit; the `AI_COMPLETED` audit object reaches B10.

### Waiting requests (accepted)

Core accepts AI requests on cloud today, and the UI does not hide the button. Until step 5 takes effect, those jobs wait `PENDING`, the source stays `AI_REQUESTED`, and an Agent who tries again within 90 minutes gets 409 `SOURCE_STATE_CONFLICT`. The team accepted this because the release is close; step 5 sends them. After 90 minutes the Agent can take the source over, as in the next section.

### Stuck sources

**Agents can now recover these themselves, with no SQL (PROPOSED on `fix/live-crm-blockers-2026-11-06`).** `GET .../interaction-sources` and `GET .../interaction-sources/{id}` add `aiStale: true` to a source waiting on AI when its newest non-summary AI job meets one of these:

- The job is `FAILED`: stale at once.
- The job is unfinished and has no unexpired lease: stale 90 minutes after `outbox.published_at`, or after `jobs.created_at` if it was never published. The retry window of about 72 minutes starts at publication, so a backlogged job is not flagged early.

A job `RUNNING` under an unexpired lease is never stale. The source card then offers **Request again** and **Write summary**, using the existing `POST .../ai-jobs` and `POST .../manual-decision`. In one transaction, with the usual owner and version checks, Core marks an unfinished old job `FAILED` with the `AI_TIMEOUT` text below and keeps its row. A job that had already failed keeps its error. Core records `AI_FAILED` once after commit if it changed the job. A source that is not stale still gets 409. A late result from the old job saves nothing: `still_claimed` refuses it and a redelivery is acknowledged as a duplicate. Both actions also clear `aiError`. Nothing recovers a source automatically.

The rest of this section is for an operator who needs to look or act directly.

A source stays `AI_REQUESTED` (every retry gets 409) if its job never reaches a terminal state: the third delivery's own transaction failed, or every delivery failed before a claim (for example a startup error), so the messages went to the DLQ with the job still `PENDING`. It also stays so if the source itself was saved again after the request (for example by a channel or transcription update) and the job then failed: the failure leaves a newer source version alone, as the local worker does. Find them:

```sql
-- Sources waiting on AI whose newest AI job will not finish by itself.
SELECT j.id, j.status, j.attempts, j.lease_until, j.updated_at, o.status AS outbox, o.published_at,
       r.id AS source_id, r.version AS source_version, j.payload::jsonb->>'sourceVersion' AS queued_version
FROM records r
JOIN LATERAL (SELECT * FROM jobs j
              WHERE j.kind = 'AI' AND j.payload::jsonb->>'sourceId' = r.id
                AND j.payload::jsonb->>'summaryProposalId' IS NULL
              ORDER BY j.created_at DESC LIMIT 1) j ON true
JOIN outbox o ON o.job_id = j.id
WHERE r.kind = 'source'
  AND r.data::jsonb->>'aiStatus' = 'AI_REQUESTED'
  AND ((j.status = 'RUNNING' AND j.lease_until < extract(epoch FROM now()))
       OR (j.status = 'PENDING' AND o.status = 'PUBLISHED')
       OR j.status = 'FAILED');
```

A `PENDING` row with a `PUBLISHED` outbox row is normal for up to about 72 minutes (3 receives × 1440 s visibility); only older ones, with the message in `ai-q`'s DLQ, are stuck. A `PENDING` row whose outbox row is still `PENDING` is not stuck: it waits for `AI` to be enabled. For a `RUNNING` or `PENDING` job, fix the cause (for example the model configuration), then redrive the DLQ message: the worker either runs the job or, at the reclaim limit, fails it and frees the source, with audit. For a `FAILED` job (the source moved on), or if the DLQ message is gone, in one transaction set any unfinished job `FAILED` with `error = 'AI_TIMEOUT: The worker stopped before finishing; request a new draft.'` and the source `aiStatus = 'FAILED'` with `aiError` the job's error, bumping the source's `version` in both the column and the JSON; record the job and source IDs here.

### Rollback

- Remove `AI` from `enabled_job_kinds` in `WORKLOADS_TFVARS`, then run a Deploy: new sends stop, pending jobs stay in the outbox. New requests then wait `PENDING` again (above). During a long rollback an Agent can recover each source after 90 minutes.
- To stop consumption at once, also add `ai-q = false` to the overlay's `event_source_state_overrides`. That map is replaced whole, so keep the audio entries.
- Removing `ai` from `deploy/slices.txt` destroys `ai-worker`; the merge's destroy guard refuses it, so it needs a manual Deploy run from `main` with `allow_destroy` after reading the plan.

## Open points

- **Model and allowlist:** the allowlist holds only the Nova Pro APAC profile, for this account (see the top of this page). Changing the model takes a code PR and the tfvars change, and a profile in other regions also needs `bedrock_apac_regions` in `tofu/workloads/iam.tofu` checked. Later text on this line about Claude settings is history: those settings are removed. The Sonnet 5 request settings come from Anthropic's model documentation; the M6 test call confirmed Bedrock accepts the thinking setting, and Phase 2 exercises the full two-call request.
- **Cost.** At Anthropic's list price for Claude Sonnet 5 ($2 per million input tokens, $10 per million output; confirm the Bedrock Singapore price on the AWS pricing page), a typical draft is about $0.016 (≈3,000 input and 1,000 output tokens over two calls) and the worst case about $0.055 (12,000-character note, both output caps reached). The Phase 2 run over 120 records is about $2–7. Bounds: drafts only on an Agent's request, one per source at a time, at most 2 at once, at most 2 calls each with capped output, no SDK retries, one retry for throttling. There is **no spending cap**: the project budget is USD 400 for weeks 5–12 with no credits (`IMPLEMENTATION-PLAN.md`, `MIGRATION-REVIEW.md` M11), and the foundation's USD 400 monthly budget is an alert only (`OPENTOFU.md`). A Bedrock-filtered budget alert, or a Budgets action that attaches a deny on `bedrock:InvokeModel`, would be a separate reviewed change.
- **Deferred after v1:** multi-chunk orchestration and a Bedrock summary retry.
- **Audio:** drafts from audio transcripts wait on the transcribe `active` rollout; until then cloud AI works from manual notes and channel text.
- **Overlay ownership:** the transcribe overlays no longer set `enabled_job_kinds`, but they still replace the event source and schedule override maps whole, for every slice. Merging them with the variable's maps is a later cleanup for the transcribe owner.
- **Measurements to fill in:** Phase 2 latency, tokens and cost per request; the Nova Pro APAC price, since the cost figures above are for Claude Sonnet 5.
