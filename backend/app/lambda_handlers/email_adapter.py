"""email-adapter (diagram F4.1): mime-q consumer for mail SES received into B05 raw/.

Each SQS record carries one S3 ObjectCreated event (the B05 notification, D-CH5). Per message:
read that exact B05 version (bounded); trust only the topmost SES verdict headers and accept
DMARC pass or aligned DKIM pass, spam/virus not FAIL (D-CH2); bind the single From: address to
exactly one client with an ACTIVE Agent owner; dedupe on Message-ID with a trace-free
fingerprint; then commit the EMAIL interaction source and its attachments in one transaction.
Attachments are written once to B08 originals/ or B06 audio/ and bound to their exact version
(D-CH1); a refused attachment never refuses the message.

Refusals are acknowledged and recorded only in audit (EMAIL_REFUSED, reason code and B05
object, never the sender address); the raw message stays in B05. Transient errors fail the
record so SQS redelivers; the retry is idempotent (same evidence IDs, same S3 keys).
"""
import json
import logging
import os
from urllib.parse import unquote_plus

from . import bootstrap, queue_arn, stable_event_id

log = bootstrap("worker")

SERVICE = {"id": "SYSTEM:EMAIL_ADAPTER", "name": "Email adapter", "role": "SYSTEM"}
ADAPTER = "SES_EMAIL_ADAPTER"
PREFIX = "raw/"
MAX_MIME_BYTES = 15 * 1024 * 1024          # base64 of the 10 MiB attachment bound, plus text
ATTACHMENT_BYTES = 10 * 1024 * 1024
SES_SETUP_OBJECT = "AMAZON_SES_SETUP_NOTIFICATION"

# HTTP-style refusals from shared channel code that mean "this message will never be accepted".
REFUSAL_CODES = frozenset({"MESSAGE_ID_REQUIRED", "PLAIN_TEXT_REQUIRED", "INVALID_MIME", "CHANNEL_IDENTITY_MISMATCH",
                           "CHANNEL_CLIENT_UNAVAILABLE", "MESSAGE_REPLAY_CONFLICT", "CHANNEL_ATTACHMENT_LIMIT"})


class RefusalPersistenceError(RuntimeError):
    """Permanent intake refusal is not yet durably confirmed; queue delivery must retry."""


def diagnostic(ref, stage, outcome, error=None):
    """Bounded control-plane diagnostics, never message/object/address/provider text."""
    value = {"pipeline": "shared-email-v1", "stage": stage, "outcome": outcome,
             "correlation": stable_event_id(ref.get("bucket", ""), ref.get("key", ""), ref.get("versionId", ""), "EMAIL")}
    if error is not None:
        value["errorType"] = ("REFUSAL_PERSISTENCE" if isinstance(error, RefusalPersistenceError)
                              else "ELIGIBILITY_CHANGED" if type(error).__name__ == "EmailIntakeChanged"
                              else "RETRY_REQUIRED")
        response = getattr(error, "response", {})
        details = response.get("Error", {}) if isinstance(response, dict) else {}
        code = details.get("Code") if isinstance(details, dict) else None
        if code in {"AccessDenied", "AccessDeniedException", "Throttling", "ThrottlingException", "RequestTimeout",
                    "InternalError", "ServiceUnavailable", "NoSuchKey", "NoSuchVersion", "SlowDown"}:
            value["serviceCode"] = code
    log.info(json.dumps(value, sort_keys=True))


def mail_store():
    from app.aws.storage import RawMailObjects
    return RawMailObjects(os.getenv("AWS_BUCKET_MIME", ""), PREFIX, os.getenv("AWS_KMS_KEY_ARN", ""))


def attachment_stores():
    from app.aws.storage import S3PrivateObjects
    key = os.getenv("AWS_KMS_KEY_ARN", "")
    return (S3PrivateObjects(os.getenv("AWS_BUCKET_EVIDENCE", ""), "originals/", key),
            S3PrivateObjects(os.getenv("AWS_BUCKET_AUDIO", ""), "audio/", key))


def s3_object(body, bucket):
    """The one ObjectCreated record S3 puts in each message, or None for the S3 test event."""
    event = json.loads(body)
    if isinstance(event, dict) and event.get("Event") == "s3:TestEvent" and event.get("Service") == "Amazon S3":
        return None
    records = event.get("Records") if isinstance(event, dict) else None
    if not isinstance(records, list) or len(records) != 1 or not isinstance(records[0], dict):
        raise ValueError("Expected one S3 event record.")
    record = records[0]
    s3 = record.get("s3") or {}
    if (record.get("eventSource") != "aws:s3" or not str(record.get("eventName", "")).startswith("ObjectCreated:")
            or (s3.get("bucket") or {}).get("name") != bucket):
        raise ValueError("Unexpected S3 event source.")
    obj = s3.get("object") or {}
    key, version, size = unquote_plus(str(obj.get("key", ""))), obj.get("versionId"), obj.get("size")
    if not key.startswith(PREFIX) or not isinstance(version, str) or not version or type(size) is not int:
        raise ValueError("Unexpected S3 object reference.")
    return {"bucket": bucket, "key": key, "versionId": version, "size": size}


def refuse(ref, code):
    """Audit-only record: bounded reason and the exact B05 object; no sender, subject or body.

    The event ID is stable per object version, so a redelivered refusal is recorded once.
    """
    from app import audit
    confirmed = audit.capture_confirmed(SERVICE, "EMAIL_REFUSED", "EMAIL", f"{ref['key']}?versionId={ref['versionId']}", outcome="DENIED",
                  event_id=stable_event_id(ref["bucket"], ref["key"], ref["versionId"], "EMAIL_REFUSED"), reason=code)
    if not confirmed:
        raise RefusalPersistenceError("Refusal persistence must be reconciled before acknowledgement.")
    diagnostic(ref, "REFUSAL", code)
    return "refused:" + code


