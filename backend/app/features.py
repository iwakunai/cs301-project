"""Client-scoped F4-F6 application operations.

The HTTP adapter calls ordinary methods in Core. Jobs are durable intents;
the independent worker calls execute_job. Configured local providers produce
reviewable candidates and cannot promote AI/OCR output directly into client fields.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from email import policy
from email.parser import BytesParser
import hashlib
import hmac
import json
import os
import re
import time
import base64
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError, StrictBool

from . import ai, channels, db, jobs, records, storage, media, risk as risk_rules
from .auth import current_user
from .core import authorize_client, ClientCreate, ClientPatch, validated_profile
from .errors import fail

router = APIRouter(prefix="/api/v1")
Actor = Annotated[dict, Depends(current_user)]
Band = Literal["LOW", "MEDIUM", "HIGH"]
Priority = Literal["LOW", "MEDIUM", "HIGH"]
Channel = Literal["IN_PERSON", "PHONE_AUDIO", "EMAIL", "WHATSAPP_MESSAGE", "INTERNAL_NOTE"]
DocumentType = Literal["IDENTITY_CARD", "PASSPORT", "PROOF_OF_ADDRESS", "BANK_STATEMENT",
                       "INCORPORATION_DOC", "PAYSLIP", "SOURCE_OF_WEALTH_DECLARATION",
                       "BROKERAGE_STATEMENT", "PROPERTY_SALE_DOC", "BUSINESS_OWNERSHIP_DOC",
                       "COMPANY_FINANCIAL_STATEMENT", "INHERITANCE_GIFT_DOC", "EMPLOYER_LETTER"]
DOCUMENT_CATEGORIES = set(DocumentType.__args__)


def now():
    return datetime.now(timezone.utc).isoformat()


def ident(prefix):
    return f"{prefix}-{uuid4().hex}"


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Versioned(Input):
    expectedVersion: int = Field(ge=1)


class SourceInput(Input):
    channel: Channel
    title: str = Field(min_length=1, max_length=200)
    rawContent: str = Field(min_length=1, max_length=32000)
    metadata: dict[str, str] | None = None


class MimeInput(Input):
    mime: str = Field(min_length=1, max_length=2 * 1024 * 1024)


class ChannelAttachment(Input):
    fileName: str = Field(min_length=1,max_length=200)
    mimeType: str = Field(max_length=100)
    documentType: DocumentType = "BANK_STATEMENT"
    dataBase64: str = Field(min_length=1,max_length=1500000)


class ClassifyInput(Input):
    documentType: DocumentType
    expectedVersion: int = Field(ge=1)


class MockMessage(Input):
    clientId: str = Field(min_length=1, max_length=100)
    messageId: str = Field(min_length=1, max_length=200)
    sender: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=32000)
    attachments: list[ChannelAttachment] = Field(default_factory=list,max_length=5)


class UploadInput(Input):
    fileName: str = Field(min_length=1, max_length=200)
    fileSizeBytes: int = Field(ge=1, le=20 * 1024 * 1024)
    mimeType: str = Field(max_length=100)
    sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


class EvidenceInput(UploadInput):
    documentType: DocumentType


class AiRequest(Versioned):
    expectedClientVersion: int = Field(ge=1)


class TaskDraft(Input):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(max_length=4000)
    dueDate: date
    priority: Priority


class TaskCreate(TaskDraft):
    status: Literal["PENDING", "IN_PROGRESS"] = "PENDING"
    inAppReminderEnabled: bool = True
    reminderNotice: str = Field(default="In-app reminder; no client message is sent.", max_length=300)
    linkedInteractionId: str | None = None


class TaskUpdate(Versioned):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    dueDate: date | None = None
    priority: Priority | None = None
    status: Literal["PENDING", "IN_PROGRESS", "COMPLETED", "CANCELLED"] | None = None
    inAppReminderEnabled: bool | None = None


class ProposalFields(Input):
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=254)
    address: str | None = Field(default=None, max_length=400)
    city: str | None = Field(default=None, max_length=100)
    postalCode: str | None = Field(default=None, max_length=20)


class ReviewIssueResolution(Input):
    issueId: str = Field(min_length=1, max_length=100)
    disposition: Literal["RESOLVED", "EXCLUDED"]
    note: str = Field(min_length=5, max_length=1000)


class ProposalUpdate(Versioned):
    proposedSummary: str | None = Field(default=None, min_length=1, max_length=8000)
    proposedClientFields: ProposalFields | None = None
    proposedFollowUpTasks: list[TaskDraft] | None = Field(default=None, max_length=30)
    dismissedUndatedTaskQuotes: list[Annotated[str, Field(min_length=1, max_length=3000)]] | None = Field(default=None, max_length=30)
    reviewIssueResolutions: list[ReviewIssueResolution] | None = Field(default=None, max_length=100)


class ProposalDecision(AiRequest):
    decision: Literal["APPROVE", "REJECT", "CLARIFY"]
    feedback: str = Field(default="", max_length=4000)


class ManualDecision(AiRequest):
    decision: Literal["APPROVE", "REJECT"]
    manualSummary: str = Field(min_length=1, max_length=8000)
    tasks: list[TaskDraft] = Field(default_factory=list, max_length=30)


class WealthSource(Input):
    category: Literal["EMPLOYMENT_INCOME", "INVESTMENT_PORTFOLIO", "PROPERTY_SALE", "BUSINESS_OWNERSHIP", "INHERITANCE_GIFT", "OTHER"]
    declaredAmount: str | None = Field(default=None, max_length=40)
    currency: Literal["SGD", "USD", "EUR", "GBP", "AUD"] | None = None
    ownerName: str | None = Field(default=None, max_length=100)
    ownershipPercent: str | None = Field(default=None, max_length=20)
    description: str = Field(default="", max_length=1000)


class Declarations(Versioned):
    notes: str = Field(min_length=5, max_length=8000)
    sourceOfFunds: str = Field(default="", max_length=1000)
    sourceOfWealth: str = Field(default="", max_length=1000)
    declaredFields: dict[str, str] = Field(default_factory=dict, max_length=40)
    wealthSources: list[WealthSource] = Field(default_factory=list, max_length=6)


class CandidateDecision(Input):
    candidateId: str = Field(min_length=1, max_length=100)
    disposition: Literal["APPROVED", "REJECTED", "OVERRIDDEN"]
    value: str | None = Field(default=None, min_length=1, max_length=400)
    reason: str = Field(min_length=5, max_length=1000)


class OnboardingDecision(Versioned):
    expectedClientVersion: int = Field(ge=1)
    decision: Literal["APPROVED", "REJECTED", "ADDITIONAL_EVIDENCE_REQUESTED"]
    notes: str = Field(min_length=5, max_length=8000)
    candidateOverrides: dict[str, str] = Field(default_factory=dict)
    candidateDecisions: list[CandidateDecision] = Field(default_factory=list, max_length=200)


class Reason(Versioned):
    reason: str = Field(min_length=5, max_length=4000)


class RiskConfirmation(Reason):
    confirmedBand: Band
    nextReviewDate: date


class RiskInputs(Reason):
    pepIndicator: StrictBool
    highRiskGeography: StrictBool
    complexOwnership: StrictBool
    multipleWealthSources: StrictBool
    materialUnresolvedDiscrepancy: StrictBool
    missingImportantEvidence: StrictBool


class ContactInput(Versioned):
    channel: Literal["EMAIL", "PHONE", "REGISTERED_MAIL", "IN_PERSON"]
    target: str = Field(min_length=1, max_length=300)
    contactEvidence: str = Field(default="", max_length=4000)


class ResponseInput(Versioned):
    evidenceNotes: str = Field(min_length=5, max_length=8000)
    contactAttemptId: str = Field(min_length=1, max_length=100)


class Completion(ResponseInput):
    contactAttemptId: str | None = None
    confirmedBand: Band
    nextReviewDate: date


def check_version(row, expected, field="version"):
    if row.get(field, 1) != expected:
        fail(409, "VERSION_CONFLICT", "The record changed. Refresh before deciding.")


def child(conn, kind, record_id, client_id):
    row = records.load(conn, kind, record_id)
    if not row or row.get("clientId") != client_id:
        fail(404, "NOT_FOUND", "Record not found for this client.")
    return row


def find(conn, kind, record_id):
    row = conn.execute("SELECT data FROM records WHERE kind=? AND id=?", (kind, record_id)).fetchone()
    return json.loads(row["data"]) if row else None


def save(conn, kind, row, client_id, expected=None):
    # Canonical records helper owns version increment and optimistic SQL guard.
    return records.save(conn, kind, row, client_id=client_id, expected=expected)


def mark(request: Request, action, entity, entity_id, client_id):
    # Root middleware captures independently after the domain transaction commits.
    request.state.audit_action = action
    request.state.audit_entity_type = entity
    request.state.audit_entity_id = entity_id
    request.state.audit_client_id = client_id


AI_WAITING = {"AI_REQUESTED", "GENERATING"}
AI_STALE_SECONDS = 90 * 60  # past the ai-q retry window of about 72 minutes
AI_STOPPED = "AI_TIMEOUT: The worker stopped before finishing; request a new draft."


def _latest_ai_jobs(conn, client_id):
    """Newest non-summary AI job for each of the client's sources, with its publication time."""
    rows = conn.execute("SELECT j.id AS id,j.status AS status,j.payload AS payload,j.lease_until AS lease_until,"
                        "j.created_at AS created_at,o.published_at AS published_at "
                        "FROM jobs j LEFT JOIN outbox o ON o.job_id=j.id WHERE j.client_id=? AND j.kind='AI' "
                        "ORDER BY j.created_at DESC LIMIT 500", (client_id,)).fetchall()
    latest = {}
    for row in rows:
        payload = json.loads(row["payload"])
        if not payload.get("summaryProposalId"):
            latest.setdefault(payload.get("sourceId"), dict(row))
    return latest


def _ai_job_stale(job, now_seconds):
    """Whether a source waiting on this job can no longer expect a result from it.

    A FAILED job means the source was saved again after the request, and the failure left that newer
    version alone. Time counts from publication because the retry window starts there; a job never
    published counts from creation, so an Agent has a way out while AI is off or the publisher is failing."""
    if job["status"] == "FAILED":
        return True
    if job["status"] == "COMPLETED":
        return False
    if job["status"] == "RUNNING" and job["lease_until"] is not None and job["lease_until"] >= now_seconds:
        return False
    started = datetime.fromisoformat(job["published_at"] or job["created_at"]).timestamp()
    return now_seconds - started > AI_STALE_SECONDS


def _sources_with_stale_flag(conn, client_id, sources):
    """Public views, adding aiStale only where it is true. No query when no source is waiting on AI."""
    latest = _latest_ai_jobs(conn, client_id) if any(s.get("aiStatus") in AI_WAITING for s in sources) else {}
    moment = time.time()
    views = []
    for source in sources:
        view = source_view(source)
        job = latest.get(source["id"]) if source.get("aiStatus") in AI_WAITING else None
        if job and _ai_job_stale(job, moment):
            view["aiStale"] = True
        views.append(view)
    return views


def _release_waiting_source(conn, client_id, source, refusal):
    """Let an explicit Agent action take over a source waiting on a stale job; 409 otherwise.

    Runs inside the caller's transaction, locking the job before the caller saves the source (the
    worker's order). Returns the job this failed, for audit after commit, or None if it had failed
    already. A late result from that job cannot save a draft: the worker's still_claimed refuses it."""
    job = _latest_ai_jobs(conn, client_id).get(source["id"])
    if not job or not _ai_job_stale(job, time.time()):
        fail(409, "SOURCE_STATE_CONFLICT", refusal)
    if job["status"] == "FAILED":
        return None
    lock = " FOR UPDATE" if conn.postgres else ""
    current = conn.execute("SELECT status,lease_until FROM jobs WHERE id=?" + lock, (job["id"],)).fetchone()
    job.update(status=current["status"], lease_until=current["lease_until"])
    if not _ai_job_stale(job, time.time()):
        fail(409, "SOURCE_STATE_CONFLICT", refusal)
    if job["status"] == "FAILED":
        return None
    conn.execute("UPDATE jobs SET status='FAILED',error=?,lease_until=NULL,updated_at=? WHERE id=?",
                 (AI_STOPPED, now(), job["id"]))
    return {"id": job["id"], "kind": "AI", "client_id": client_id}


