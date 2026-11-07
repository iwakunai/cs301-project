"""Service-boundary messaging. Durable claims/receipts remain application work."""
import inspect
import json
import re
from urllib.parse import urlsplit

from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError
from .common import REGION, CloudConfigurationError, make_client, require_sg_arn

KINDS = frozenset({"AI", "DOCUMENT", "AUDIO", "IMPORT", "AUDIT", "NOTIFICATION", "STAFF_RECOVERY", "REMINDER", "KYC_REVIEW"})


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,200}", value):
        raise ValueError("Expected a bounded server-owned identifier.")
    return value


class SQSJobs:
    """Send only stable job references; workers load authorized state from SQL."""

    def __init__(self, queues, *, client=None):
        self.queues = dict(queues)
        if not self.queues or not set(self.queues) <= KINDS:
            raise CloudConfigurationError("Configure reviewed job purposes explicitly.")
        for url in self.queues.values():
            parsed = urlsplit(url)
            if (parsed.scheme != "https" or parsed.netloc != f"sqs.{REGION}.amazonaws.com"
                    or not re.fullmatch(r"/\d{12}/[A-Za-z0-9_-]{1,80}", parsed.path)
                    or parsed.query or parsed.fragment):
                raise CloudConfigurationError("Expected a Singapore standard SQS queue URL.")
        self.client = client if client is not None else make_client("sqs", read_timeout=10)

    def send(self, kind, job_id):
        if kind not in self.queues:
            raise ValueError("No configured queue for this job purpose.")
        envelope = {"schemaVersion": 1, "kind": kind, "jobId": identifier(job_id)}
        result = self.client.send_message(QueueUrl=self.queues[kind], MessageBody=json.dumps(envelope, sort_keys=True))
        if not result.get("MessageId"):
            raise RuntimeError("Queue acceptance is unknown; keep the durable intent pending.")
        return {"status": "PUBLISHED", "messageId": result["MessageId"], "jobId": job_id}


def process_sqs_batch(event, *, expected_queue_arn, allowed_kinds, process):
    """Partial failures; synchronous callback owns checks/idempotent commit.

    This helper is not an HTTP endpoint or proof of invocation IAM. Deployment
    must bind it to the trusted queue. The callback must raise when work cannot
    be committed; do not pass a worker that swallows failures. Awaitable returns
    fail the record rather than acknowledging work that has not executed.
    It never sends a failed record to a DLQ.
    """
    require_sg_arn(expected_queue_arn, "sqs")
    allowed = frozenset(allowed_kinds)
    if not allowed or not allowed <= KINDS:
        raise ValueError("Configure the consumer's reviewed job purposes.")
    if not isinstance(event, dict) or "requestContext" in event or set(event) != {"Records"}:
        raise ValueError("Expected an SQS event, not an HTTP request or scheduled mode.")
    records = event["Records"]
    if not isinstance(records, list) or not 1 <= len(records) <= 10:
        raise ValueError("Configure a bounded standard-queue batch of one to ten records.")
    seen = set()
    # Validate delivery IDs before side effects: malformed IDs fail the whole
    # invocation, since no trustworthy partial-response identity is available.
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("Malformed queue record.")
        mid = identifier(record.get("messageId"))
        if mid in seen:
            raise ValueError("Duplicate queue delivery identifier in one batch.")
        seen.add(mid)
    failures = []
    for record in records:
        try:
            if record.get("eventSource") != "aws:sqs" or record.get("eventSourceARN") != expected_queue_arn:
                raise ValueError("Unexpected queue source.")
            raw = record.get("body")
            if not isinstance(raw, str) or len(raw.encode("utf-8")) > 1024:
                raise ValueError("Queue envelope exceeds the reference-only bound.")
            body = json.loads(raw)
            if (not isinstance(body, dict) or set(body) != {"schemaVersion", "kind", "jobId"}
                    or type(body["schemaVersion"]) is not int or body["schemaVersion"] != 1
                    or body["kind"] not in allowed):
                raise ValueError("Unsupported queue envelope.")
            outcome = process(body["kind"], identifier(body["jobId"]))
            if inspect.isawaitable(outcome):
                if inspect.iscoroutine(outcome):
                    outcome.close()
                raise ValueError("Queue callback must complete synchronously.")
        except Exception:
            # Do not expose payload/provider exception text in operational logs.
            failures.append({"itemIdentifier": record["messageId"]})
    return {"batchItemFailures": failures}