def _audit_ingested(revisions):
    """Same as Core: each committed revision is captured under the action, keyed by revision ID."""
    from app import audit
    try:
        audit.capture_revisions(revisions, "EMAIL_SOURCE_INGESTED")
    except Exception:
        logging.getLogger("crm.audit").error("Email adapter audit unavailable; ingested source preserved")


def ingest(ref, *, store_factory=mail_store, attachments_factory=attachment_stores):
    from email import policy
    from email.parser import BytesParser
    from app import channels, db, features, records
    from app.features import DOCUMENT_CATEGORIES
    if ref["key"].endswith(SES_SETUP_OBJECT):
        return "ignored"
    if not 0 < ref["size"] <= MAX_MIME_BYTES:
        return refuse(ref, "MESSAGE_TOO_LARGE")
    raw = store_factory().read(ref["key"], ref["versionId"], max_bytes=MAX_MIME_BYTES)
    try:
        address = channels.sender_address(BytesParser(policy=policy.default).parsebytes(raw, headersonly=True))
        channels.check_verdicts(raw, address)
        mail = channels.parse_mail(raw, categories=DOCUMENT_CATEGORIES, default_type=channels.UNCLASSIFIED)
    except channels.MailRefused as refusal:
        return refuse(ref, refusal.code)
    except Exception as error:
        code = channels.refusal_code(error)
        if code in REFUSAL_CODES:
            return refuse(ref, code)
        raise
    documents, audio = attachments_factory()
    store = channels.CloudAttachmentStore(documents, audio, seed=f"{ref['bucket']}/{ref['key']}/{ref['versionId']}")
    fingerprint = channels.mail_fingerprint(raw)
    stage = "PREFLIGHT"
    context = {"actor": SERVICE, "revisions": []}
    token = records.request_context.set(context)
    try:
        with db.tx() as conn:
            client = channels.bind_email(conn, address, lock=True)
            if channels.existing_source(conn, client, ADAPTER, mail["messageId"], fingerprint):
                return "duplicate"
            expected = (client["id"], client["assignedAgentId"])
            review = features.find(conn, "onboarding", client["id"]) or {}
            review_cycle = review.get("reviewCycle", 1)
            document_open = review.get("status") not in {"APPROVED", "REJECTED"}
        # Immutable writes cannot be rolled back with SQL. Deterministic keys allow a
        # redelivery to recover the same receipts after a lost write/commit response.
        stage = "STAGE_ORIGINALS"
        staged = store.stage(mail["attachments"], total_limit=ATTACHMENT_BYTES, document_open=document_open)
        stage = "COMMIT_SOURCE"
        with db.tx() as conn:
            client = channels.bind_email(conn, address, lock=True, expected=expected)
            if channels.existing_source(conn, client, ADAPTER, mail["messageId"], fingerprint):
                return "duplicate"
            src = channels.source(conn, client, "EMAIL", mail["subject"], mail["text"],
                                  {"sender": address, "externalMessageId": mail["messageId"],
                                   "rawObject": {"key": ref["key"], "versionId": ref["versionId"]}},
                                  ADAPTER, mail["messageId"], fingerprint)
            owner = channels.active_owner(conn, client)
            store.bind(conn, owner, client["id"], src, staged, review_cycle=review_cycle)
    except Exception as error:
        code = channels.refusal_code(error)
        if code in REFUSAL_CODES:
            return refuse(ref, code)
        diagnostic(ref, stage, "RETRY", error)
        raise
    finally:
        records.request_context.reset(token)
    _audit_ingested(context["revisions"])
    diagnostic(ref, "COMMIT_SOURCE", "INGESTED")
    return "ingested" if context["revisions"] else "duplicate"


def process_batch(event, *, expected_queue_arn, bucket, ingest_one=ingest):
    """Partial-failure batch over S3 events (not the publisher's job envelope)."""
    from app.aws.messaging import identifier
    if not isinstance(event, dict) or "requestContext" in event or set(event) != {"Records"}:
        raise ValueError("Expected an SQS event, not an HTTP request or scheduled mode.")
    records = event["Records"]
    if not isinstance(records, list) or not 1 <= len(records) <= 10:
        raise ValueError("Configure a bounded standard-queue batch of one to ten records.")
    seen = set()
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("Malformed queue record.")
        mid = identifier(record.get("messageId"))
        if mid in seen:
            raise ValueError("Duplicate queue delivery identifier in one batch.")
        seen.add(mid)
    failures, outcomes = [], []
    for record in records:
        try:
            if record.get("eventSource") != "aws:sqs" or record.get("eventSourceARN") != expected_queue_arn:
                raise ValueError("Unexpected queue source.")
            body = record.get("body")
            if not isinstance(body, str) or len(body.encode("utf-8")) > 8192:
                raise ValueError("S3 event exceeds its bound.")
            ref = s3_object(body, bucket)
            outcomes.append("test-event" if ref is None else ingest_one(ref))
        except Exception as error:
            # No message content or provider text in logs.
            failures.append({"itemIdentifier": record["messageId"]})
            diagnostic({}, "QUEUE_RECORD", "RETRY", error)
    log.info(json.dumps({"outcomes": outcomes, "failed": len(failures)}, sort_keys=True))
    return {"batchItemFailures": failures}


def handler(event, context):
    return process_batch(event, expected_queue_arn=queue_arn(os.getenv("AWS_QUEUE_URL_MIME_Q"), "AWS_QUEUE_URL_MIME_Q"),
                         bucket=os.getenv("AWS_BUCKET_MIME", ""))