def _audit_released_job(actor, job):
    """After commit, the same event a worker failure records. mark() holds the request's own action."""
    if job:
        from .lambda_handlers import _jobs
        _jobs.audit(actor, job, "FAILED")


def source_view(source):
    """Authorized staff evidence, not the internal ingestion/provider record."""
    fields = {"id", "clientId", "channel", "title", "rawContent", "transcribedText", "transcriptSegments",
              "durationSeconds", "aiProposalId", "aiStatus", "transcriptionStatus", "version", "createdAt",
              "attachmentIds", "attachmentNotice", "transcriptionNotice"}
    result = {key: value for key, value in source.items() if key in fields}
    # The public origin is derived from a trusted server transport, never channel alone.
    # Legacy/manual EMAIL sources must not be presented as actual received mail.
    if source.get("intakeAdapter") == "SES_EMAIL_ADAPTER":
        result["captureOrigin"] = "RECEIVED_EMAIL"
    elif source.get("intakeAdapter") == "STAFF_ENTERED":
        result["captureOrigin"] = "STAFF_ENTERED"
    if isinstance(source.get("attachmentRefusals"), list) and source["attachmentRefusals"]:
        # Per-file outcomes belong to the authorized client's review. Raw headers,
        # object references and arbitrary diagnostics remain private.
        result["attachmentRefusals"] = []
        for item in source["attachmentRefusals"][:channels.MAX_ATTACHMENTS]:
            if not isinstance(item, dict):
                continue
            name = re.split(r"[\\/]", str(item.get("fileName", "attachment")))[-1]
            name = "".join(char for char in name if char.isprintable()).strip()[:200] or "attachment"
            code = item.get("code")
            result["attachmentRefusals"].append({"fileName": name,
                "code": code if isinstance(code, str) and code in channels.ATTACHMENT_REFUSALS else "ATTACHMENT_REFUSED"})
    result["sourceMetadata"] = {key: value for key, value in source.get("sourceMetadata", {}).items()
                                if key in {"timestamp", "audioFileName", "audioDurationSeconds"}}
    if source.get("transcriptSegments") is not None:
        result["transcriptSegments"] = [{key: value for key, value in segment.items()
                                          if key in {"startSeconds", "endSeconds", "text"}}
                                         for segment in source["transcriptSegments"]]
    if source.get("aiError"):
        result["aiError"] = "Draft processing did not complete. Retry processing or write a summary."
    if source.get("transcriptionError"):
        result["transcriptionError"] = "Transcription did not complete. Retry or upload a replacement recording."
    return result


def proposal_view(proposal):
    fields = {"id", "sourceId", "clientId", "version", "status", "sourceVersion", "proposedSummary",
              "summaryStatus", "summaryNotice", "summaryRetryable", "summaryJobId", "summaryStatements", "sourceEvidenceQuotes", "proposedClientFields",
              "proposedFollowUpTasks", "proposedUndatedTasks", "dismissedUndatedTaskQuotes", "structuredFacts",
              "ambiguities", "reviewIssues", "reviewIssueResolutions", "coverageNotice", "staffFeedback",
              "createdAt", "reviewedAt"}
    result = {key: value for key, value in proposal.items() if key in fields}
    # Public origin labels and a bounded outcome, never private diagnostics or
    # raw rejection details. Missing legacy metadata does not imply AI failure.
    if isinstance(result.get("proposedUndatedTasks"), list):
        result["proposedUndatedTasks"] = [
            {**task, "draftMethod": "SOURCE"} if not task.get("draftMethod")
            and task.get("extractionMethod") in {"MODEL_EXTRACTED", "SOURCE_DATE_RECOVERY"}
            and task.get("sourceCategory") != "MODEL_TASK" else dict(task)
            for task in result["proposedUndatedTasks"]]
    diagnostics = proposal.get("aiDiagnostics")
    if isinstance(diagnostics, dict):
        accepted, rejected = diagnostics.get("taskDraftsAccepted"), diagnostics.get("taskDraftsRejected")
        if (type(accepted) is int and type(rejected) is int and 0 <= accepted <= 12
                and 0 <= rejected <= 12 and accepted + rejected <= 12):
            result["taskDraftStatus"] = ("PARTIAL" if rejected else "READY") if accepted else (
                "FALLBACK" if rejected else "EMPTY")
    if "structuredFacts" in result:
        result["structuredFacts"] = [{key: value for key, value in fact.items()
                                       if key in {"factId", "category", "quote", "speaker"}}
                                      for fact in result["structuredFacts"]]
    return result


def approved_view(interaction):
    return {key: value for key, value in interaction.items()
            if key in {"id", "clientId", "title", "channel", "summary", "keyPoints", "approvedByStaffName", "timestamp"}}


def ocr_view(conn, job):
    fields = {"jobId", "clientId", "evidenceId", "status", "progressPercent", "createdAt", "completedAt",
              "extractions", "rawText", "notice"}
    result = {key: value for key, value in job.items() if key in fields}
    evidence = find(conn, "evidence", job.get("evidenceId")) if job.get("evidenceId") else None
    if evidence and evidence.get("clientId") == job.get("clientId"):
        result["fileName"] = evidence["fileName"]
        result["acceptedAt"] = evidence.get("uploadedAt")
    if result.get("status") in {"PENDING", "RUNNING"}:
        from . import runtime
        stage = "QUEUED" if result["status"] == "PENDING" else "PREPARING"
        if runtime.is_cloud():
            binding = conn.execute("SELECT state FROM document_provider_jobs WHERE job_id=? AND client_id=?",
                                   (job.get("jobId"), job.get("clientId"))).fetchone()
            if binding:
                stage = {"PREPARING": "PREPARING", "STARTING": "PREPARING",
                         "START_UNKNOWN": "CHECKING_SAVED_JOB", "WAITING_PROVIDER": "AWAITING_RESULT",
                         "COLLECTING": "COLLECTING"}.get(binding["state"], stage)
        result["processingStage"] = stage
    if job.get("error") or job.get("errorMessage"):
        result["errorMessage"] = ("Document processing did not complete. Inspect the original. "
                                  "If a replacement is needed, reject this review and open a new cycle before uploading it.")
    candidate_fields = {"candidateId", "evidenceId", "fieldKey", "fieldLabel", "extractedValue",
                        "currentApprovedValue", "declaredValue", "valueType", "normalizedValue", "currency",
                        "parseIssue", "documentType", "incomePeriod", "confidencePercent", "pageNumber",
                        "boundingBoxLabel", "sourceQuote", "isMismatch", "isLowConfidence", "reviewReasons", "disposition",
                        "overrideValue", "decisionReason", "reviewedAt"}
    result["extractions"] = [{key: value for key, value in candidate.items() if key in candidate_fields}
                              for candidate in job.get("extractions", [])]
    return result


def onboarding_view(conn, review):
    # Never replace persisted evidence with a public projection: decisions still
    # use the complete internal jobs/source integrity and candidate identities.
    from . import reconciliation
    fields = {"clientId", "reviewVersion", "reviewCycle", "declarationStatus", "declarationNotes",
              "status", "agentDecisionNotes"}
    result = {key: value for key, value in review.items() if key in fields}
    result["activeOcrJobs"] = [ocr_view(conn, job) for job in review.get("activeOcrJobs", [])]
    # Completed OCR records do not exist while work is queued or processing.
    # Include safe job receipts in both local and cloud runtimes.
    known = {job.get("evidenceId") for job in result["activeOcrJobs"]}
    for ev in records.list_records(conn, "evidence", client_id=review.get("clientId")):
        if (ev.get("kind") != "DOCUMENT" or ev.get("uploadStatus") != "UPLOADED"
                or ev.get("documentType") == channels.UNCLASSIFIED or ev["id"] in known
                or ev["id"] in review.get("excludedEvidenceIds", [])):
            continue
        job = jobs.get(conn, ev["jobId"])
        if job["kind"] == "DOCUMENT" and job["client_id"] == review["clientId"]:
            result["activeOcrJobs"].append(ocr_view(conn, {**jobs.public(job), "clientId": review["clientId"],
                "evidenceId": ev["id"], "extractions": []}))
    checklist_fields = {"type", "category", "acceptedTypes", "label", "isMandatory", "isSatisfied", "evidenceId"}
    result["evidenceChecklist"] = [{key: value for key, value in item.items() if key in checklist_fields}
                                    for item in review.get("evidenceChecklist", [])]
    wealth_fields = {"category", "declaredAmount", "currency", "ownerName", "ownershipPercent", "description"}
    if "structuredDeclarations" in review:
        declarations = review["structuredDeclarations"]
        result["structuredDeclarations"] = {key: value for key, value in declarations.items()
                                             if key in {"sourceOfFunds", "sourceOfWealth"}}
        if "declaredFields" in declarations:
            result["structuredDeclarations"]["declaredFields"] = {
                key: value for key, value in declarations["declaredFields"].items()
                if key in reconciliation.CANDIDATE_FIELDS}
        if "wealthSources" in declarations:
            result["structuredDeclarations"]["wealthSources"] = [
                {key: value for key, value in source.items() if key in wealth_fields}
                for source in declarations["wealthSources"]]
    # Emailed documents whose sender stated no category (cloud email-adapter). They have no job in
    # flight and satisfy no checklist item until the owning Agent classifies them.
    result["unclassifiedEvidence"] = [
        {"evidenceId": ev["id"], "fileName": ev.get("fileName", "attachment"), "mimeType": ev.get("mimeType"),
         "uploadedAt": ev.get("uploadedAt"), "version": ev["version"]}
        for ev in records.list_records(conn, "evidence", client_id=review.get("clientId"))
        if ev.get("documentType") == channels.UNCLASSIFIED and ev.get("uploadStatus") == "UPLOADED"
        and ev["id"] not in review.get("excludedEvidenceIds", [])]
    if "approvedFacts" in review:
        fact_fields = {"fieldKey", "value", "valueType", "currency", "incomePeriod", "candidateId", "evidenceId", "reviewedAt"}
        result["approvedFacts"] = {name: {key: value for key, value in fact.items() if key in fact_fields}
                                   for name, fact in review["approvedFacts"].items()}
    if "approvedWealthSources" in review:
        result["approvedWealthSources"] = [{key: value for key, value in source.items() if key in wealth_fields}
                                            for source in review["approvedWealthSources"]]
    if "reconciliation" in review:
        flag_fields = {"code", "message", "fieldKey", "candidateIds", "evidenceId", "evidenceIds", "category"}
        result["reconciliation"] = {"flags": [{key: value for key, value in flag.items() if key in flag_fields}
                                               for flag in review["reconciliation"].get("flags", [])]}
    return result


@router.post("/clients/{client_id}/email-intake", status_code=201)
def email_intake(client_id: str, body: MimeInput, request: Request, actor: Actor):
    raw = body.mime.encode("utf-8")
    mail = channels.parse_mail(raw, categories=DOCUMENT_CATEGORIES, default_type="BANK_STATEMENT")
    message = mail["message"]
    with db.tx() as conn:
        client = authorize_client(conn, actor, client_id, write=True)
        result = channels.source(conn, client, "EMAIL", mail["subject"], mail["text"],
                                 {"sender": str(message.get("From", ""))[:300], "recipient": str(message.get("To", ""))[:300],
                                  "externalMessageId": mail["messageId"]}, "LOCAL_MIME_ADAPTER", mail["messageId"],
                                 hashlib.sha256(raw).hexdigest())
        result = channels.attach(conn, client, result, mail["attachments"])
    mark(request, "EMAIL_SOURCE_INGESTED", "INTERACTION", result["id"], client_id)
    return source_view(result)


def signed_message(raw):
    try:
        return MockMessage.model_validate_json(raw)
    except ValidationError:
        fail(422, "INVALID_CHANNEL_PAYLOAD", "Malformed or unsupported mock-channel payload.")


