# Cloud AI whole-source drafts and summary retry - 7 November 2026

Status: PROPOSED on `fix/ai-cloud-source-and-summary-retry-2026-11-07`, based on fetched main `1afd740d5fa9cb22b53226de0ed0d5dd136dd75f`. No merge, deployment, live model invocation or AWS configuration change was performed in this implementation session.

## Problem and resulting behavior

Cloud Core and the Bedrock adapter previously reused local chunking as a cloud admission limit. A 61-passage source of only 1,036 characters was refused with `AI_INPUT_LIMIT`, while 60 passages passed. Cloud summary-only retry was explicitly refused with `AI_SUMMARY_RETRY_UNAVAILABLE` despite the existing review UI offering recovery.

Cloud admission now checks the complete masked source independently of local Ollama chunks. It sends all accepted passages with stable global sentence IDs, without first/last sampling or silent truncation. The same checks run before enqueue and again in the provider. Local chunking is unchanged.

| Bound | Behavior |
|---|---|
| Masked source | At most 12,000 characters |
| Source passages | At most 240, after the existing sentence/wrapped-line segmentation |
| Prepared prompt | Existing conservative token estimate plus requested output must fit 16,000; includes instructions, serialized data and, for synthesis, schema/examples |
| Full-draft attempt | One extraction call, at most 2,400 output tokens; at most one optional synthesis call, at most 900 output tokens |
| Summary-retry attempt | One synthesis call, at most 900 output tokens; no task re-extraction |
| Existing timing | SDK read 75 seconds/connect 3 seconds/no SDK retries; optional synthesis skipped after 85 seconds; Lambda 240 seconds and lease 270 seconds unchanged |

The estimate is an application cost/time guard, not an exact tokenizer or a claim about model context capacity. Escaped Unicode/large passage overhead can hit it before the character cap. Existing category limits (six IDs per category) and twelve model task suggestions remain; inclusion of the whole source does not guarantee complete task detection or summary accuracy. Existing job transient retries remain bounded to two attempts, so a full job can incur more than two calls across attempts. SQS visibility remains 1,440 seconds: retry delays remain an existing operational limitation, not a new latency improvement.

## Summary-only recovery

The existing summary-jobs endpoint authorizes the Agent, checks current owner/client/source/proposal versions, requires an editable proposal with an empty summary, and saves one bound AI job. The worker checks owner, active status, versions, proposal status and summary-job binding before inference; the existing lease and transaction checks repeat freshness checks before saving.

Only synthesis runs, using re-masked saved facts and bounded source context. Successful output updates summary/evidence/diagnostic fields through the existing save whitelist. Selected tasks, task wording and origin metadata, dismissed suggestions, issue resolutions and source state remain intact. Duplicate completed delivery does not invoke the model. Rejected/malformed synthesis leaves the summary unavailable; transient transport errors use existing bounded job retry. A terminal summary-job failure does not mark the original source failed. Agents can still write a summary manually. Approval and creation of authoritative interactions/tasks remain separate actions.

Pipeline diagnostic version: `2026-11-07.cloud-source-summary`. No request/response payload or task wording is added to logs.

## Model, sanitization and PII review

On 7 November the operator supplied the worker's `BEDROCK_MODEL_ARN`, identifying **Amazon Nova Pro through `apac.amazon.nova-pro-v1:0`**, called from Singapore. This matches the source allowlist. A separate Claude application profile shown in the console only establishes that the profile exists. It is not evidence the CRM calls it. No model switch is part of this change. To inspect configuration: Singapore Lambda -> `g4t1-crm-prod-ai-worker` -> Configuration -> Environment variables -> only `BEDROCK_MODEL_ARN`; view that profile in Bedrock's system-defined profiles. An actual invocation receipt is separate from configuration evidence.

`ai.minimize_mapped` masks stored client names/contact/address/postcode/birth-date fields and common email, NRIC, labelled identifier, card and long digit patterns. Both initial drafts and summary retries apply minimization before inference. Original text is retained in the authorized CRM/source storage and quotes are restored for review; masking is not original deletion. Unknown third-party names, new free-text addresses and unusual identifiers can pass. No comprehensive anonymization, managed PII detection or new Bedrock Guardrail is introduced. The provider masking notice now states this limitation accurately.

Source text is supplied as untrusted user data, with instructions to ignore embedded commands; it is never executed as code and no model tools are configured. Strict response schemas, citation/date/claim checks, authorization/version fences and human approval constrain output use. These checks do not prove immunity to prompt injection or semantic fabrication. The browser regression verifies HTML-like text remains literal text with no executable image element/dialog; it is not a comprehensive XSS/security audit.

APAC inference can route outside Singapore within the selected profile's destinations. Do not describe it as Singapore-only processing or infer compliance/zero retention. Application outcome logs contain counts/fixed statuses, not source/model payloads. Live Bedrock invocation logging/retention were not rechecked; historical settings are not current proof. AWS documents that optional invocation logging can capture complete requests/responses.

Primary references inspected 7 November 2026: [Nova Pro model card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-nova-pro.html) (300K-token context), [data protection](https://docs.aws.amazon.com/bedrock/latest/userguide/data-protection.html), [invocation logging](https://docs.aws.amazon.com/bedrock/latest/userguide/model-invocation-logging.html), [cross-region inference](https://docs.aws.amazon.com/bedrock/latest/userguide/cross-region-inference.html). Model maximum capacity is deliberately not the application input limit.

## Validation and release gates

- Full isolated backend: **1,570 passed / 51 skipped**, live tests excluded. Final new-file rerun after the legacy missing-facts default: **29 passed** (includes the additional legacy case); focused combined AI/provider selection before that final default: **188 passed**.
- **36 browser cases passed**, including literal markup, selected-task retention during retry, unsaved-change blocking, task-origin labels and desktop/mobile task editing. Synthetic component fixtures only.
- Normal and Cognito TypeScript/Vite release builds passed; Cognito bundle exclusion passed. Repository guard and its four regression cases passed. Whitespace check is recorded with the final commit.
- Provider doubles verify 60/61/100/240-passage coverage, 12,000/12,001 boundaries, early passage/prompt refusal, beginning/middle/end evidence, masking on both calls, one-call summary retry, stale owner/source/client/proposal/job fences, malformed/invented-citation refusals and bounded transient retry.

No new endpoint, table/migration, Lambda, queue, schedule, IAM permission, model, infrastructure or deployment workflow. Publish the corrected backend through the existing reviewed release with the complete deployed slice list and current rollout settings preserved. The SPA already contains the retry control; no production UI change is required here.

After deployment, use separate synthetic sources: one >60 passages but under limits; a dated action near its end; one blank-summary saved draft with chosen/dismissed tasks. Verify outcome logs show the new pipeline, compare every saved choice before/after retry, confirm no approved interaction/task was created, and review model quality against the original. Verify refusal above limits saves no job. Measure actual latency, token usage/cost and failure behavior; offline inclusion tests do not establish these. Check Bedrock logging/retention read-only without enabling payload logging. Never paste private text or full environment values into evidence.

Rollback uses the previous reviewed backend image through the existing deployment workflow. A rollback restores the earlier input/retry limitation; retain saved sources/proposals/queue contents. No purge, deletion, backfill or infrastructure teardown is needed.
