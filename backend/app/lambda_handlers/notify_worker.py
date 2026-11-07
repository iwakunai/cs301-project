"""Notification Worker (F6 contact, client notices): notify-q consumer, one SES send per NOTIFICATION job.

Order per job (the AWS form of worker.send_notification):
1. Claim the job. Recheck the client, its active owner and the queued version; for a KYC contact
   attempt, also that the attempt is still REQUESTED, the review is open, not on HOLD, and the
   address is the client's current email. Anything stale is suppressed (COMPLETED, nothing sent).
2. Save a delivery record with status SEND_REQUESTED *before* calling SES.
3. Call SES SendEmail once, tagged attemptId=<job ID> for feedback correlation.
4. Save the outcome: ACCEPTED (SES message ID), FAILED (SES refused, e.g. sandbox recipient),
   or UNKNOWN (timeout / 5xx: the email may or may not have been sent).

A redelivery that finds a delivery record never sends again: SEND_REQUESTED becomes UNKNOWN.
SES acceptance is not delivery and never a client response; feedback-worker records delivery
and bounces, and the Agent records an actual response through Core.
"""
import os

from . import _jobs, bootstrap, queue_arn

log = bootstrap("worker")

SERVICE = {"id": "notify-worker", "name": "Notification worker", "role": "SERVICE"}
LEASE_SECONDS = 90   # past the 60 s function timeout, inside the 360 s queue visibility

FOOTER = ("\n\nThis is a synthetic message from the Scrooge Global Bank CRM course project (CS301). "
          "No real bank account or transaction is involved.")
MESSAGES = {
    "KYC_CONTACT": ("Scrooge Global Bank: your periodic account review",
                    "Your relationship manager would like to complete your periodic Know Your Customer review. "
                    "Please contact your relationship manager through your usual channel."),
    "CLIENT_CREATED": ("Scrooge Global Bank: your client profile was created",
                       "Your client profile has been created by your relationship manager."),
    "CLIENT_UPDATED": ("Scrooge Global Bank: your client profile was updated",
                       "Your client profile details were updated by your relationship manager."),
    "CLIENT_VERIFIED": ("Scrooge Global Bank: your client profile was verified",
                        "Your client profile has been verified."),
    "CLIENT_DELETED": ("Scrooge Global Bank: your client profile was closed",
                       "Your client profile has been closed."),
    "ACCOUNT_CREATED": ("Scrooge Global Bank: a new account was opened",
                        "A new account has been opened in your name."),
    "ACCOUNT_CLOSED": ("Scrooge Global Bank: an account was closed",
                       "One of your accounts has been closed."),
    "ONBOARDING_DECIDED": ("Scrooge Global Bank: your onboarding review is complete",
                           "Your relationship manager has completed the review of your onboarding documents."),
}
OUTCOME_NOTES = {
    "ACCEPTED": "SES accepted the email for sending. This is not delivery and not a client response.",
    "FAILED": "SES refused the email (for example, an unverified recipient while SES is in sandbox). Nothing was sent.",
    "UNKNOWN": "The send outcome is unknown; it is not resent automatically. Check for SES feedback before contacting again.",
}


def sender():
    from app.aws.messaging import SESNotifications
    return SESNotifications(os.getenv("SES_FROM_ADDRESS", ""), configuration_set=os.getenv("SES_CONFIGURATION_SET_NAME", ""))


def _attempt(review, attempt_id):
    return next((a for a in review["contactAttempts"] if a["id"] == attempt_id), None)


def _stale(c, job, client):
    """True when the queued notice no longer matches current state (the local worker's rules)."""
    from app import features
    payload = job["payload"]
    if not client:
        return True
    owner = features.find(c, "user", client["assignedAgentId"])
    queued_owner = payload.get("ownerId") or payload.get("actorId")
    if (not owner or owner["status"] != "ACTIVE"
            or (client["status"] == "DELETED" and payload.get("purpose") != "CLIENT_DELETED")
            or (queued_owner and queued_owner != owner["id"])
            or (payload.get("version") and payload["version"] != client["version"])):
        return True
    if payload.get("attemptId"):
        review = features.kyc(c, client)
        attempt = _attempt(review, payload["attemptId"])
        if (not attempt or attempt["deliveryStatus"] != "REQUESTED" or review["isOnHold"]
                or review["reviewStatus"] in {"COMPLETED", "EXPIRED"}
                or attempt["targetAddressOrNumber"].lower() != client["email"].lower()):
            return True
    elif payload.get("purpose") not in MESSAGES:
        return True
    return False


def update_attempt(c, client_id, attempt_id, status, note, allowed_from, message_id=None):
    """Move a KYC contact attempt's delivery status forward; never backwards, never a response.

    Returns (review, attempt) for the caller to save, or None when nothing should change."""
    from app import features
    client = features.find(c, "client", client_id)
    if not client:
        return None
    if c.postgres:
        # Lock the review before reading it, so the expected-version save cannot race an Agent's edit.
        c.execute("SELECT id FROM records WHERE kind='kyc' AND id=? FOR UPDATE", (client_id,)).fetchone()
    review = features.kyc(c, client)
    attempt = _attempt(review, attempt_id)
    if not attempt or attempt["deliveryStatus"] not in allowed_from:
        return None
    attempt.update(deliveryStatus=status, deliveryFeedbackNote=note)
    if message_id:
        attempt["providerMessageId"] = message_id
    return review, attempt


