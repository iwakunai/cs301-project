"""SES Feedback Worker (F6): feedback-q consumer for SES events from the EventBridge rule ses-feedback.

Each queue record is one EventBridge event (not a job envelope). The worker correlates it to the
delivery record through the attemptId tag notify-worker put on the email (the NOTIFICATION job ID)
and, if the SES message ID is known, checks it matches.

- Dedup: one marker per EventBridge event ID; a redelivered event changes nothing.
- Ordering guard: a contact attempt only moves forward, from REQUESTED / ACCEPTED / UNKNOWN to
  DELIVERED, BOUNCED (permanent bounce) or FAILED (reject). A late Send or DeliveryDelay event,
  or a transient bounce, is recorded on the delivery record only.
- Deadline: the first DELIVERED email anchors the KYC response deadline once (qualify_contact),
  only while that review cycle is IN_REVIEW and not on HOLD. Retries never extend it.
- Delivery is not a client response. The Agent records an actual response through Core.

Events for unknown attempt tags (e.g. a staff email sent by Cognito) are acknowledged and ignored.
"""
import json
import logging
import os
import re

from . import _jobs, bootstrap, queue_arn, stable_event_id
from .notify_worker import update_attempt

log = bootstrap("worker")

SERVICE = {"id": "feedback-worker", "name": "SES feedback worker", "role": "SERVICE"}
TAG = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
OPEN = {"REQUESTED", "ACCEPTED", "UNKNOWN"}
NOTES = {
    "DELIVERED": "SES reports the email reached the recipient's mail server. This is not a client response.",
    "BOUNCED": "SES reports a permanent bounce; the address did not accept the email.",
    "FAILED": "SES rejected the email after acceptance; it was not sent.",
}


class Ignored(Exception):
    """The event is well-formed but not ours to apply (unknown tag, etc.); acknowledge it."""


def parse(body):
    """Return (event_id, event_type, attempt_id, message_id, bounce_type) from one EventBridge event."""
    event = json.loads(body)
    if not isinstance(event, dict) or event.get("source") != "aws.ses" or not isinstance(event.get("detail"), dict):
        raise ValueError("Not an SES EventBridge event.")
    event_id, detail = event.get("id"), event["detail"]
    if not isinstance(event_id, str) or not TAG.match(event_id.replace(".", "-")):
        raise ValueError("Missing event ID.")
    event_type = detail.get("eventType")
    mail = detail.get("mail") if isinstance(detail.get("mail"), dict) else {}
    tags = mail.get("tags") if isinstance(mail.get("tags"), dict) else {}
    attempt = tags.get("attemptId")
    attempt_id = attempt[0] if isinstance(attempt, list) and attempt and isinstance(attempt[0], str) else None
    if not attempt_id or not TAG.match(attempt_id):
        raise Ignored("No attempt tag.")
    bounce = detail.get("bounce") if isinstance(detail.get("bounce"), dict) else {}
    return event_id, event_type, attempt_id, mail.get("messageId"), bounce.get("bounceType")


def new_status(event_type, bounce_type):
    if event_type == "Delivery":
        return "DELIVERED"
    if event_type == "Bounce" and bounce_type == "Permanent":
        return "BOUNCED"
    if event_type == "Reject":
        return "FAILED"
    return None   # Send, DeliveryDelay, Complaint, transient bounce: recorded only


def apply(body):
    """Apply one SES event. Returns a short outcome; raises for a retryable failure."""
    from app import db, features, records
    try:
        event_id, event_type, attempt_id, message_id, bounce_type = parse(body)
    except Ignored:
        return "ignored"
    status = new_status(event_type, bounce_type)
    context = {"actor": SERVICE, "revisions": []}
    token = records.request_context.set(context)
    outcome, delivery = "recorded", None
    try:
        with db.tx() as c:
            marker_id = f"ses-feedback:{event_id}"
            if features.find(c, "dispatch_marker", marker_id):
                return "duplicate"
            delivery = features.find(c, "delivery", attempt_id)
            if not delivery or delivery.get("provider") != "SES":
                return "ignored"
            if delivery.get("providerMessageId") and message_id and delivery["providerMessageId"] != message_id:
                return "ignored"
            client_id = delivery["clientId"]
            records.save(c, "dispatch_marker", {"id": marker_id, "clientId": client_id, "createdAt": records.now()},
                         client_id=client_id)
            events = list(delivery.get("feedbackEvents", []))[-19:]
            events.append({"type": event_type, "bounceType": bounce_type, "receivedAt": records.now()})
            delivery["feedbackEvents"] = events
            if status and delivery["status"] in {"SEND_REQUESTED", "ACCEPTED", "UNKNOWN"}:
                delivery["status"] = status
                outcome = status.lower()
            if message_id and not delivery.get("providerMessageId"):
                delivery["providerMessageId"] = message_id
            records.save(c, "delivery", delivery, client_id=client_id)
            if status and delivery.get("attemptId"):
                changed = update_attempt(c, client_id, delivery["attemptId"], status, NOTES[status], OPEN, message_id)
                if changed:
                    review, attempt = changed
                    if (status == "DELIVERED" and review["reviewStatus"] == "IN_REVIEW" and not review["isOnHold"]):
                        features.qualify_contact(review, attempt)
                    features.save_review(c, "kyc", review, client_id, review["reviewVersion"])
    finally:
        records.request_context.reset(token)
        _jobs.capture_revisions(context, "NOTIFICATION_FEEDBACK_STATE_RETAINED")
    if status and delivery:
        _audit(delivery, event_id, status)
    return outcome


def _audit(delivery, event_id, status):
    from app import audit
    try:
        audit.capture(SERVICE, "NOTIFICATION_" + status, "NOTIFICATION", delivery["id"],
                      outcome="FAILED" if status in {"BOUNCED", "FAILED"} else "SUCCESS",
                      client_id=delivery["clientId"], event_id=stable_event_id(delivery["id"], "FEEDBACK", event_id))
    except Exception:
        logging.getLogger("crm.audit").error("Feedback audit unavailable; saved delivery state preserved")


def handler(event, context):
    """Partial-batch consumer. Only records from the feedback queue are accepted."""
    expected = queue_arn(os.getenv("AWS_QUEUE_URL_FEEDBACK_Q"), "AWS_QUEUE_URL_FEEDBACK_Q")
    if not isinstance(event, dict) or set(event) != {"Records"} or not isinstance(event["Records"], list):
        raise ValueError("Expected an SQS event.")
    failures, counts = [], {}
    for record in event["Records"]:
        message_id = record.get("messageId") if isinstance(record, dict) else None
        if not isinstance(message_id, str):
            raise ValueError("Malformed queue record.")
        try:
            if record.get("eventSource") != "aws:sqs" or record.get("eventSourceARN") != expected:
                raise ValueError("Unexpected queue source.")
            body = record.get("body")
            if not isinstance(body, str) or len(body.encode("utf-8")) > 262144:
                raise ValueError("Unexpected body.")
            result = apply(body)
            counts[result] = counts.get(result, 0) + 1
        except Exception:
            # No event or provider text in logs.
            failures.append({"itemIdentifier": message_id})
    log.info(json.dumps({"mode": "SES_FEEDBACK", "failed": len(failures), **counts}, sort_keys=True))
    return {"batchItemFailures": failures}
