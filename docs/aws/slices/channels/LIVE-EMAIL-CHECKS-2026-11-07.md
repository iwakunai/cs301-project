# Shared email live checks and task-draft issue - 7 November 2026

Operator-reported controlled tests in account426909276917/prod/ap-southeast-1 during the authorized receiving rollout. User performed the email sends, client preparation, PDF classification and AI request; assistant read reports/safe diagnostics and implemented a local follow-up only. No new assistant AWS write, IAM/pool/queue/publication configuration, schema or deployment change. Last applied metadata remains accepting=true/mime-q=true/email_intake_available=false. Deployment baseline04224fc/reused backend-82b1ffc8ea9ceb4406df91145c103375d5dc72d2/full slices remain prior dated evidence, not a new digest readback.

## Actual reported outcomes

- First controlled plain-text email appeared in the intended client's sources with Awaiting review status.
- Second email and one PDF arrived; the operator reports original access worked and the document was initially available for classification. The operator then chose a category. Processing subsequently completed and extracted candidates appeared. No evidence decision or interaction approval was submitted according to the operator.
- The operator also explicitly requested an AI draft. The displayed task list contained copied line fragments. The supplied counts-only log at04:40:37UTC/12:40:37Singapore confirms pipeline2026-11-06.task-drafts, facts5/task_candidates4/model_task_drafts0/rejected_task_drafts2/summaryUNAVAILABLE; requestf7862065-8896-54f5-956c-430d2565716a. Invocation succeeded, but draft quality/summary did not. This confirms the earlier pipeline is deployed, not the individual reason for either rejection.

These are direct operator reports and a safe log line, not independent assistant browser/API review. Exact message/source counts, raw headers, object versions/digests, candidate accuracy, latency, audit delivery and current queue/DLQ counts were not independently captured. No private sender/name/body, raw email/provider export or credentials are retained. Earlier no-AI/no-classification instructions describe the initial test stage; the later explicit user actions supersede that observation scope without implying automatic behavior.

## Remaining acceptance and recovery

Actual source/attachment access and processing are supported for these cases. Duplicate/refusal/authentication-negative/other-role/audio behavior, candidate decisions/approval and KYC-only Reply-To remain separate acceptance gates. The task issue is addressed by a PROPOSED follow-up in [email wrapping](../../../changes/ai-task-drafts/EMAIL-WRAPPING-2026-11-07.md); do not claim improved Nova quality before reviewed deployment and fresh inference. Summary failure is not claimed fixed. Keep publication off while tests continue.

Ordinary receiving, versioned storage/KMS/SQS/Lambda/SQL/audit work and document-provider usage incur costs. AI adds the existing bounded Bedrock calls. No added capacity/allocation/model/profile or permissions are required by the correction. Preserve unapproved sources/evidence/candidates and job/audit lineage; no cleanup/purge/replay/automatic approval. Pause through reviewed accepting/publication/consumer controls if needed, keeping resources present. Recording these outcomes is not new deployment/merge authority.