def ingest_whatsapp(conn, body, raw, adapter, *, attachments_allowed=True):
    """Signature already verified: bind the sender, dedupe, then register any attachments."""
    client = channels.bind_phone(conn, body.sender, body.clientId)
    if body.attachments and not attachments_allowed:
        fail(422, "CHANNEL_MEDIA_UNSUPPORTED", "This channel accepts text only; send documents by email or direct upload.")
    title = "Signed WhatsApp test message" if adapter == "SIGNED_WEBHOOK" else "Signed mock WhatsApp message"
    result = channels.source(conn, client, "WHATSAPP_MESSAGE", title, body.text,
                             {"sender": body.sender, "externalMessageId": body.messageId}, adapter,
                             body.messageId, hashlib.sha256(raw).hexdigest())
    attachments = []
    for item in body.attachments:
        try:
            data = base64.b64decode(item.dataBase64, validate=True)
        except ValueError:
            fail(422, "INVALID_ATTACHMENT", "Attachment encoding is invalid.")
        attachments.append((item.model_dump(exclude={"dataBase64"}), data))
    return channels.attach(conn, client, result, attachments)


@router.post("/channels/mock-whatsapp", status_code=201)
async def mock_whatsapp(request: Request):
    secret = os.getenv("LOCAL_CHANNEL_SECRET", "")
    channels.require_secret(secret)
    stamp = request.headers.get("X-Channel-Timestamp", "")
    channels.check_timestamp(stamp)
    raw = bytearray()
    async for part in request.stream():
        raw.extend(part)
        if len(raw) > channels.MAX_SIGNED_BODY:
            fail(413, "CHANNEL_TOO_LARGE", "Channel payload exceeds its bound.")
    channels.check_signature(secret, stamp, raw, request.headers.get("X-Channel-Signature", ""))
    body = signed_message(raw)
    request.state.actor = {"id": "SYSTEM:MOCK_CHANNEL", "name": "Signed mock-channel adapter", "role": "SYSTEM"}
    records.actor_id.set("SYSTEM:MOCK_CHANNEL")
    context = records.request_context.get()
    if context is not None:
        context["actor"] = request.state.actor
    with db.tx() as conn:
        result = ingest_whatsapp(conn, body, raw, "SIGNED_LOCAL_MOCK")
    mark(request, "CHANNEL_SOURCE_INGESTED", "INTERACTION", result["id"], body.clientId)
    return source_view(result)


@router.get("/clients/{client_id}/interaction-sources")
def list_sources(client_id: str, actor: Actor):
    with db.tx() as conn:
        authorize_client(conn, actor, client_id, money=True)
        return _sources_with_stale_flag(conn, client_id, records.list_records(conn, "source", client_id=client_id))


@router.get("/clients/{client_id}/interaction-sources/{source_id}")
def get_source(client_id: str, source_id: str, actor: Actor):
    with db.tx() as conn:
        authorize_client(conn, actor, client_id, money=True)
        return _sources_with_stale_flag(conn, client_id, [child(conn, "source", source_id, client_id)])[0]


@router.post("/clients/{client_id}/interaction-sources", status_code=201)
def create_source(client_id: str, body: SourceInput, request: Request, actor: Actor):
    if body.channel == "PHONE_AUDIO":
        fail(422, "AUDIO_UPLOAD_REQUIRED", "Register and upload audio bytes instead.")
    with db.tx() as conn:
        client = authorize_client(conn, actor, client_id, write=True)
        if len(body.rawContent.split()) < 8:
            fail(422, "NOTE_TOO_SHORT", "Interaction notes must contain at least 8 words.")
        source = {"id": ident("SRC"), "clientId": client_id, "channel": body.channel,
                  "title": body.title, "rawContent": body.rawContent,
                  "sourceMetadata": {"timestamp": now()}, "aiStatus": "NONE", "version": 1,
                  "createdAt": now(), "ownerAtCapture": client["assignedAgentId"],
                  "intakeAdapter": "STAFF_ENTERED"}
        if body.metadata:
            if set(body.metadata) - {"sender", "recipient", "externalMessageId"}:
                fail(422, "INVALID_METADATA", "Only sender, recipient and externalMessageId are accepted.")
            if any(len(v) > 300 for v in body.metadata.values()):
                fail(422, "INVALID_METADATA", "Source metadata exceeds its limit.")
            source["sourceMetadata"].update(body.metadata)
        result = save(conn, "source", source, client_id)
    mark(request, "INTERACTION_SOURCE_CREATED", "INTERACTION", source["id"], client_id)
    return source_view(result)


@router.post("/clients/{client_id}/audio-uploads", status_code=202)
def audio_upload(client_id: str, body: UploadInput, request: Request, actor: Actor):
    with db.tx() as conn:
        client = authorize_client(conn, actor, client_id, write=True)
        from . import runtime
        if runtime.is_cloud():
            from .audio_cloud import registration
            result = registration(conn, actor, client_id, body.model_dump())
        else:
            result = storage.register_upload(conn, actor, client_id, body.model_dump(), "AUDIO")
    mark(request, "AUDIO_UPLOAD_REGISTERED", "EVIDENCE", result["evidenceId"], client_id)
    return result


@router.post("/clients/{client_id}/interaction-sources/{source_id}/ai-jobs", status_code=202)
def request_ai(client_id: str, source_id: str, body: AiRequest, request: Request, actor: Actor):
    with db.tx() as conn:
        client = authorize_client(conn, actor, client_id, write=True)
        check_version(client, body.expectedClientVersion)
        source = child(conn, "source", source_id, client_id)
        check_version(source, body.expectedVersion)
        released = None
        if source["aiStatus"] == "APPROVED":
            fail(409, "SOURCE_STATE_CONFLICT", "Source already queued or approved.")
        if source["aiStatus"] in AI_WAITING:
            released = _release_waiting_source(conn, client_id, source, "Source already queued or approved.")
        text = source.get("transcribedText") or source.get("rawContent")
        if not text:
            fail(422, "NO_SOURCE_TEXT", "Wait for transcription or enter a manual note.")
        from . import runtime
        try:
            chunks = ai.preflight(ai.minimize(text, client))
        except ai.AIError as exc:
            fail(422, exc.code, exc.message)
        if runtime.is_cloud() and len(chunks) > 1:
            # The Bedrock adapter has a two-call deadline and refuses multi-chunk input
            # (app.aws.providers.BedrockProposals.propose); refuse here rather than after enqueue.
            fail(422, "AI_INPUT_LIMIT", ai.CLOUD_INPUT_LIMIT)
        source["aiStatus"] = "AI_REQUESTED"
        source.pop("aiError", None)
        source = save(conn, "source", source, client_id, body.expectedVersion)
        job = jobs.enqueue(conn, "AI", client_id, {"sourceId": source_id,
                           "sourceVersion": source["version"], "clientVersion": client["version"],
                           "ownerId": client["assignedAgentId"]})
    _audit_released_job(actor, released)
    mark(request, "AI_JOB_REQUESTED", "INTERACTION", source_id, client_id)
    return {"jobId": job["jobId"], "statusUrl": f"/api/v1/clients/{client_id}/interaction-jobs/{job['jobId']}",
            "message": ("AI draft queued" if runtime.is_cloud() else "Local AI job queued")
            + "; review the provider result before approval.", "acceptedAt": now()}


@router.get("/clients/{client_id}/interaction-jobs/{job_id}")
def interaction_job(client_id: str, job_id: str, actor: Actor):
    with db.tx() as conn:
        authorize_client(conn, actor, client_id, money=True)
        job = jobs.get(conn, job_id)
        if not job or job.get("client_id") != client_id or job["kind"] not in {"AI", "AUDIO"}:
            fail(404, "NOT_FOUND", "Job not found for this client.")
        public = jobs.public(job)
        result = {key: value for key, value in public.items()
                  if key in {"jobId", "status", "progressPercent", "proposalId", "sourceId"}}
        if public.get("error"):
            result["error"] = "Processing did not complete. Retry or review the source manually."
        return result


@router.get("/clients/{client_id}/ai-proposals/{proposal_id}")
def get_proposal(client_id: str, proposal_id: str, actor: Actor):
    with db.tx() as conn:
        authorize_client(conn, actor, client_id, money=True)
        return proposal_view(child(conn, "proposal", proposal_id, client_id))


def guard_proposal(conn, client_id, proposal):
    source = child(conn, "source", proposal["sourceId"], client_id)
    if proposal.get("sourceVersion") and source["version"] != proposal["sourceVersion"]:
        fail(409, "STALE_SOURCE", "Source changed after this proposal was generated.")
    if proposal["status"] not in {"DRAFT", "CLARIFICATION_REQUESTED"}:
        fail(409, "ALREADY_DECIDED", "Proposal has already been decided.")
    if proposal.get("summaryJobId"):
        pending = conn.execute("SELECT status FROM jobs WHERE id=?", (proposal["summaryJobId"],)).fetchone()
        if pending and pending["status"] in {"PENDING", "RUNNING"}:
            fail(409, "SUMMARY_PROCESSING", "Summary processing is still running. Wait for its saved result.")
    return source


@router.post("/clients/{client_id}/ai-proposals/{proposal_id}/summary-jobs", status_code=202)
def request_summary(client_id: str, proposal_id: str, body: AiRequest, request: Request, actor: Actor):
    from . import runtime
    if runtime.is_cloud():
        # v1: the cloud AI worker has no Bedrock summary retry (docs/aws-ai/README.md).
        fail(422, "AI_SUMMARY_RETRY_UNAVAILABLE", "Summary retry is not available on this deployment. Write the summary in the draft, or request a new draft from the source.")
    with db.tx() as conn:
        client = authorize_client(conn, actor, client_id, write=True)
        check_version(client, body.expectedClientVersion)
        proposal = child(conn, "proposal", proposal_id, client_id)
        source = guard_proposal(conn, client_id, proposal)
        check_version(proposal, body.expectedVersion)
        if proposal.get("clientVersion", client["version"]) != client["version"]:
            fail(409, "STALE_CLIENT", "Profile changed after proposal generation. Prepare a new draft from current inputs.")
        if proposal.get("proposedSummary", "").strip():
            fail(409, "SUMMARY_EXISTS", "A summary is already saved. Edit it or prepare a separate draft from the source.")
        try:
            ai.preflight(ai.minimize(source.get("transcribedText") or source.get("rawContent", ""), client))
        except ai.AIError as exc:
            fail(422, exc.code, exc.message)
        job = jobs.enqueue(conn, "AI", client_id, {"sourceId": source["id"], "sourceVersion": source["version"],
            "clientVersion": client["version"], "ownerId": client["assignedAgentId"],
            "summaryProposalId": proposal["id"], "proposalVersion": proposal["version"] + 1})
        proposal["summaryJobId"] = job["jobId"]
        save(conn, "proposal", proposal, client_id, body.expectedVersion)
    mark(request, "AI_SUMMARY_REQUESTED", "AI_PROPOSAL", proposal_id, client_id)
    return {"jobId": job["jobId"], "acceptedAt": now(), "message": "Summary retry saved. Task choices remain unchanged."}


@router.patch("/clients/{client_id}/ai-proposals/{proposal_id}")
def edit_proposal(client_id: str, proposal_id: str, body: ProposalUpdate, request: Request, actor: Actor):
    with db.tx() as conn:
        authorize_client(conn, actor, client_id, write=True)
        proposal = child(conn, "proposal", proposal_id, client_id)
        guard_proposal(conn, client_id, proposal)
        check_version(proposal, body.expectedVersion)
        if body.dismissedUndatedTaskQuotes is not None:
            known = {item["sourceQuote"] for item in proposal.get("proposedUndatedTasks", [])}
            if len(set(body.dismissedUndatedTaskQuotes)) != len(body.dismissedUndatedTaskQuotes) or set(body.dismissedUndatedTaskQuotes) - known:
                fail(422,"INVALID_TASK_SUGGESTION","Dismiss only distinct action suggestions belonging to this proposal.")
        if body.reviewIssueResolutions is not None:
            known = {issue["id"] for issue in proposal.get("reviewIssues", [])}
            provided = [resolution.issueId for resolution in body.reviewIssueResolutions]
            if len(set(provided)) != len(provided) or set(provided) - known:
                fail(422, "INVALID_REVIEW_RESOLUTION", "Resolve only distinct flagged items belonging to this draft.")
        if body.proposedSummary is not None and body.proposedSummary != proposal.get("proposedSummary"):
            proposal.update(summaryStatus="MANUAL", summaryStatements=[],
                            summaryNotice="Summary written or edited by staff. Compare it with the source before approving.")
        proposal.update(body.model_dump(mode="json", exclude_none=True, exclude={"expectedVersion"}))
        result = save(conn, "proposal", proposal, client_id, body.expectedVersion)
    mark(request, "AI_PROPOSAL_EDITED", "AI_PROPOSAL", proposal_id, client_id)
    return proposal_view(result)