class SESNotifications:
    """One send attempt; caller persists SEND_REQUESTED before invoking.

    SES has no application attempt-ID deduplication guarantee. Never invoke this
    again for UNKNOWN without reconciliation of the durable delivery receipt.
    """

    def __init__(self, from_address, *, configuration_set, client=None):
        self.from_address = self.email(from_address)
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", configuration_set):
            raise CloudConfigurationError("A reviewed SES feedback configuration set is required.")
        self.configuration_set = configuration_set
        self.client = client if client is not None else make_client("sesv2", read_timeout=10)

    @staticmethod
    def email(address):
        if not isinstance(address, str) or len(address) > 254 or not re.fullmatch(r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+", address):
            raise ValueError("Expected a configured email address.")
        return address

    def send(self, *, to_address, subject, text, attempt_id, reply_to_address=None):
        self.email(to_address)
        reply_to = self.email(reply_to_address) if reply_to_address is not None else None
        if not isinstance(subject, str) or not 1 <= len(subject) <= 200 or "\n" in subject or "\r" in subject:
            raise ValueError("Expected a bounded notification subject.")
        if not isinstance(text, str) or not 1 <= len(text.encode("utf-8")) <= 64000:
            raise ValueError("Expected a bounded notification body.")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", attempt_id):
            raise ValueError("Expected a stable SES attempt tag.")
        try:
            reply_headers = {"ReplyToAddresses": [reply_to]} if reply_to else {}
            result = self.client.send_email(
                FromEmailAddress=self.from_address,
                Destination={"ToAddresses": [to_address]},
                Content={"Simple": {"Subject": {"Data": subject, "Charset": "UTF-8"},
                                    "Body": {"Text": {"Data": text, "Charset": "UTF-8"}}}},
                EmailTags=[{"Name": "attemptId", "Value": attempt_id}],
                ConfigurationSetName=self.configuration_set, **reply_headers)
        except ClientError as error:
            status = error.response.get("ResponseMetadata", {}).get("HTTPStatusCode", 500)
            return {"attemptId": attempt_id, "status": "UNKNOWN" if status >= 500 else "FAILED", "provider": "SES"}
        except NoCredentialsError:
            return {"attemptId": attempt_id, "status": "FAILED", "provider": "SES"}
        except BotoCoreError:
            return {"attemptId": attempt_id, "status": "UNKNOWN", "provider": "SES"}
        message_id = result.get("MessageId")
        return {"attemptId": attempt_id, "status": "ACCEPTED" if message_id else "UNKNOWN",
                "provider": "SES", "providerMessageId": message_id}


class AuditCaptureDispatch:
    """Submit genuine retained references AFTER business outcome; not delivery.

    Core sends one REVISION reference per saved revision (audit.dispatch_revisions) and the capture
    Lambda writes the event (audit.capture_revision). AUTH_CHECKPOINT and JOB_OUTCOME have no consumer yet.
    No retained reference means this helper cannot reconstruct a lost read/auth.
    """

    def __init__(self, function_arn, *, client=None):
        self.function_arn = require_sg_arn(function_arn, "lambda", "function:")
        self.client = client if client is not None else make_client("lambda", read_timeout=10)

    def submit(self, *, event_id, source_kind, source_id):
        if source_kind not in {"REVISION", "AUTH_CHECKPOINT", "JOB_OUTCOME"}:
            raise ValueError("Audit repair requires a genuine retained source.")
        payload = {"schemaVersion": 1, "eventId": identifier(event_id),
                   "sourceKind": source_kind, "sourceId": identifier(source_id)}
        try:
            response = self.client.invoke(FunctionName=self.function_arn, InvocationType="Event",
                                          Payload=json.dumps(payload, sort_keys=True).encode("utf-8"))
            accepted = response.get("StatusCode") == 202
            # Do not retain the streaming response object or claim a sink receipt.
            body = response.get("Payload")
            if body is not None:
                body.close()
            return {"eventId": event_id, "status": "ACCEPTED" if accepted else "UNKNOWN"}
        except (BotoCoreError, ClientError):
            # Business work already finished. Caller records/repairs this gap;
            # a successful domain commit must not be represented as rolled back.
            return {"eventId": event_id, "status": "UNKNOWN"}