def _record_attempt(c, job, status, message_id):
    from app import features
    attempt_id = job["payload"].get("attemptId")
    if not attempt_id:
        return
    changed = update_attempt(c, job["client_id"], attempt_id, status, OUTCOME_NOTES[status], {"REQUESTED"}, message_id)
    if changed:
        review, _ = changed
        features.save_review(c, "kyc", review, job["client_id"], review["reviewVersion"])


def _reply_to(job):
    """Only KYC contacts advertise the operator-verified shared intake address."""
    payload = job["payload"]
    if payload.get("purpose") == "CLIENT_DELETED":
        return None
    if not payload.get("attemptId") and payload.get("purpose") != "KYC_CONTACT":
        return None
    address = os.getenv("SES_REPLY_TO_ADDRESS", "")
    if not address:
        return None
    from app.aws.messaging import SESNotifications
    return SESNotifications.email(address)


def _message(job):
    payload = job["payload"]
    subject, body = MESSAGES["KYC_CONTACT" if payload.get("attemptId") else payload["purpose"]]
    reply_to = _reply_to(job)
    if reply_to:
        body = ("Your relationship manager would like to complete your periodic Know Your Customer review. "
                f"You can reply to this message or email {reply_to} from the email address registered on your client profile. "
                "Your relationship manager will review the received message in the CRM.")
    return subject, body + FOOTER


def _prepare(job):
    """First transaction: suppress, resolve an earlier ambiguous send, or record SEND_REQUESTED.

    Returns (result, None) when the job is finished, or (None, message) when SES must be called."""
    from app import db, features, records
    with db.tx() as c:
        _jobs.still_claimed(c, job)
        prior = _jobs.prior_result(c, job)
        if prior is not None:
            return _jobs.complete(c, job, prior), None
        client = features.find(c, "client", job["client_id"])
        if _stale(c, job, client):
            return _jobs.complete(c, job, {"suppressed": True}), None
        delivery = features.find(c, "delivery", job["id"])
        if delivery:
            # An earlier delivery reached SES or crashed around it: never send blindly again.
            if delivery["status"] == "SEND_REQUESTED":
                delivery["status"] = "UNKNOWN"
                records.save(c, "delivery", delivery, client_id=client["id"])
                _record_attempt(c, job, "UNKNOWN", None)
            return _jobs.complete(c, job, {"deliveryStatus": delivery["status"], "provider": "SES"}), None
        subject, text = _message(job)
        records.save(c, "delivery", {"id": job["id"], "clientId": client["id"], "status": "SEND_REQUESTED",
                                     "version": 1, "provider": "SES",
                                     "purpose": job["payload"].get("purpose", "KYC_CONTACT"),
                                     "attemptId": job["payload"].get("attemptId"), "createdAt": records.now()},
                     client_id=client["id"])
        message = {"to_address": client["email"], "subject": subject, "text": text, "attempt_id": job["id"]}
        reply_to = _reply_to(job)
        if reply_to:
            message["reply_to_address"] = reply_to
        return None, message


def _work(job, send_factory):
    from app import db, features, records
    result, message = _prepare(job)
    if message is None:
        return result
    outcome = send_factory().send(**message)
    status = outcome["status"]
    with db.tx() as c:
        # Persist the outcome even if the lease moved on: the send already happened (or may have).
        delivery = features.find(c, "delivery", job["id"])
        if delivery["status"] == "SEND_REQUESTED":
            delivery["status"] = status   # SES feedback may already have moved it forward; never move it back
        delivery.update(providerMessageId=delivery.get("providerMessageId") or outcome.get("providerMessageId"),
                        sentAt=records.now())
        records.save(c, "delivery", delivery, client_id=job["client_id"])
        _record_attempt(c, job, status, outcome.get("providerMessageId"))
        return _jobs.complete(c, job, {"deliveryStatus": status, "provider": "SES",
                                       "notice": "SES acceptance is not a client response."})


def process_one(job_id, send_factory=sender, now=None):
    return _jobs.run(job_id, kind="NOTIFICATION", service=SERVICE, lease_seconds=LEASE_SECONDS,
                     work=lambda job: _work(job, send_factory),
                     failure_message="Notification processing failed; review the contact state.", now=now)


def handler(event, context):
    from app.aws.messaging import process_sqs_batch
    return process_sqs_batch(event, expected_queue_arn=queue_arn(os.getenv("AWS_QUEUE_URL_NOTIFY_Q"), "AWS_QUEUE_URL_NOTIFY_Q"),
                             allowed_kinds={"NOTIFICATION"}, process=lambda kind, job_id: process_one(job_id))