def required_review_issues(proposal):
    """Guidance is not an approval blocker. Task uncertainty applies on selection.

    Manual tasks remain explicit staff-authored drafts. Source-linked candidates
    retain their exact excerpt in the description, independent of edited titles.
    Legacy ambiguity strings are handled separately at the decision boundary.
    """
    required = []
    for issue in proposal.get("reviewIssues", []):
        if not issue.get("blocking"):
            continue
        if issue.get("kind") == "TASK_UNCERTAINTY" and not any(
                issue.get("sourceQuote") and issue["sourceQuote"] in task.get("description", "")
                for task in proposal.get("proposedFollowUpTasks", [])):
            continue
        required.append(issue)
    return required


def approve_interaction(conn, actor, client_id, source, summary, tasks):
    interaction = {"id": ident("INT"), "clientId": client_id, "sourceId": source["id"],
                   "title": source["title"], "channel": source["channel"], "summary": summary,
                   "keyPoints": [], "approvedByStaffId": actor["id"],
                   "approvedByStaffName": actor["name"], "timestamp": now()}
    save(conn, "approved", interaction, client_id)
    for task in tasks:
        task = TaskDraft.model_validate(task).model_dump(mode="json")
        task.update({"id": ident("TASK"), "clientId": client_id, "status": "PENDING",
                     "inAppReminderEnabled": True, "reminderNotice": "In-app only; no client message.",
                     "linkedInteractionId": interaction["id"], "version": 1,
                     "createdAt": now(), "updatedAt": now()})
        save(conn, "task", task, client_id)
    return interaction["id"]


@router.post("/clients/{client_id}/ai-proposals/{proposal_id}/review")
def review_proposal(client_id: str, proposal_id: str, body: ProposalDecision, request: Request, actor: Actor):
    with db.tx() as conn:
        client = authorize_client(conn, actor, client_id, write=True)
        check_version(client, body.expectedClientVersion)
        proposal = child(conn, "proposal", proposal_id, client_id)
        check_version(proposal, body.expectedVersion)
        if proposal.get("clientVersion", client["version"]) != client["version"]:
            fail(409, "STALE_CLIENT", "Profile changed after proposal generation. Regenerate from current inputs.")
        source = guard_proposal(conn, client_id, proposal)
        accepted_source_version = source["version"]
        result = {"status": {"APPROVE": "APPROVED", "REJECT": "REJECTED", "CLARIFY": "CLARIFICATION_REQUESTED"}[body.decision]}
        if body.decision == "CLARIFY" and len(body.feedback.strip()) < 5:
            fail(422, "FEEDBACK_REQUIRED", "Explain the clarification required.")
        if body.decision == "APPROVE":
            if not isinstance(proposal.get("proposedSummary"), str) or not proposal["proposedSummary"].strip():
                fail(422, "SUMMARY_REQUIRED", "Write or edit the summary before approving this draft.")
            if "reviewIssues" in proposal:
                resolutions = {item["issueId"]: item for item in proposal.get("reviewIssueResolutions", [])}
                missing = [issue["id"] for issue in required_review_issues(proposal)
                           if issue["id"] not in resolutions or len(resolutions[issue["id"]].get("note", "").strip()) < 5
                           or resolutions[issue["id"]].get("disposition") not in {"RESOLVED", "EXCLUDED"}]
                if missing:
                    fail(422, "REVIEW_RESOLUTION_REQUIRED", "Record how you checked, corrected or excluded each flagged item before approving.")
            elif proposal.get("ambiguities") and len(body.feedback.strip()) < 5:
                fail(422, "CLARIFICATION_REVIEW_REQUIRED", "Record how you resolved or excluded ambiguous suggestions before approval.")
            result["approvedInteractionId"] = approve_interaction(conn, actor, client_id, source,
                                                   proposal["proposedSummary"], proposal["proposedFollowUpTasks"])
        proposal.update({"status": result["status"], "staffFeedback": body.feedback, "reviewedAt": now()})
        source["aiStatus"] = "APPROVED" if body.decision == "APPROVE" else ("REJECTED" if body.decision == "REJECT" else "PROPOSAL_READY")
        save(conn, "source", source, client_id, source["version"])
        if body.decision == "CLARIFY":
            # This transaction changed only workflow status, not source text.
            # Preserve generation provenance while advancing the guarded
            # control version so the clarified proposal can be edited/reviewed.
            proposal.setdefault("generatedSourceVersion", accepted_source_version)
            proposal["sourceVersion"] = source["version"]
        save(conn, "proposal", proposal, client_id, body.expectedVersion)
        save(conn, "decision", {"id": ident("DEC"), "clientId": client_id, "proposalId": proposal_id,
                               "proposalVersion": body.expectedVersion, "sourceVersion": accepted_source_version,
                               "sourceResultVersion": source["version"],
                               "decision": body.decision, "reason": body.feedback,
                               "reviewIssueResolutions": proposal.get("reviewIssueResolutions", []),
                               "actorId": actor["id"], "createdAt": now()}, client_id)
    mark(request, "AI_PROPOSAL_REVIEWED", "AI_PROPOSAL", proposal_id, client_id)
    return result


@router.post("/clients/{client_id}/interaction-sources/{source_id}/manual-decision")
def manual_decision(client_id: str, source_id: str, body: ManualDecision, request: Request, actor: Actor):
    with db.tx() as conn:
        client = authorize_client(conn, actor, client_id, write=True)
        check_version(client, body.expectedClientVersion)
        source = child(conn, "source", source_id, client_id)
        check_version(source, body.expectedVersion)
        released = None
        if source["aiStatus"] == "APPROVED":
            fail(409, "SOURCE_STATE_CONFLICT", "Source already approved or processing; decide the proposal.")
        if source["aiStatus"] in AI_WAITING:
            released = _release_waiting_source(conn, client_id, source, "Source already approved or processing; decide the proposal.")
        result = {}
        if body.decision == "APPROVE":
            result["approvedInteractionId"] = approve_interaction(conn, actor, client_id, source,
                                   body.manualSummary, [x.model_dump(mode="json") for x in body.tasks])
        source["aiStatus"] = "APPROVED" if body.decision == "APPROVE" else "REJECTED"
        source.pop("aiError", None)
        save(conn, "source", source, client_id, body.expectedVersion)
    _audit_released_job(actor, released)
    mark(request, "MANUAL_INTERACTION_DECIDED", "INTERACTION", source_id, client_id)
    return result


@router.get("/clients/{client_id}/approved-interactions")
def approved_interactions(client_id: str, actor: Actor):
    with db.tx() as conn:
        authorize_client(conn, actor, client_id, money=True)
        return [approved_view(item) for item in records.list_records(conn, "approved", client_id=client_id)]


@router.get("/clients/{client_id}/tasks")
def list_tasks(client_id: str, actor: Actor):
    with db.tx() as conn:
        authorize_client(conn, actor, client_id, money=True)
        return records.list_records(conn, "task", client_id=client_id)


@router.get("/follow-up-tasks")
def list_follow_up_tasks(actor: Actor, clientId: Annotated[list[str], Query(min_length=1, max_length=100)]):
    """Tasks for several of the Agent's own clients in two reads (the dashboard otherwise asks once per client).

    Same access as GET /clients/{id}/tasks: Agents only, each client must be currently assigned to the caller."""
    ids = list(dict.fromkeys(clientId))
    with db.tx() as conn:
        if actor["role"] != "AGENT":
            fail(403, "FORBIDDEN_ROLE", "Your role cannot perform this client operation.")
        marks = ",".join("?" * len(ids))
        owners = {r["id"]: json.loads(r["data"]).get("assignedAgentId") for r in conn.execute(
            f"SELECT id,data FROM records WHERE kind='client' AND id IN ({marks})", ids).fetchall()}
        for id in ids:
            if id not in owners:
                fail(404, "NOT_FOUND", "Requested record is not available.")
            if owners[id] != actor["id"]:
                fail(403, "FORBIDDEN_OWNERSHIP", "This client is not assigned to you.")
        by_client = {id: [] for id in ids}
        for r in conn.execute(f"SELECT client_id,data FROM records WHERE kind='task' AND client_id IN ({marks}) ORDER BY id", ids).fetchall():
            by_client[r["client_id"]].append(json.loads(r["data"]))
        return [task for id in ids for task in by_client[id]]


@router.post("/clients/{client_id}/tasks", status_code=201)
def create_task(client_id: str, body: TaskCreate, request: Request, actor: Actor):
    with db.tx() as conn:
        authorize_client(conn, actor, client_id, write=True)
        if body.linkedInteractionId:
            child(conn, "approved", body.linkedInteractionId, client_id)
        task = body.model_dump(mode="json")
        task.update({"id": ident("TASK"), "clientId": client_id, "version": 1, "createdAt": now(), "updatedAt": now()})
        result = save(conn, "task", task, client_id)
    mark(request, "TASK_CREATED", "TASK", task["id"], client_id)
    return result


@router.patch("/clients/{client_id}/tasks/{task_id}")
def update_task(client_id: str, task_id: str, body: TaskUpdate, request: Request, actor: Actor):
    with db.tx() as conn:
        authorize_client(conn, actor, client_id, write=True)
        task = child(conn, "task", task_id, client_id)
        check_version(task, body.expectedVersion)
        task.update(body.model_dump(mode="json", exclude_none=True, exclude={"expectedVersion"}))
        task["updatedAt"] = now()
        result = save(conn, "task", task, client_id, body.expectedVersion)
    mark(request, "TASK_UPDATED", "TASK", task_id, client_id)
    return result


@router.post("/clients/{client_id}/evidence-uploads", status_code=202)
def evidence_upload(client_id: str, body: EvidenceInput, request: Request, actor: Actor):
    with db.tx() as conn:
        client = authorize_client(conn, actor, client_id, write=True)
        if onboarding(conn, client_id)["status"] in {"APPROVED", "REJECTED"}:
            fail(409, "REVIEW_CLOSED", "Begin a new evidence review cycle before uploading another document.")
        from . import runtime
        if runtime.is_cloud():
            from . import document_cloud
            result = document_cloud.registration(conn, actor, client_id, body.model_dump())
        else:
            result = storage.register_upload(conn, actor, client_id, body.model_dump(), "DOCUMENT")
    mark(request, "EVIDENCE_UPLOAD_REGISTERED", "EVIDENCE", result["evidenceId"], client_id)
    return result


@router.put("/clients/{client_id}/evidence/{evidence_id}/document-type")
def classify_evidence(client_id: str, evidence_id: str, body: ClassifyInput, request: Request, actor: Actor):
    """Owning Agent sets the category of an emailed UNCLASSIFIED document, releasing its one job."""
    with db.tx() as conn:
        authorize_client(conn, actor, client_id, write=True)
        evidence = channels.classify(conn, client_id, evidence_id, body.documentType, body.expectedVersion)
    mark(request, "EVIDENCE_CLASSIFIED", "EVIDENCE", evidence_id, client_id)
    return {"evidenceId": evidence["id"], "documentType": evidence["documentType"], "version": evidence["version"]}


@router.get("/clients/{client_id}/document-jobs/{job_id}")
def document_job(client_id: str, job_id: str, actor: Actor):
    with db.tx() as conn:
        authorize_client(conn, actor, client_id, money=True)
        result = find(conn, "ocr", job_id)
        if result and result.get("clientId") == client_id:
            return ocr_view(conn, result)
        job = jobs.get(conn, job_id)
        if not job or job.get("client_id") != client_id or job["kind"] != "DOCUMENT":
            fail(404, "NOT_FOUND", "Document job not found.")
        return ocr_view(conn, {**jobs.public(job), "extractions": [], "evidenceId": job.get("payload", {}).get("evidenceId", ""), "clientId": client_id})


