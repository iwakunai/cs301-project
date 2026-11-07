"""AI Worker (F4): ai-q consumer, drafts one interaction proposal per AI job with Bedrock Converse.

Three steps, no transaction open across the model call:
  1. Read and check the job's owner, source and client versions (Tx 1). A duplicate delivery of a job
     whose result is saved is acknowledged without calling Bedrock.
  2. Call BedrockProposals (masking, grounding, fallback; app.aws.providers) with no transaction open.
  3. Re-check the lease and versions, save the DRAFT proposal and complete the job (Tx 2,
     features.execute_job). Approval stays a separate human step in Core.

Failures: a malformed answer, a refusal (for example AccessDenied) or a bad model configuration fails
the job at once; throttling or a timeout is retried once. A terminal failure sets the source's
aiStatus=FAILED in the same transaction, so the Agent can request again. A delivery that dies before
recording anything (timeout, out-of-memory) is failed by the delivery that finds its expired lease at
RECLAIM_LIMIT attempts, inside the queue's three receives. Summary-only jobs reuse the same
lease, source/proposal fences and queue; they never rerun task extraction or alter source state.
"""
import os

from . import _jobs, bootstrap, queue_arn

log = bootstrap("ai")

SERVICE = {"id": "ai-worker", "name": "AI worker", "role": "SERVICE"}
# Past the 240 s function timeout, inside the 1440 s (6 x 240 s) queue visibility.
LEASE_SECONDS = 270
# Deliveries that may die without recording an outcome before the next one fails the job (ai-q max receive 3).
RECLAIM_LIMIT = 2
# Throttling and timeouts are retried once (two attempts in total), as in the local worker.
TRANSIENT = {"AI_TRANSPORT", "AI_TIMEOUT"}
TRANSIENT_ATTEMPTS = 2

STOPPED = "AI_TIMEOUT: The worker stopped before finishing; request a new draft."
CONFIGURATION = "AI_CONFIGURATION: The AI model is not configured for this deployment; review the source manually."
GENERIC = "AI processing failed; retry or review the source manually."


def make_provider():
    """Built per job, not at import: a bad model configuration then fails the job and frees its source
    instead of failing every delivery before a claim."""
    from app.aws import providers
    return providers.BedrockProposals(os.getenv("BEDROCK_MODEL_ARN", ""), providers.APPROVED_BEDROCK_MODELS)


def _inputs(c, job):
    """Same owner and version checks as features.execute_job, before any Bedrock call."""
    from app import features
    payload = job["payload"]
    client = features.find(c, "client", job["client_id"])
    owner = features.find(c, "user", client["assignedAgentId"]) if client else None
    if (not client or client["status"] == "DELETED" or not payload.get("ownerId")
            or client["assignedAgentId"] != payload["ownerId"] or not owner or owner["status"] != "ACTIVE"):
        features.fail(409, "STALE_JOB_OWNER", "Queued work no longer matches the current client owner.")
    source = features.child(c, "source", payload["sourceId"], client["id"])
    features.check_version(source, payload["sourceVersion"])
    features.check_version(client, payload["clientVersion"])
    proposal = None
    if payload.get("summaryProposalId"):
        proposal = features.child(c, "proposal", payload["summaryProposalId"], client["id"])
        features.check_version(proposal, payload["proposalVersion"])
        if (proposal["sourceId"] != source["id"] or proposal.get("sourceVersion") != source["version"]
                or proposal.get("clientVersion", client["version"]) != client["version"]
                or proposal["status"] not in {"DRAFT", "CLARIFICATION_REQUESTED"}
                or proposal.get("proposedSummary", "").strip() or proposal.get("summaryJobId") != job["id"]):
            features.fail(409, "STALE_SUMMARY_JOB", "The saved draft changed before summary processing.")
    elif source["aiStatus"] != "AI_REQUESTED":
        features.fail(409, "STALE_JOB_STATE", "Source is no longer awaiting AI processing.")
    return source, client, proposal


def _work(job):
    from app import db, features
    with db.tx() as c:
        _jobs.still_claimed(c, job)
        result = _jobs.prior_result(c, job)
        if result is not None:
            return _jobs.complete(c, job, result)
        source, client, proposal = _inputs(c, job)
    provider = make_provider()
    drafted = provider.retry_summary(proposal, source, client) if proposal is not None else provider.propose(source, client)
    diagnostics = drafted.get("aiDiagnostics", {})
    # Counts and fixed status only: never log notes, model replies or task wording.
    log.info("AI draft outcome pipeline=%s facts=%s task_candidates=%s model_task_drafts=%s rejected_task_drafts=%s summary=%s rejected_task_reasons=%s summary_reason=%s",
             diagnostics.get("pipelineVersion", "legacy"), len(drafted.get("structuredFacts", [])),
             len(drafted.get("proposedUndatedTasks", [])), diagnostics.get("taskDraftsAccepted", 0),
             diagnostics.get("taskDraftsRejected", 0), drafted.get("summaryStatus", "UNAVAILABLE"),
             diagnostics.get("taskDraftRejectionReasons", {}), diagnostics.get("summaryReason", "UNKNOWN"))
    with db.tx() as c:
        _jobs.still_claimed(c, job)
        # execute_job re-checks owner, versions and aiStatus before saving the draft.
        return _jobs.complete(c, job, features.execute_job(c, job, ai_result=drafted))


def _terminal(error, job):
    from app import ai
    from app.aws.common import CloudConfigurationError
    if isinstance(error, ai.AIError):
        return error.code not in TRANSIENT or job["attempts"] >= TRANSIENT_ATTEMPTS
    if isinstance(error, CloudConfigurationError):
        return True
    return _jobs.is_terminal(error, job)


def _failure_message(error):
    """Codes and fixed text only, never source text."""
    from fastapi import HTTPException
    from app import ai
    from app.aws.common import CloudConfigurationError
    if isinstance(error, _jobs.WorkerStopped):
        return STOPPED
    if isinstance(error, ai.AIError):
        return f"{error.code}: {error.message}"
    if isinstance(error, CloudConfigurationError):
        return CONFIGURATION
    if isinstance(error, HTTPException) and isinstance(error.detail, dict) and error.detail.get("code"):
        return f"{error.detail['code']}: {error.detail.get('message', '')}"
    return GENERIC


def _on_terminal(c, job):
    """Free the source for a new request, under the local worker's guard (app/worker.py)."""
    from app import features, records
    payload = job["payload"]
    if payload.get("summaryProposalId"):
        return
    source = features.find(c, "source", payload["sourceId"])
    if source and source["version"] == payload["sourceVersion"] and source["aiStatus"] == "AI_REQUESTED":
        error = c.execute("SELECT error FROM jobs WHERE id=?", (job["id"],)).fetchone()["error"]
        source.update(aiStatus="FAILED", aiError=error)
        records.save(c, "source", source, expected=source["version"])


def process_one(job_id, now=None):
    return _jobs.run(job_id, kind="AI", service=SERVICE, lease_seconds=LEASE_SECONDS, work=_work,
                     failure_message=_failure_message, now=now, terminal=_terminal, on_terminal=_on_terminal,
                     reclaim_limit=RECLAIM_LIMIT)


def handler(event, context):
    from app.aws.messaging import process_sqs_batch
    return process_sqs_batch(event, expected_queue_arn=queue_arn(os.getenv("AWS_QUEUE_URL_AI_Q"), "AWS_QUEUE_URL_AI_Q"),
                             allowed_kinds={"AI"}, process=lambda kind, job_id: process_one(job_id))