def onboarding(conn, client_id):
    from . import reconciliation
    row = find(conn, "onboarding", client_id)
    if row:
        # Historical seed examples have no accepted bytes. They cannot satisfy
        # an active decision or be mistaken for results of a real upload.
        evidence = {item["id"]: item for item in records.list_records(conn, "evidence", client_id=client_id)
                    if item["uploadStatus"] == "UPLOADED" and item.get("sha256") and item["id"] not in row.get("excludedEvidenceIds", [])}
        row["activeOcrJobs"] = [job for job in records.list_records(conn, "ocr", client_id=client_id)
                                if job["evidenceId"] in evidence]
        row.setdefault("reviewCycle", 1)
        row.setdefault("structuredDeclarations", {})
        refresh_evidence_checklist(row, evidence)
        row["reconciliation"] = reconciliation.evaluate(find(conn, "client", client_id), row)
        return row
    row = {"id": client_id, "clientId": client_id, "reviewVersion": 1, "version": 1, "reviewCycle": 1,
            "declarationStatus": "MISSING", "declarationNotes": "", "evidenceChecklist": [
                {"type": "PASSPORT", "label": "Government photo ID (passport or identity card)", "acceptedTypes": ["PASSPORT", "IDENTITY_CARD"], "isMandatory": True, "isSatisfied": False},
                {"type": "PROOF_OF_ADDRESS", "label": "Proof of address", "isMandatory": True, "isSatisfied": False}],
            "activeOcrJobs": [], "structuredDeclarations": {}, "status": "IN_PROGRESS"}
    row["reconciliation"] = reconciliation.evaluate(find(conn, "client", client_id), row)
    return row


def refresh_evidence_checklist(review, evidence):
    from . import reconciliation
    previous = {item["type"]: item for item in review["evidenceChecklist"]}
    review["evidenceChecklist"] = reconciliation.checklist(review.get("structuredDeclarations", {}))
    for item in review["evidenceChecklist"]:
        old = evidence.get(previous.get(item["type"], {}).get("evidenceId"))
        matches = [value for value in evidence.values() if value["documentType"] in item["acceptedTypes"]]
        current = old if old and old["documentType"] in item["acceptedTypes"] else next(iter(matches), None)
        item["isSatisfied"] = bool(current)
        if current: item["evidenceId"] = current["id"]


def save_review(conn, kind, row, client_id, expected):
    row["reviewVersion"] = expected + 1
    row["version"] = expected + 1
    # OCR records are authoritative and rehydrated by onboarding(); do not duplicate full
    # originals/extractions into the review's SQL row (Aurora Data API has a 64 KiB row limit).
    from . import runtime
    stored = {k: v for k, v in row.items() if k != "activeOcrJobs"} if kind == "onboarding" and runtime.is_cloud() else row
    if kind == "onboarding" and runtime.is_cloud() and len(json.dumps(stored, sort_keys=True).encode()) > 24 * 1024:
        fail(422, "REVIEW_STORAGE_LIMIT", "Review exceeds its safe storage bound. Reduce declaration notes or review a smaller evidence set.")
    saved = save(conn, kind, stored, client_id, expected if find(conn, kind, client_id) else None)
    return row if stored is not row else saved


@router.get("/clients/{client_id}/onboarding")
def get_onboarding(client_id: str, actor: Actor):
    with db.tx() as conn:
        authorize_client(conn, actor, client_id, money=True)
        return onboarding_view(conn, onboarding(conn, client_id))


@router.get("/clients/{client_id}/onboarding/history")
def onboarding_history(client_id: str, actor: Actor, page: int = Query(1, ge=1)):
    """Read retained originals/decisions without enrolling them in the current review."""
    with db.tx() as conn:
        authorize_client(conn, actor, client_id, money=True)
        review = find(conn, "onboarding", client_id) or {}
        excluded = set(review.get("excludedEvidenceIds", []))
        decisions = [d for d in records.list_records(conn, "decision", client_id=client_id)
                     if d.get("reviewType") in {"ONBOARDING", "EVIDENCE_REOPEN"}
                     and d.get("reviewCycle", 1) < review.get("reviewCycle", 1)]
        decisions.sort(key=lambda d: (d.get("createdAt", ""), d["id"]), reverse=True)
        cycles = {identity: d["reviewCycle"] for d in decisions for identity in d.get("evidenceIds", [])}
        evidence = [ev for ev in records.list_records(conn, "evidence", client_id=client_id)
                    if ev["id"] in excluded and ev.get("kind", "DOCUMENT") == "DOCUMENT"
                    and ev.get("uploadStatus") == "UPLOADED" and ev.get("sha256")]
        evidence.sort(key=lambda ev: (ev.get("uploadedAt", ""), ev["id"]), reverse=True)
        size, start = 10, (page - 1) * 10
        return {"items": [{"evidenceId": ev["id"], "fileName": ev["fileName"],
                           "documentType": ev["documentType"], "uploadedAt": ev.get("uploadedAt"),
                           "jobId": ev.get("jobId"), "reviewCycle": cycles.get(ev["id"])}
                          for ev in evidence[start:start + size]],
                "decisions": [{key: d[key] for key in ("reviewCycle", "decision", "reason", "createdAt") if key in d}
                              for d in decisions[start:start + size]],
                "page": page, "pageSize": size,
                "hasMore": max(len(evidence), len(decisions)) > start + size}


@router.put("/clients/{client_id}/onboarding/declarations")
def declarations(client_id: str, body: Declarations, request: Request, actor: Actor):
    from . import reconciliation
    with db.tx() as conn:
        authorize_client(conn, actor, client_id, write=True)
        review = onboarding(conn, client_id)
        check_version(review, body.expectedVersion, "reviewVersion")
        if review["status"] in {"APPROVED", "REJECTED"}:
            fail(409, "REVIEW_CLOSED", "Approved onboarding must be reopened explicitly before changing declarations.")
        if set(body.declaredFields) - reconciliation.CANDIDATE_FIELDS or any(not 1 <= len(value) <= 400 for value in body.declaredFields.values()):
            fail(422, "INVALID_DECLARATION", "Declare only bounded supported candidate fields.")
        sources = [source.model_dump(exclude_none=True) for source in body.wealthSources]
        if len({s["category"] for s in sources}) != len(sources):
            fail(422, "INVALID_DECLARATION", "Use each wealth category once in this bounded prototype.")
        for source in sources:
            for key, field in (("declaredAmount", reconciliation.SOURCE_MONEY.get(source["category"], "portfolioValue")), ("ownershipPercent", "ownershipPercent")):
                if key in source and reconciliation.typed_value(field, source[key], source.get("currency"))[3]:
                    fail(422, "INVALID_DECLARATION", "Record valid decimal amounts with currency and ownership between zero and 100 percent.")
        review.update({"declarationNotes": body.notes, "declarationStatus": "SUBMITTED"})
        review["structuredDeclarations"] = {"sourceOfFunds": body.sourceOfFunds, "sourceOfWealth": body.sourceOfWealth,
                                            "declaredFields": body.declaredFields, "wealthSources": sources, "recordedBy": actor["id"], "recordedAt": now()}
        available = {item["id"]: item for item in records.list_records(conn, "evidence", client_id=client_id) if item["uploadStatus"] == "UPLOADED" and item.get("sha256") and item["id"] not in review.get("excludedEvidenceIds", [])}
        refresh_evidence_checklist(review, available)
        review["reconciliation"] = reconciliation.evaluate(find(conn, "client", client_id), review)
        result = save_review(conn, "onboarding", review, client_id, body.expectedVersion)
        result = onboarding_view(conn, result)
    mark(request, "DECLARATIONS_UPDATED", "CLIENT", client_id, client_id)
    return result


@router.post("/clients/{client_id}/onboarding/reopen")
def reopen_onboarding(client_id: str, body: Reason, request: Request, actor: Actor):
    with db.tx() as conn:
        client = authorize_client(conn, actor, client_id, write=True)
        review = onboarding(conn, client_id)
        check_version(review, body.expectedVersion, "reviewVersion")
        if review["status"] not in {"APPROVED", "REJECTED"}:
            fail(409, "REVIEW_NOT_CLOSED", "Only a decided review can begin a new evidence cycle.")
        excluded = sorted(set(review.get("excludedEvidenceIds", [])) | {ev["id"] for ev in records.list_records(conn, "evidence", client_id) if ev.get("kind", "DOCUMENT") == "DOCUMENT"})
        save(conn, "decision", {"id": ident("DEC"), "clientId": client_id, "reviewType": "EVIDENCE_REOPEN",
                                "reviewVersion": body.expectedVersion, "reviewCycle": review["reviewCycle"],
                                "decision": "REOPENED", "reason": body.reason, "actorId": actor["id"], "createdAt": now(),
                                "evidenceIds": sorted(set(excluded) - set(review.get("excludedEvidenceIds", [])))}, client_id)
        review.update(status="IN_PROGRESS", reviewCycle=review["reviewCycle"] + 1, excludedEvidenceIds=excluded,
                      activeOcrJobs=[], declarationStatus="MISSING", declarationNotes="", structuredDeclarations={})
        for item in review["evidenceChecklist"]:
            item["isSatisfied"] = False
            item.pop("evidenceId", None)
        review.pop("agentDecisionNotes", None)
        from . import reconciliation
        review["reconciliation"] = reconciliation.evaluate(client, review)
        result = save_review(conn, "onboarding", review, client_id, body.expectedVersion)
        result = onboarding_view(conn, result)
    mark(request, "EVIDENCE_REVIEW_REOPENED", "CLIENT", client_id, client_id)
    return result


@router.put("/clients/{client_id}/onboarding/decision")
def onboarding_decision(client_id: str, body: OnboardingDecision, request: Request, actor: Actor):
    from . import reconciliation
    with db.tx() as conn:
        client = authorize_client(conn, actor, client_id, write=True)
        check_version(client, body.expectedClientVersion)
        storage.ensure_document_review_open(conn, client_id)
        review = onboarding(conn, client_id)
        check_version(review, body.expectedVersion, "reviewVersion")
        if review["status"] in {"APPROVED", "REJECTED"}:
            fail(409, "REVIEW_CLOSED", "Onboarding already decided.")
        candidates = [x for j in review["activeOcrJobs"] for x in j.get("extractions", [])]
        by_id = {candidate["candidateId"]: candidate for candidate in candidates}
        if set(body.candidateOverrides) - reconciliation.CANDIDATE_FIELDS or set(body.candidateOverrides) - {x["fieldKey"] for x in candidates}:
            fail(422, "INVALID_CANDIDATE", "Corrections must reference a supported extracted field.")
        selected = {}
        for decision in body.candidateDecisions:
            if decision.candidateId not in by_id or decision.candidateId in selected:
                fail(422, "INVALID_CANDIDATE", "Choose each candidate from this review once.")
            if (decision.disposition == "OVERRIDDEN") != (decision.value is not None):
                fail(422, "INVALID_CANDIDATE", "A correction needs a value; approve/reject must not supply one.")
            selected[decision.candidateId] = decision.model_dump()
        # Compatibility only for a unique candidate field; never merge documents.
        for field, value in body.candidateOverrides.items():
            matches = [candidate for candidate in candidates if candidate["fieldKey"] == field]
            if len(matches) != 1:
                fail(422, "AMBIGUOUS_CANDIDATE", "Multiple document candidates need separate candidate-ID decisions.")
            candidate_id = matches[0]["candidateId"]
            if candidate_id in selected:
                fail(422, "INVALID_CANDIDATE", "Do not combine a field override with a decision for the same candidate.")
            selected[candidate_id] = {"candidateId": candidate_id, "disposition": "OVERRIDDEN", "value": value, "reason": body.notes}
        for candidate_id, decision in selected.items():
            candidate = by_id[candidate_id]
            candidate.update(disposition=decision["disposition"], decisionReason=decision["reason"], reviewedBy=actor["id"], reviewedAt=now())
            if decision["disposition"] == "OVERRIDDEN":
                candidate["overrideValue"] = decision["value"]
            else:
                candidate.pop("overrideValue", None)
        if body.decision == "APPROVED":
            if review["declarationStatus"] == "MISSING" or any(x["isMandatory"] and not x["isSatisfied"] for x in review["evidenceChecklist"]):
                fail(422, "MISSING_EVIDENCE", "Submit declarations and mandatory evidence before approval.")
            if not all(review.get("structuredDeclarations", {}).get(field, "").strip() for field in ("sourceOfFunds", "sourceOfWealth")):
                fail(422, "INCOMPLETE_DECLARATIONS", "Record structured source-of-funds and source-of-wealth declarations before approval.")
            # Result records alone omit accepted originals whose OCR job is
            # queued, running or failed. Every enrolled original needs its own
            # completed exact-source result before this cycle can close.
            originals = [ev for ev in records.list_records(conn, "evidence", client_id)
                         if ev.get("kind", "DOCUMENT") == "DOCUMENT" and ev.get("uploadStatus") == "UPLOADED"
                         and ev["id"] not in review.get("excludedEvidenceIds", [])]
            completed = {job["evidenceId"]: job for job in review["activeOcrJobs"]}
            if any(not (result := completed.get(ev["id"])) or result.get("status") != "COMPLETED"
                   or result.get("sourceSha256") != ev.get("sha256")
                   or result.get("sourceVersion") != ev.get("acceptedVersion") for ev in originals):
                fail(422, "EXTRACTION_NOT_READY", "Every accepted document in this review needs a completed extraction before approval.")
            if any(j["status"] != "COMPLETED" for j in review["activeOcrJobs"]):
                fail(422, "EXTRACTION_NOT_READY", "Resolve failed/partial/running extraction before approval.")
            for item in review["evidenceChecklist"]:
                if not item["isMandatory"]:
                    continue
                binding = conn.execute("SELECT digest,accepted_at FROM uploads WHERE id=? AND client_id=?", (item.get("evidenceId"), client_id)).fetchone()
                if not binding or not binding["accepted_at"]:
                    fail(422, "ORIGINAL_REQUIRED", "Each mandatory item needs a registered exact original upload.")
                if not any(j["evidenceId"] == item["evidenceId"] for j in review["activeOcrJobs"]):
                    fail(422, "EXTRACTION_NOT_READY", "Each mandatory original needs a completed document job.")
            unresolved = [x for x in candidates if x.get("disposition") == "PENDING_REVIEW"]
            if unresolved:
                fail(422, "UNRESOLVED_CANDIDATES", "Explicitly approve, reject or correct every candidate from each document.")
            accepted, facts = {}, {}
            for candidate in candidates:
                if candidate["disposition"] == "REJECTED":
                    continue
                field = candidate["fieldKey"]
                if field not in reconciliation.CANDIDATE_FIELDS:
                    fail(422, "INVALID_CANDIDATE", "Unsupported extracted fields cannot update approved information.")
                value = candidate.get("overrideValue", candidate["extractedValue"])
                kind, canonical, currency, parse_issue = reconciliation.typed_value(field, value, candidate.get("currency"))
                if parse_issue:
                    fail(422, "INVALID_CANDIDATE", "Correct or reject unparsed dates, money or percentages before approval.")
                destination = accepted if field in reconciliation.PROFILE_FIELDS else facts
                # Document-specific facts retain separate originals; they do not
                # silently collapse different company/date/amount records.
                key = field if field in reconciliation.PROFILE_FIELDS or field in {"fullName", "nationality"} else f"{candidate['evidenceId']}:{field}"
                if field == "incomeAmount": key += ":" + candidate.get("incomePeriod", "UNKNOWN")
                existing = destination.get(key)
                previous_value = existing.get("value") if isinstance(existing, dict) else existing
                previous_currency = existing.get("currency") if isinstance(existing, dict) else currency
                if existing and reconciliation.comparable(field, previous_value, previous_currency) != reconciliation.comparable(field, value, currency):
                    fail(422, "CONFLICTING_CANDIDATES", "Accepted document values or currencies disagree. Reject or correct conflicting candidates separately.")
                destination[key] = canonical if destination is accepted else {"fieldKey": field, "value": canonical, "valueType": kind, "currency": currency, "incomePeriod": candidate.get("incomePeriod"), "candidateId": candidate["candidateId"], "evidenceId": candidate["evidenceId"], "sourceSha256": candidate["sourceSha256"], "sourceVersion": candidate["sourceVersion"], "reviewedBy": actor["id"], "reviewedAt": now()}
            try:
                merged = {key: client[key] for key in ClientCreate.model_fields}
                merged.update(accepted)
                client.update(validated_profile(merged))
            except (ValidationError, KeyError):
                fail(422, "INVALID_CANDIDATE", "Merged client profile does not satisfy the approved-profile rules.")
            client["approvedOnboardingFacts"] = facts
            review["approvedFacts"] = facts
            review["approvedWealthSources"] = review.get("structuredDeclarations", {}).get("wealthSources", [])
            # Evidence approval is Feature 5's human decision. Feature 2's
            # explicit manual verification remains a separate staff command.
            client["updatedAt"] = now()
            save(conn, "client", client, client_id, body.expectedClientVersion)
            review["declarationStatus"] = "VERIFIED"
            review["reconciliationAcknowledgement"] = {"reviewedBy": actor["id"], "reviewedAt": now(), "reason": body.notes,
                                                        "findingCodes": [flag["code"] for flag in review["reconciliation"]["flags"]]}
        if selected or body.decision == "APPROVED":
            for job in review["activeOcrJobs"]:
                save(conn, "ocr", job, client_id, job.get("version", 1))
        review.update({"status": body.decision, "agentDecisionNotes": body.notes})
        result = save_review(conn, "onboarding", review, client_id, body.expectedVersion)
        jobs.enqueue(conn, "NOTIFICATION", client_id, {"purpose": "ONBOARDING_DECIDED",
                     "version": client["version"], "actorId": actor["id"], "ownerId": client["assignedAgentId"]})
        save(conn, "decision", {"id": ident("DEC"), "clientId": client_id, "reviewType": "ONBOARDING",
                                "reviewVersion": body.expectedVersion, "reviewCycle": review["reviewCycle"], "decision": body.decision,
                                "reason": body.notes, "actorId": actor["id"], "createdAt": now()}, client_id)
        result = onboarding_view(conn, result)
    mark(request, "ONBOARDING_DECIDED", "CLIENT", client_id, client_id)
    return result


POLICY = risk_rules.POLICY_VERSION
INTERVALS = risk_rules.DEFAULT_INTERVALS


def assessment(client, as_of=None, risk_inputs=None, evidence=None):
    return {"id": ident("RISK"), **risk_rules.evaluate(client, risk_inputs, evidence, as_of)}


def kyc(conn, client):
    return find(conn, "kyc", client["id"]) or {
        "id": client["id"], "clientId": client["id"], "version": 1, "reviewVersion": 1,
        "reviewStatus": "IN_REVIEW", "riskAssessment": assessment(client, evidence=onboarding(conn, client["id"])),
        "contactAttempts": [], "isDeadlineAnchored": False, "isOnHold": False, "completionHistory": []}


def guard_open(review):
    if review["reviewStatus"] == "COMPLETED":
        fail(409, "REVIEW_CLOSED", "Completed review must await a new due cycle.")


def future_date(value):
    today = risk_rules.project_today()
    if value <= today or value > today + timedelta(days=730):
        fail(422, "INVALID_REVIEW_DATE", "Next review date must be within the next two years.")


@router.get("/clients/{client_id}/kyc")
def get_kyc(client_id: str, actor: Actor):
    with db.tx() as conn:
        client = authorize_client(conn, actor, client_id, money=True)
        review = kyc(conn, client)
        saved = review["riskAssessment"]
        current = risk_rules.evaluate(client, review.get("riskInputs"), onboarding(conn, client_id))
        if current["inputFingerprint"] != saved.get("inputFingerprint") or (
                current["isProvisional"] and saved.get("isConfirmedByStaff")):
            projected = {**saved, **current}
            if saved.get("isConfirmedByStaff"):
                projected["previousConfirmation"] = {key: saved.get(key) for key in (
                    "confirmedBand", "confirmedByStaffName", "confirmedAt", "confirmationReason")}
            for key in ("confirmedBand", "confirmedByStaffName", "confirmedAt", "confirmationReason"):
                projected.pop(key, None)
            projected["notice"] += " Saved source data or policy changed; review current factors and reconfirm."
            review = {**review, "riskAssessment": projected}
        # This projection invalidates the visible decision, never writes on GET.
        return review


@router.post("/clients/{client_id}/kyc/propose-risk")
def propose_risk(client_id: str, body: Versioned, request: Request, actor: Actor):
    with db.tx() as conn:
        client = authorize_client(conn, actor, client_id, write=True)
        review = kyc(conn, client)
        guard_open(review)
        check_version(review, body.expectedVersion, "reviewVersion")
        review["riskAssessment"] = assessment(client, risk_inputs=review.get("riskInputs"), evidence=onboarding(conn, client_id))
        result = save_review(conn, "kyc", review, client_id, body.expectedVersion)
    mark(request, "RISK_SUGGESTED", "KYC_REVIEW", client_id, client_id)
    return result


@router.put("/clients/{client_id}/kyc/risk-inputs")
def determine_risk_inputs(client_id: str, body: RiskInputs, request: Request, actor: Actor):
    with db.tx() as conn:
        client = authorize_client(conn, actor, client_id, write=True)
        review = kyc(conn, client)
        guard_open(review)
        check_version(review, body.expectedVersion, "reviewVersion")
        evidence = onboarding(conn, client_id)
        review["riskInputs"] = {**body.model_dump(exclude={"reason", "expectedVersion"}),
            "version": review.get("riskInputs", {}).get("version", 0) + 1,
            "clientVersion": client["version"], "onboardingVersion": evidence["reviewVersion"],
            "confirmedBy": actor["id"], "confirmedAt": now(), "notes": body.reason}
        review["riskAssessment"] = assessment(client, risk_inputs=review["riskInputs"], evidence=evidence)
        result = save_review(conn, "kyc", review, client_id, body.expectedVersion)
    mark(request, "KYC_RISK_INPUTS_REVIEWED", "KYC_REVIEW", client_id, client_id)
    return result


def current_risk(conn, client, review):
    value = risk_rules.evaluate(client, review.get("riskInputs"), onboarding(conn, client["id"]))
    if value["isProvisional"]:
        fail(422, "RISK_INPUTS_REQUIRED", "Record current Agent determinations for all factors and verify the client before confirming risk.")
    if value["inputFingerprint"] != review["riskAssessment"].get("inputFingerprint"):
        fail(409, "STALE_RISK_INPUT", "Client, evidence, factor inputs or policy changed. Review factors and recalculate risk.")
    return value


@router.put("/clients/{client_id}/kyc/confirm-risk")
def confirm_risk(client_id: str, body: RiskConfirmation, request: Request, actor: Actor):
    future_date(body.nextReviewDate)
    with db.tx() as conn:
        client = authorize_client(conn, actor, client_id, write=True)
        review = kyc(conn, client)
        guard_open(review)
        check_version(review, body.expectedVersion, "reviewVersion")
        current_risk(conn, client, review)
        if review["riskAssessment"].get("inputClientVersion", client["version"]) != client["version"]:
            fail(409, "STALE_RISK_INPUT", "Recalculate risk from the current profile before confirmation.")
        computed_date = risk_rules.next_review_date(body.confirmedBand)
        if body.nextReviewDate.isoformat() != computed_date:
            fail(422, "REVIEW_DATE_POLICY", "Next review date is calculated from the configured interval for the confirmed band.")
        review["riskAssessment"].update({"isConfirmedByStaff": True, "confirmedBand": body.confirmedBand,
                                         "confirmedByStaffName": actor["name"], "confirmedAt": now(),
                                         "confirmationReason": body.reason, "nextReviewDate": body.nextReviewDate.isoformat()})
        client["riskBand"] = body.confirmedBand
        client["updatedAt"] = now()
        updated = save(conn, "client", client, client_id, client["version"])
        review["riskInputs"]["clientVersion"] = updated["version"]
        rebound = risk_rules.evaluate(updated, review["riskInputs"], onboarding(conn, client_id))
        review["riskAssessment"].update({key: rebound[key] for key in ("inputClientVersion", "inputFingerprint")})
        result = save_review(conn, "kyc", review, client_id, body.expectedVersion)
    mark(request, "KYC_RISK_CONFIRMED", "KYC_REVIEW", client_id, client_id)
    return result


def qualify_contact(review, attempt):
    if not review["isDeadlineAnchored"]:
        deadline = (datetime.fromisoformat(attempt["attemptedAt"]).astimezone(timezone(timedelta(hours=8))).date() + timedelta(days=risk_rules.response_days())).isoformat()
        review.update({"isDeadlineAnchored": True, "responseDeadlineDate": deadline})
        attempt.update({"qualifiesDeadlineAnchor": True, "deadlineAnchorDate": deadline})


@router.post("/clients/{client_id}/kyc/contacts")
def contact(client_id: str, body: ContactInput, request: Request, actor: Actor):
    with db.tx() as conn:
        client = authorize_client(conn, actor, client_id, write=True)
        review = kyc(conn, client)
        guard_open(review)
        check_version(review, body.expectedVersion, "reviewVersion")
        if body.channel == "EMAIL" and body.target.lower() != client["email"].lower():
            fail(422, "CONTACT_TARGET_MISMATCH", "Email contacts must use the current approved client email.")
        attempt = {"id": ident("CONTACT"), "clientId": client_id, "channel": body.channel,
                   "attemptedAt": now(), "initiatedByStaffName": actor["name"],
                   "targetAddressOrNumber": body.target, "deliveryStatus": "REQUESTED",
                   "qualifiesDeadlineAnchor": False, "clientResponded": False}
        if body.channel != "EMAIL" and body.contactEvidence:
            attempt["contactEvidence"] = body.contactEvidence
        if body.channel in {"PHONE", "IN_PERSON"} and len(body.contactEvidence) >= 5:
            attempt.update({"deliveryStatus": "DELIVERED", "deliveryFeedbackNote": body.contactEvidence,
                            "humanContactEvidence": True})
            qualify_contact(review, attempt)
        elif body.channel == "EMAIL":
            # Worker reports local mailbox acceptance separately from response.
            jobs.enqueue(conn, "NOTIFICATION", client_id, {"attemptId": attempt["id"],
                         "ownerId": client["assignedAgentId"], "channel": "EMAIL",
                         "version": client["version"],
                         "expectedReviewVersion": review["reviewVersion"] + 1})
        else:
            attempt["deliveryFeedbackNote"] = "Attempt recorded; no qualifying contact evidence yet."
        review["contactAttempts"].insert(0, attempt)
        result = save_review(conn, "kyc", review, client_id, body.expectedVersion)
    mark(request, "KYC_CONTACT_RECORDED", "KYC_REVIEW", client_id, client_id)
    return result


@router.post("/clients/{client_id}/kyc/response")
def response(client_id: str, body: ResponseInput, request: Request, actor: Actor):
    with db.tx() as conn:
        review = kyc(conn, authorize_client(conn, actor, client_id, write=True))
        guard_open(review)
        check_version(review, body.expectedVersion, "reviewVersion")
        attempts = review["contactAttempts"]
        attempt = next((a for a in attempts if a["id"] == body.contactAttemptId), None)
        if not attempt:
            fail(422, "CONTACT_REQUIRED", "Link the response to a recorded contact attempt.")
        attempt.update({"clientResponded": True, "clientResponseEvidence": body.evidenceNotes,
                        "clientResponseRecordedAt": now()})
        result = save_review(conn, "kyc", review, client_id, body.expectedVersion)
    mark(request, "KYC_RESPONSE_RECORDED", "KYC_REVIEW", client_id, client_id)
    return result


@router.post("/clients/{client_id}/kyc/hold")
def hold(client_id: str, body: Reason, request: Request, actor: Actor):
    with db.tx() as conn:
        review = kyc(conn, authorize_client(conn, actor, client_id, write=True))
        guard_open(review)
        check_version(review, body.expectedVersion, "reviewVersion")
        if review["isOnHold"]:
            fail(409, "ALREADY_ON_HOLD", "Review already on hold.")
        review.update({"isOnHold": True, "holdReason": body.reason, "holdSetAt": now(), "reviewStatus": "ON_HOLD"})
        result = save_review(conn, "kyc", review, client_id, body.expectedVersion)
    mark(request, "KYC_HOLD_SET", "KYC_REVIEW", client_id, client_id)
    return result


@router.post("/clients/{client_id}/kyc/resolve-hold")
def resolve_hold(client_id: str, body: Reason, request: Request, actor: Actor):
    with db.tx() as conn:
        review = kyc(conn, authorize_client(conn, actor, client_id, write=True))
        check_version(review, body.expectedVersion, "reviewVersion")
        if not review["isOnHold"]:
            fail(409, "NOT_ON_HOLD", "Review is not on hold.")
        review.update({"isOnHold": False, "holdResolutionReason": body.reason, "reviewStatus": "IN_REVIEW"})
        result = save_review(conn, "kyc", review, client_id, body.expectedVersion)
    mark(request, "KYC_HOLD_RESOLVED", "KYC_REVIEW", client_id, client_id)
    return result


@router.put("/clients/{client_id}/kyc/complete")
def complete(client_id: str, body: Completion, request: Request, actor: Actor):
    with db.tx() as conn:
        client = authorize_client(conn, actor, client_id, write=True)
        review = kyc(conn, client)
        guard_open(review)
        check_version(review, body.expectedVersion, "reviewVersion")
        if review["isOnHold"]:
            fail(422, "CANNOT_COMPLETE_ON_HOLD", "Resolve HOLD before completion.")
        if not any(a.get("clientResponded") for a in review["contactAttempts"]):
            fail(422, "ACTUAL_RESPONSE_REQUIRED", "Delivery or acceptance is not an actual client response.")
        risk = review["riskAssessment"]
        if not risk["isConfirmedByStaff"] or risk.get("confirmedBand") != body.confirmedBand:
            fail(422, "RISK_CONFIRMATION_REQUIRED", "Confirm the risk band before completing the review.")
        evidence = onboarding(conn, client_id)
        if evidence["status"] != "APPROVED" or client["verificationStatus"] != "VERIFIED":
            fail(422, "APPROVED_EVIDENCE_REQUIRED", "Approve onboarding evidence before KYC completion.")
        if risk.get("inputClientVersion", client["version"]) != client["version"]:
            fail(409, "STALE_RISK_INPUT", "Recalculate and confirm current risk inputs.")
        current_risk(conn, client, review)
        task_id = review.get("activeReviewTaskId")
        if task_id:
            task = child(conn, "task", task_id, client_id)
            if task.get("kycReviewVersion") != review.get("activeReviewCycleVersion"):
                fail(409, "KYC_TASK_LINK_INVALID", "The task no longer matches this review cycle.")
            if task["status"] != "COMPLETED" or task.get("inAppReminderEnabled"):
                task.update({"status": "COMPLETED", "inAppReminderEnabled": False, "updatedAt": now()})
                save(conn, "task", task, client_id, task["version"])
        review["reviewStatus"] = "COMPLETED"
        # The confirmation-time prediction may now be in the past. Only the
        # completion-day policy determines the next cycle, never browser input.
        risk["nextReviewDate"] = risk_rules.next_review_date(body.confirmedBand)
        review["completionHistory"].insert(0, {"completedAt": now(), "completedByStaffName": actor["name"],
                   "confirmedRiskBand": body.confirmedBand, "nextReviewDate": risk["nextReviewDate"],
                   "evidenceNotes": body.evidenceNotes})
        result = save_review(conn, "kyc", review, client_id, body.expectedVersion)
    mark(request, "KYC_REVIEW_COMPLETED", "KYC_REVIEW", client_id, client_id)
    return result


def mask_text(text):
    text = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[EMAIL]", text)
    text = re.sub(r"(?<!\w)[STFGM]\d{7}[A-Z](?!\w)", "[IDENTIFIER]", text, flags=re.I)
    return re.sub(r"(?<!\w)(?:\+\d{1,3}[ -]?)?\d[\d -]{6,}\d(?!\w)", "[PHONE_OR_NUMBER]", text)


def execute_job(conn, job, media_result=None, ai_result=None):
    """Bounded local fixture executor; root worker manages leases/retry/status.

    Does not call real AI or promote candidates. Source owner/version is checked
    again after queue delay, including client deactivation/reassignment.
    """
    payload = job.get("payload", {})
    if isinstance(payload, str):
        payload = json.loads(payload)
    client_id = job.get("clientId") or job.get("client_id")
    client = find(conn, "client", client_id)
    owner = find(conn, "user", client["assignedAgentId"]) if client else None
    queued_owner = payload.get("ownerId") or payload.get("actorId")
    if not client or client["status"] == "DELETED" or not queued_owner or client["assignedAgentId"] != queued_owner or not owner or owner["status"] != "ACTIVE":
        fail(409, "STALE_JOB_OWNER", "Queued work no longer matches the current client owner.")
    if job["kind"] == "AI":
        source = child(conn, "source", payload["sourceId"], client_id)
        check_version(source, payload["sourceVersion"])
        check_version(client, payload["clientVersion"])
        if payload.get("summaryProposalId"):
            proposal = child(conn, "proposal", payload["summaryProposalId"], client_id)
            check_version(proposal, payload["proposalVersion"])
            if proposal["status"] not in {"DRAFT", "CLARIFICATION_REQUESTED"} or proposal.get("proposedSummary", "").strip() or proposal.get("summaryJobId") != job["id"]:
                fail(409, "STALE_SUMMARY_JOB", "The draft changed during summary processing.")
            if not ai_result:
                fail(422, "AI_RESULT_REQUIRED", "A real summary processing result is required.")
            for key in ("proposedSummary", "summaryStatus", "summaryNotice", "summaryRetryable", "summaryStatements", "aiDiagnostics"):
                if key in ai_result:
                    proposal[key] = ai_result[key]
            # Citations may refer to additional source context. Keep it without
            # changing task choices, dismissals or staff issue resolutions.
            proposal["structuredFacts"] = ai_result.get("structuredFacts", proposal.get("structuredFacts", []))
            proposal["sourceEvidenceQuotes"] = ai_result.get("sourceEvidenceQuotes", proposal.get("sourceEvidenceQuotes", []))
            save(conn, "proposal", proposal, client_id, payload["proposalVersion"])
            return {"proposalId": proposal["id"], "sourceId": source["id"]}
        if source["aiStatus"] != "AI_REQUESTED":
            fail(409, "STALE_JOB_STATE", "Source is no longer awaiting AI processing.")
        text = mask_text(source.get("transcribedText") or source["rawContent"])
        # Test fixture retains masked evidence, never masquerades as synthesis.
        proposal = {"id": ident("PROP"), "sourceId": source["id"], "clientId": client_id,
                    "version": 1, "status": "DRAFT", "proposedSummary": "",
                    "summaryStatus": "UNAVAILABLE", "summaryStatements": [], "summaryNotice": ai.SUMMARY_UNAVAILABLE,
                    "reviewIssues": [], "reviewIssueResolutions": [],
                    "sourceEvidenceQuotes": [text[:400]], "proposedClientFields": {},
                    "proposedFollowUpTasks": [], "createdAt": now(),
                    "provider": "DETERMINISTIC_LOCAL_FIXTURE", "sourceVersion": source["version"] + 1,
                    "clientVersion": client["version"], "maskingNotice": "Pattern masking is not full anonymization."}
        from . import runtime
        if runtime.is_cloud() or os.getenv("AI_PROVIDER", "DETERMINISTIC_LOCAL_FIXTURE") == "OLLAMA_LOCAL":
            # Cloud never saves the deterministic fixture: the AI worker passes the Bedrock result in.
            if not ai_result:
                fail(422, "AI_RESULT_REQUIRED", "Real model output is required; no fixture fallback.")
            proposal.update(ai_result)
        save(conn, "proposal", proposal, client_id)
        source.update({"aiStatus": "PROPOSAL_READY", "aiProposalId": proposal["id"]})
        save(conn, "source", source, client_id, source["version"])
        return {"proposalId": proposal["id"], "provider": proposal["provider"]}
    if job["kind"] == "NOTIFICATION":
        review = kyc(conn, client)
        if payload.get("expectedReviewVersion", review["reviewVersion"]) != review["reviewVersion"] or payload.get("version", client["version"]) != client["version"]:
            return {"suppressed": True}
        attempt = next((a for a in review["contactAttempts"] if a["id"] == payload["attemptId"]), None)
        if not attempt or attempt["deliveryStatus"] != "REQUESTED" or review["reviewStatus"] == "COMPLETED":
            return {"suppressed": True}
        attempt.update({"deliveryStatus": "ACCEPTED", "deliveryFeedbackNote": "Local mailbox accepted. No SES delivery or client response is implied."})
        save_review(conn, "kyc", review, client_id, review["reviewVersion"])
        return {"attemptId": attempt["id"], "deliveryStatus": "ACCEPTED", "provider": "LOCAL_MAILBOX"}
    if job["kind"] == "DOCUMENT":
        from . import reconciliation
        evidence = child(conn, "evidence", payload["evidenceId"], client_id)
        storage.ensure_document_review_open(conn, client_id)
        current_review = onboarding(conn, client_id)
        if evidence["id"] in current_review.get("excludedEvidenceIds", []):
            fail(409, "STALE_EVIDENCE_CYCLE", "This document belongs to an earlier evidence cycle.")
        if evidence["uploadStatus"] != "UPLOADED" or not evidence.get("sha256"):
            fail(422, "UNVERIFIED_UPLOAD", "Document processing requires verified uploaded bytes.")
        if not media_result or media_result.get("sourceSha256") != evidence["sha256"]:
            fail(422, "OCR_RESULT_REQUIRED", "A verified real document-processing result is required.")
        candidates = media.mapped_candidates(media_result, client, evidence)
        result = {"jobId": job.get("jobId") or job["id"], "clientId": client_id,
                  "evidenceId": evidence["id"], "version": 1, "status": "COMPLETED", "progressPercent": 100,
                  "createdAt": job.get("created_at", now()), "completedAt": now(),
                  "extractions": candidates, "provider": media_result["provider"],
                  "rawText": media_result["rawText"], "pages": media_result["pages"],
                  "sourceSha256": evidence["sha256"], "sourceVersion": evidence["acceptedVersion"],
                  "notice": media_result.get("notice", "Inspect the exact original before approval.")}
        reconciliation.identify_candidates(result)
        from . import runtime
        if runtime.is_cloud():
            # Candidates retain their source boxes/block IDs and quotes; the original is in S3.
            # Avoid a second full copy of every LINE/form/table in this SQL record.
            result["pages"] = [{k: page[k] for k in ("pageNumber", "width", "height")} for page in media_result["pages"]]
        save(conn, "ocr", result, client_id)
        review = onboarding(conn, client_id)
        if review["status"] not in {"APPROVED", "REJECTED"}:
            for item in review["evidenceChecklist"]:
                if evidence["documentType"] in item.get("acceptedTypes", [item["type"]]):
                    item.update({"isSatisfied": True, "evidenceId": evidence["id"]})
            review["status"] = "PENDING_AGENT_DECISION"
            review["reconciliation"] = reconciliation.evaluate(client, review)
            save_review(conn, "onboarding", review, client_id, review["reviewVersion"])
        return {"evidenceId": evidence["id"], "provider": result["provider"]}
    if job["kind"] == "REMINDER":
        task = child(conn, "task", payload["taskId"], client_id)
        if task["version"] != payload["taskVersion"] or task["status"] in {"COMPLETED", "CANCELLED"} or not task["inAppReminderEnabled"]:
            return {"suppressed": True}
        reminder_id = f"reminder:{task['id']}:{task['version']}"
        if not find(conn, "reminder", reminder_id):
            save(conn, "reminder", {"id": reminder_id, "clientId": client_id, "taskId": task["id"],
                  "title": task["title"], "createdAt": now(), "status": "UNREAD",
                  "notice": "In-app reminder only; no client contact or response."}, client_id)
        return {"reminderId": reminder_id}
    if job["kind"] == "KYC_REVIEW":
        review = kyc(conn, client)
        as_of = date.fromisoformat(payload["asOf"])
        if review["reviewStatus"] != "COMPLETED" or review["reviewVersion"] != payload["reviewVersion"] or review["riskAssessment"]["nextReviewDate"] != payload["nextReviewDate"]:
            return {"suppressed": True}
        if review["riskAssessment"]["nextReviewDate"] > as_of.isoformat():
            return {"suppressed": True}
        cycle_version = review["reviewVersion"] + 1
        task_id = f"kyc-task:{client_id}:{cycle_version}"
        review.update({"reviewStatus": "IN_REVIEW", "riskAssessment": assessment(client, as_of, review.get("riskInputs"), onboarding(conn, client_id)),
                       "activeReviewTaskId": task_id, "activeReviewCycleVersion": cycle_version,
                       "contactAttempts": [], "isDeadlineAnchored": False, "isOnHold": False})
        review.pop("responseDeadlineDate", None)
        updated = save_review(conn, "kyc", review, client_id, review["reviewVersion"])
        if not find(conn, "task", task_id):
            save(conn, "task", {"id": task_id, "clientId": client_id, "title": "Periodic KYC review",
                  "description": "Review current evidence, confirm risk, record actual client response and complete the cycle.",
                  "dueDate": as_of.isoformat(), "priority": "HIGH", "status": "PENDING", "version": 1,
                  "inAppReminderEnabled": True, "reminderNotice": "In-app KYC work; no bank account action.",
                  "createdAt": now(), "updatedAt": now(), "kycReviewVersion": updated["reviewVersion"]}, client_id)
        return {"reviewVersion": updated["reviewVersion"], "taskId": task_id}
    fail(422, "UNSUPPORTED_JOB", "Feature fixture executor supports AI, DOCUMENT and notifications only.")


@router.get("/clients/{client_id}/reminders")
def reminders(client_id: str, actor: Actor):
    with db.tx() as conn:
        authorize_client(conn, actor, client_id, money=True)
        return records.list_records(conn, "reminder", client_id=client_id)


def sweep_due(conn, at=None, limit=200, reminders=True, kyc_reviews=True):
    """Trusted bounded worker entry, never selectable from an HTTP body.

    The local worker runs both halves; on AWS reminder-due runs only the task
    reminders and due-sweep only the KYC due/expiry half (separate schedules).

    Prototype due/expiry policy is deliberately distinct from bank account
    execution. SQL uniqueness makes repeated sweeps enqueue each task once.
    """
    at = at or datetime.now(timezone.utc)
    today = (at if at.tzinfo else at.replace(tzinfo=timezone.utc)).astimezone(risk_rules.PROJECT_TIMEZONE).date().isoformat()
    counts = {"remindersQueued": 0, "reviewsQueued": 0, "reviewsExpired": 0}
    def due_rows(kind, field, boundary):
        # Scope candidates in SQL so unrelated rows cannot starve later due work.
        projection = f"(data::jsonb->>'{field}')" if conn.postgres else f"json_extract(data, '$.{field}')"
        eligible = " AND NOT EXISTS (SELECT 1 FROM records AS marker WHERE marker.kind='dispatch_marker' AND marker.id='reminder-dispatch:' || records.id || ':' || CAST(records.version AS TEXT))" if kind == "task" else ""
        task_state = "(data::jsonb->>'status')" if conn.postgres else "json_extract(data, '$.status')"
        eligible += f" AND {task_state} NOT IN ('COMPLETED','CANCELLED')" if kind == "task" else ""
        enabled = "(data::jsonb->>'inAppReminderEnabled')" if conn.postgres else "json_extract(data, '$.inAppReminderEnabled')"
        eligible += f" AND CAST({enabled} AS TEXT) IN ('true','1')" if kind == "task" else ""
        return [json.loads(row["data"]) for row in conn.execute(
            f"SELECT data FROM records WHERE kind=? AND {projection}<=?{eligible} ORDER BY id LIMIT ?", (kind, boundary, limit)).fetchall()]

    for task in (due_rows("task", "dueDate", today) if reminders else []):
        if task["status"] in {"COMPLETED", "CANCELLED"} or not task["inAppReminderEnabled"] or task["dueDate"] > today:
            continue
        client = find(conn, "client", task["clientId"])
        owner = find(conn, "user", client["assignedAgentId"]) if client else None
        if not client or client["status"] == "DELETED" or not owner or owner["status"] != "ACTIVE":
            continue
        key = f"reminder-dispatch:{task['id']}:{task['version']}"
        if find(conn, "dispatch_marker", key):
            continue
        job = jobs.enqueue(conn, "REMINDER", client["id"], {"taskId": task["id"], "taskVersion": task["version"], "ownerId": client["assignedAgentId"]})
        save(conn, "dispatch_marker", {"id": key, "clientId": client["id"], "jobId": job["jobId"], "createdAt": at.isoformat()}, client["id"])
        counts["remindersQueued"] += 1
    # KYC is a prototype JSON projection; only open/completed cases need work.
    # ponytail: add indexed typed due projections before claiming large-load SLA.
    states = "(data::jsonb->>'reviewStatus')" if conn.postgres else "json_extract(data, '$.reviewStatus')"
    next_date = "(data::jsonb->'riskAssessment'->>'nextReviewDate')" if conn.postgres else "json_extract(data, '$.riskAssessment.nextReviewDate')"
    deadline = "(data::jsonb->>'responseDeadlineDate')" if conn.postgres else "json_extract(data, '$.responseDeadlineDate')"
    held = "(data::jsonb->>'isOnHold')" if conn.postgres else "json_extract(data, '$.isOnHold')"
    responded = "EXISTS (SELECT 1 FROM jsonb_array_elements(data::jsonb->'contactAttempts') AS item WHERE item->>'clientResponded'='true')" if conn.postgres else "EXISTS (SELECT 1 FROM json_each(data, '$.contactAttempts') WHERE json_extract(value, '$.clientResponded')=1)"
    kycs = [] if not kyc_reviews else [json.loads(row["data"]) for row in conn.execute(
        f"SELECT data FROM records WHERE kind='kyc' AND (({states}='COMPLETED' AND {next_date}<=?) OR ({states}='IN_REVIEW' AND {deadline}<? AND CAST({held} AS TEXT) NOT IN ('true','1') AND NOT {responded})) ORDER BY id LIMIT ?", (today, today, limit)).fetchall()]
    for review in kycs:
        client = find(conn, "client", review["clientId"])
        owner = find(conn, "user", client["assignedAgentId"]) if client else None
        if not client or client["status"] == "DELETED" or not owner or owner["status"] != "ACTIVE":
            continue
        if review["reviewStatus"] == "COMPLETED" and review["riskAssessment"]["nextReviewDate"] <= today:
            key = f"kyc-dispatch:{client['id']}:{review['reviewVersion']}:{review['riskAssessment']['nextReviewDate']}"
            if find(conn, "dispatch_marker", key):
                continue
            job = jobs.enqueue(conn, "KYC_REVIEW", client["id"], {"reviewVersion": review["reviewVersion"],
                           "nextReviewDate": review["riskAssessment"]["nextReviewDate"],
                           "asOf": today, "ownerId": client["assignedAgentId"]})
            save(conn, "dispatch_marker", {"id": key, "clientId": client["id"], "jobId": job["jobId"], "createdAt": at.isoformat()}, client["id"])
            counts["reviewsQueued"] += 1
        elif review["reviewStatus"] == "IN_REVIEW" and not review["isOnHold"] and review["isDeadlineAnchored"] and review.get("responseDeadlineDate", "9999") < today and not any(a.get("clientResponded") for a in review["contactAttempts"]):
            review["reviewStatus"] = "EXPIRED"
            save_review(conn, "kyc", review, client["id"], review["reviewVersion"])
            counts["reviewsExpired"] += 1
    return counts
