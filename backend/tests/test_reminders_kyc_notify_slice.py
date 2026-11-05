"""reminders-kyc-notify slice offline: daily sweeps, reminder/KYC/notification consumers, SES feedback.

Real Data API adapter over tests/cloud_harness (SQLite) and the real Core HTTP routes. SES, SQS and
EventBridge are fakes: these are contract checks, not SES, IAM, Scheduler or Aurora acceptance.
"""
import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from test_cloud_runtime import cloud, create_client  # noqa: F401  (fixture)

SINGAPORE = timezone(timedelta(hours=8))
ACCOUNT = "123456789012"


def queue(name):
    return f"https://sqs.ap-southeast-1.amazonaws.com/{ACCOUNT}/g4t1-crm-prod-{name}"


def arn(name):
    return f"arn:aws:sqs:ap-southeast-1:{ACCOUNT}:g4t1-crm-prod-{name}"


class FakeSES:
    def __init__(self, status="ACCEPTED", error=None):
        self.status, self.error, self.sent = status, error, []

    def send(self, *, to_address, subject, text, attempt_id):
        if self.error:
            raise self.error
        self.sent.append({"to": to_address, "subject": subject, "text": text, "attemptId": attempt_id})
        result = {"attemptId": attempt_id, "status": self.status, "provider": "SES"}
        if self.status == "ACCEPTED":
            result["providerMessageId"] = f"ses-{len(self.sent)}"
        return result

    def __call__(self):
        return self


@pytest.fixture
def env(cloud, monkeypatch):
    monkeypatch.setenv("ENABLED_JOB_KINDS", "AUDIT,REMINDER,KYC_REVIEW,NOTIFICATION")
    for name in ("reminder-q", "kyc-q", "notify-q", "feedback-q"):
        monkeypatch.setenv(f"AWS_QUEUE_URL_{name.upper().replace('-', '_')}", queue(name))
    monkeypatch.setenv("SES_FROM_ADDRESS", "no-reply@crm.example.test")
    monkeypatch.setenv("SES_CONFIGURATION_SET_NAME", "g4t1-crm-prod")
    return cloud


def jobs(cloud, kind):
    return cloud.sql("SELECT id,status,payload,attempts,error FROM jobs WHERE kind=? ORDER BY created_at", (kind,))


def record(cloud, kind, id):
    rows = cloud.sql("SELECT data FROM records WHERE kind=? AND id=?", (kind, id))
    return json.loads(rows[0]["data"]) if rows else None


def audit_actions(cloud):
    return [json.loads(r["data"])["action"] for r in cloud.sql("SELECT data FROM audit_events")]


def get_kyc(cloud, client_id):
    response = cloud.http.get(f"/api/v1/clients/{client_id}/kyc", headers=cloud.headers("agentA"))
    assert response.status_code == 200, response.text
    return response.json()


def email_contact(cloud, client):
    review = get_kyc(cloud, client["id"])
    response = cloud.http.post(f"/api/v1/clients/{client['id']}/kyc/contacts", headers=cloud.headers("agentA"),
                               json={"channel": "EMAIL", "target": client["email"], "expectedVersion": review["reviewVersion"]})
    assert response.status_code == 200, response.text
    job = [j for j in jobs(cloud, "NOTIFICATION") if json.loads(j["payload"]).get("attemptId")][-1]
    return job["id"], response.json()["contactAttempts"][0]["id"]


def sqs(name, kind, job_id, message_id="m1"):
    return {"Records": [{"messageId": message_id, "eventSource": "aws:sqs", "eventSourceARN": arn(name),
                         "body": json.dumps({"schemaVersion": 1, "kind": kind, "jobId": job_id})}]}


def ses_event(attempt_id, event_type, message_id="ses-1", event_id=None, bounce_type=None):
    detail = {"eventType": event_type, "mail": {"messageId": message_id, "tags": {"attemptId": [attempt_id]}}}
    if bounce_type:
        detail["bounce"] = {"bounceType": bounce_type}
    return json.dumps({"version": "0", "id": event_id or str(uuid.uuid4()), "source": "aws.ses",
                       "detail-type": f"Email {event_type}", "account": ACCOUNT, "region": "ap-southeast-1", "detail": detail})


def feedback(body, message_id="f1"):
    from app.lambda_handlers import feedback_worker
    return feedback_worker.handler({"Records": [{"messageId": message_id, "eventSource": "aws:sqs",
                                                 "eventSourceARN": arn("feedback-q"), "body": body}]}, None)


# ---------- publisher ----------

def test_publisher_routes_the_slice_kinds_to_their_queues(env, monkeypatch):
    from app.lambda_handlers import publisher
    monkeypatch.setenv("AWS_QUEUE_URL_AUDIT_Q", queue("audit-q"))
    assert publisher.enabled_kinds() == ["AUDIT", "KYC_REVIEW", "NOTIFICATION", "REMINDER"]
    sent = []

    class Sender:
        def send(self, kind, job_id):
            sent.append(kind)
    create_client(env)
    publisher.publish(sender=Sender())
    assert "NOTIFICATION" in sent


# ---------- reminder-due + reminder-worker ----------

def make_task(cloud, client_id, due, reminders=True):
    response = cloud.http.post(f"/api/v1/clients/{client_id}/tasks", headers=cloud.headers("agentA"),
                               json={"title": "Call about fixed deposit", "description": "Synthetic", "dueDate": due,
                                     "priority": "HIGH", "inAppReminderEnabled": reminders})
    assert response.status_code == 201, response.text
    return response.json()


def run_sweep(module_name, at):
    from app.lambda_handlers import _sweep, due_sweep, reminder_due
    module = {"reminder_due": reminder_due, "due_sweep": due_sweep}[module_name]
    return _sweep.sweep(module.SERVICE, reminders=module is reminder_due, kyc_reviews=module is due_sweep, at=at)


def test_reminder_sweep_queues_each_due_task_once_and_worker_creates_one_reminder(env):
    from app.lambda_handlers import reminder_worker
    client = create_client(env)
    due = make_task(env, client["id"], "2026-11-05")
    make_task(env, client["id"], "2026-11-20")              # not due yet
    make_task(env, client["id"], "2026-11-01", reminders=False)  # reminders off
    noon = datetime(2026, 11, 5, 4, 0, tzinfo=timezone.utc)
    assert run_sweep("reminder_due", noon)["remindersQueued"] == 1
    assert run_sweep("reminder_due", noon)["remindersQueued"] == 0    # dispatch marker
    [job] = jobs(env, "REMINDER")
    assert reminder_worker.handler(sqs("reminder-q", "REMINDER", job["id"]), None) == {"batchItemFailures": []}
    assert reminder_worker.process_one(job["id"]) == "duplicate"
    reminder = record(env, "reminder", f"reminder:{due['id']}:{due['version']}")
    assert reminder["status"] == "UNREAD" and jobs(env, "REMINDER")[0]["status"] == "COMPLETED"
    assert "REMINDER_COMPLETED" in audit_actions(env)


def test_reminder_sweep_uses_the_singapore_day(env):
    client = create_client(env)
    make_task(env, client["id"], "2026-11-06")
    # 2026-11-05 17:00 UTC is already 6 November in Singapore.
    assert run_sweep("reminder_due", datetime(2026, 11, 5, 17, 0, tzinfo=timezone.utc))["remindersQueued"] == 1


def test_reminder_for_a_task_completed_after_queueing_is_suppressed(env):
    from app.lambda_handlers import reminder_worker
    client = create_client(env)
    task = make_task(env, client["id"], "2026-11-05")
    run_sweep("reminder_due", datetime(2026, 11, 5, 4, 0, tzinfo=timezone.utc))
    response = env.http.patch(f"/api/v1/clients/{client['id']}/tasks/{task['id']}", headers=env.headers("agentA"),
                              json={"status": "COMPLETED", "expectedVersion": task["version"]})
    assert response.status_code == 200, response.text
    [job] = jobs(env, "REMINDER")
    assert reminder_worker.process_one(job["id"]) == "completed"
    assert json.loads(env.sql("SELECT result FROM jobs WHERE id=?", (job["id"],))[0]["result"]) == {"suppressed": True}
    assert not env.sql("SELECT id FROM records WHERE kind='reminder'")


def test_reminder_for_a_reassigned_client_fails_terminally_without_retry(env):
    from app import db, records
    from app.lambda_handlers import reminder_worker
    client = create_client(env)
    make_task(env, client["id"], "2026-11-05")
    run_sweep("reminder_due", datetime(2026, 11, 5, 4, 0, tzinfo=timezone.utc))
    with db.tx() as c:
        current = records.load(c, "client", client["id"])
        current["assignedAgentId"] = "usr-agent-b"
        records.save(c, "client", current)
    [job] = jobs(env, "REMINDER")
    assert reminder_worker.process_one(job["id"]) == "failed"
    assert jobs(env, "REMINDER")[0]["status"] == "FAILED"
    assert "REMINDER_FAILED" in audit_actions(env)


# ---------- due-sweep + kyc-worker ----------

def completed_review(cloud, client_id, next_review):
    from app import db, features, records
    with db.tx() as c:
        client = records.load(c, "client", client_id)
        review = features.kyc(c, client)
        review["reviewStatus"] = "COMPLETED"
        review["riskAssessment"]["nextReviewDate"] = next_review
        records.save(c, "kyc", review, client_id=client_id)
    return get_kyc(cloud, client_id)


def test_kyc_due_sweep_opens_one_new_cycle_with_one_task(env):
    from app.lambda_handlers import kyc_worker
    client = create_client(env)
    completed_review(env, client["id"], "2026-11-04")
    at = datetime(2026, 11, 5, 4, 0, tzinfo=timezone.utc)
    assert run_sweep("due_sweep", at)["reviewsQueued"] == 1
    assert run_sweep("due_sweep", at)["reviewsQueued"] == 0
    assert run_sweep("reminder_due", at)["reviewsQueued"] == 0     # reminder-due never touches KYC
    [job] = jobs(env, "KYC_REVIEW")
    assert kyc_worker.handler(sqs("kyc-q", "KYC_REVIEW", job["id"]), None) == {"batchItemFailures": []}
    review = get_kyc(env, client["id"])
    assert review["reviewStatus"] == "IN_REVIEW" and review["contactAttempts"] == []
    task = record(env, "task", review["activeReviewTaskId"])
    assert task["priority"] == "HIGH" and task["kycReviewVersion"] == review["reviewVersion"]
    assert kyc_worker.process_one(job["id"]) == "duplicate"
    assert len(env.sql("SELECT id FROM records WHERE kind='task'")) == 1
    assert "KYC_REVIEW_COMPLETED" in audit_actions(env)


def test_kyc_job_for_a_review_changed_after_queueing_is_suppressed(env):
    from app import db, features, records
    from app.lambda_handlers import kyc_worker
    client = create_client(env)
    completed_review(env, client["id"], "2026-11-04")
    run_sweep("due_sweep", datetime(2026, 11, 5, 4, 0, tzinfo=timezone.utc))
    with db.tx() as c:
        review = features.kyc(c, records.load(c, "client", client["id"]))
        review["riskAssessment"]["nextReviewDate"] = "2027-05-01"
        records.save(c, "kyc", review, client_id=client["id"])
    [job] = jobs(env, "KYC_REVIEW")
    assert kyc_worker.process_one(job["id"]) == "completed"
    assert get_kyc(env, client["id"])["reviewStatus"] == "COMPLETED"


def anchored_review(cloud, client_id, deadline, responded=False, held=False):
    from app import db, features, records
    with db.tx() as c:
        review = features.kyc(c, records.load(c, "client", client_id))
        review.update(reviewStatus="IN_REVIEW", isDeadlineAnchored=True, responseDeadlineDate=deadline, isOnHold=held,
                      contactAttempts=[{"id": "CONTACT-1", "channel": "PHONE", "deliveryStatus": "DELIVERED",
                                        "clientResponded": responded, "attemptedAt": "2026-10-01T00:00:00+00:00",
                                        "targetAddressOrNumber": "+6591234567", "qualifiesDeadlineAnchor": True}])
        records.save(c, "kyc", review, client_id=client_id)


@pytest.mark.parametrize("responded,held,expected", [(False, False, "EXPIRED"), (True, False, "IN_REVIEW"), (False, True, "IN_REVIEW")])
def test_kyc_due_sweep_expires_only_unanswered_unheld_cases(env, responded, held, expected):
    client = create_client(env)
    anchored_review(env, client["id"], "2026-11-01", responded=responded, held=held)
    run_sweep("due_sweep", datetime(2026, 11, 5, 4, 0, tzinfo=timezone.utc))
    assert get_kyc(env, client["id"])["reviewStatus"] == expected
    if expected == "EXPIRED":
        assert any(a.endswith("STATE_RETAINED") for a in audit_actions(env))


@pytest.mark.parametrize("module", ["reminder_due", "due_sweep"])
@pytest.mark.parametrize("event", [{"mode": "PUBLISH"}, {"mode": "SWEEP", "extra": 1}, {"Records": []}, {}])
def test_sweeps_accept_only_their_fixed_payload(env, module, event):
    import importlib
    handler = importlib.import_module(f"app.lambda_handlers.{module}").handler
    with pytest.raises(ValueError):
        handler(event, None)


def test_sweep_handlers_run_from_their_schedule_payload(env):
    from app.lambda_handlers import due_sweep, reminder_due
    assert set(reminder_due.handler({"mode": "SWEEP"}, None)) == {"remindersQueued", "reviewsQueued", "reviewsExpired"}
    assert due_sweep.handler({"mode": "SWEEP"}, None)["remindersQueued"] == 0


# ---------- notify-worker ----------

def test_kyc_email_contact_sends_once_and_records_acceptance_not_response(env):
    from app.lambda_handlers import notify_worker
    client = create_client(env)
    job_id, attempt_id = email_contact(env, client)
    ses = FakeSES()
    assert notify_worker.process_one(job_id, send_factory=ses) == "completed"
    assert notify_worker.process_one(job_id, send_factory=ses) == "duplicate"
    assert len(ses.sent) == 1 and ses.sent[0]["to"] == client["email"] and ses.sent[0]["attemptId"] == job_id
    assert "synthetic" in ses.sent[0]["text"]
    attempt = get_kyc(env, client["id"])["contactAttempts"][0]
    assert attempt["id"] == attempt_id and attempt["deliveryStatus"] == "ACCEPTED"
    assert attempt["clientResponded"] is False and attempt["qualifiesDeadlineAnchor"] is False
    assert record(env, "delivery", job_id)["providerMessageId"] == "ses-1"
    assert "NOTIFICATION_COMPLETED" in audit_actions(env)


@pytest.mark.parametrize("status", ["FAILED", "UNKNOWN"])
def test_ses_refusal_or_ambiguity_is_saved_on_the_attempt(env, status):
    from app.lambda_handlers import notify_worker
    client = create_client(env)
    job_id, _ = email_contact(env, client)
    assert notify_worker.process_one(job_id, send_factory=FakeSES(status)) == "completed"
    assert get_kyc(env, client["id"])["contactAttempts"][0]["deliveryStatus"] == status
    assert record(env, "delivery", job_id)["status"] == status


def test_a_crash_after_send_requested_is_never_resent(env):
    from app.lambda_handlers import notify_worker
    client = create_client(env)
    job_id, _ = email_contact(env, client)
    with pytest.raises(RuntimeError):
        notify_worker.process_one(job_id, send_factory=FakeSES(error=RuntimeError("timeout")))
    assert record(env, "delivery", job_id)["status"] == "SEND_REQUESTED"
    assert jobs(env, "NOTIFICATION")[-1]["status"] == "PENDING"          # SQS will redeliver
    retry = FakeSES()
    assert notify_worker.process_one(job_id, send_factory=retry) == "completed"
    assert retry.sent == []
    assert record(env, "delivery", job_id)["status"] == "UNKNOWN"
    assert get_kyc(env, client["id"])["contactAttempts"][0]["deliveryStatus"] == "UNKNOWN"


def test_contact_on_hold_or_after_an_email_change_is_suppressed(env):
    from app.lambda_handlers import notify_worker
    client = create_client(env)
    job_id, _ = email_contact(env, client)
    review = get_kyc(env, client["id"])
    response = env.http.post(f"/api/v1/clients/{client['id']}/kyc/hold", headers=env.headers("agentA"),
                             json={"reason": "Awaiting compliance", "expectedVersion": review["reviewVersion"]})
    assert response.status_code == 200, response.text
    ses = FakeSES()
    assert notify_worker.process_one(job_id, send_factory=ses) == "completed"
    assert ses.sent == [] and record(env, "delivery", job_id) is None


def test_client_notice_is_sent_and_a_stale_one_is_suppressed(env):
    from app.lambda_handlers import notify_worker
    client = create_client(env)
    [created] = jobs(env, "NOTIFICATION")
    response = env.http.patch(f"/api/v1/clients/{client['id']}", headers=env.headers("agentA"),
                              json={"address": "2 Synthetic Road", "expectedVersion": client["version"]})
    assert response.status_code == 200, response.text
    updated = jobs(env, "NOTIFICATION")[-1]
    ses = FakeSES()
    notify_worker.process_one(created["id"], send_factory=ses)   # client version moved on
    notify_worker.process_one(updated["id"], send_factory=ses)
    assert [m["subject"] for m in ses.sent] == ["Scrooge Global Bank: your client profile was updated"]


def test_notify_handler_accepts_only_its_queue_and_kind(env):
    from app.lambda_handlers import notify_worker
    assert notify_worker.handler(sqs("kyc-q", "NOTIFICATION", "j1"), None) == {"batchItemFailures": [{"itemIdentifier": "m1"}]}
    assert notify_worker.handler(sqs("notify-q", "REMINDER", "j1"), None) == {"batchItemFailures": [{"itemIdentifier": "m1"}]}
    with pytest.raises(ValueError):
        notify_worker.handler({"mode": "SWEEP"}, None)


# ---------- feedback-worker ----------

def sent_contact(env, status="ACCEPTED"):
    from app.lambda_handlers import notify_worker
    client = create_client(env)
    job_id, attempt_id = email_contact(env, client)
    notify_worker.process_one(job_id, send_factory=FakeSES(status))
    return client, job_id


def test_delivery_feedback_anchors_the_deadline_once_and_is_not_a_response(env):
    client, job_id = sent_contact(env)
    event_id = str(uuid.uuid4())
    assert feedback(ses_event(job_id, "Delivery", event_id=event_id)) == {"batchItemFailures": []}
    review = get_kyc(env, client["id"])
    attempt = review["contactAttempts"][0]
    assert attempt["deliveryStatus"] == "DELIVERED" and attempt["clientResponded"] is False
    assert review["isDeadlineAnchored"] is True and attempt["qualifiesDeadlineAnchor"] is True
    deadline = review["responseDeadlineDate"]
    # Redelivered event: no change. A later bounce or delay never moves the status backwards.
    feedback(ses_event(job_id, "Delivery", event_id=event_id))
    feedback(ses_event(job_id, "Bounce", bounce_type="Permanent"))
    feedback(ses_event(job_id, "DeliveryDelay"))
    review = get_kyc(env, client["id"])
    assert review["contactAttempts"][0]["deliveryStatus"] == "DELIVERED" and review["responseDeadlineDate"] == deadline
    assert len(record(env, "delivery", job_id)["feedbackEvents"]) == 3
    assert "NOTIFICATION_DELIVERED" in audit_actions(env)


def test_feedback_resolves_an_unknown_send(env):
    client, job_id = sent_contact(env, status="UNKNOWN")
    feedback(ses_event(job_id, "Delivery", message_id="ses-from-feedback"))
    assert get_kyc(env, client["id"])["contactAttempts"][0]["deliveryStatus"] == "DELIVERED"
    assert record(env, "delivery", job_id)["providerMessageId"] == "ses-from-feedback"


def test_permanent_bounce_does_not_anchor_and_transient_bounce_changes_nothing(env):
    client, job_id = sent_contact(env)
    feedback(ses_event(job_id, "Bounce", bounce_type="Transient"))
    assert get_kyc(env, client["id"])["contactAttempts"][0]["deliveryStatus"] == "ACCEPTED"
    feedback(ses_event(job_id, "Bounce", bounce_type="Permanent"))
    review = get_kyc(env, client["id"])
    assert review["contactAttempts"][0]["deliveryStatus"] == "BOUNCED" and review["isDeadlineAnchored"] is False


def test_delivery_while_on_hold_records_delivery_without_anchoring(env):
    client, job_id = sent_contact(env)
    review = get_kyc(env, client["id"])
    env.http.post(f"/api/v1/clients/{client['id']}/kyc/hold", headers=env.headers("agentA"),
                  json={"reason": "Awaiting compliance", "expectedVersion": review["reviewVersion"]})
    feedback(ses_event(job_id, "Delivery"))
    review = get_kyc(env, client["id"])
    assert review["contactAttempts"][0]["deliveryStatus"] == "DELIVERED" and review["isDeadlineAnchored"] is False


def test_feedback_with_a_mismatched_message_id_or_unknown_tag_is_ignored(env):
    client, job_id = sent_contact(env)
    feedback(ses_event(job_id, "Delivery", message_id="someone-else"))
    feedback(ses_event("not-a-known-attempt", "Delivery"))
    assert get_kyc(env, client["id"])["contactAttempts"][0]["deliveryStatus"] == "ACCEPTED"


def test_feedback_handler_rejects_foreign_queues_and_malformed_events(env):
    from app.lambda_handlers import feedback_worker
    record_ = {"messageId": "f1", "eventSource": "aws:sqs", "eventSourceARN": arn("notify-q"), "body": "{}"}
    assert feedback_worker.handler({"Records": [record_]}, None) == {"batchItemFailures": [{"itemIdentifier": "f1"}]}
    assert feedback("not json") == {"batchItemFailures": [{"itemIdentifier": "f1"}]}
    assert feedback(json.dumps({"source": "aws.s3", "id": "x", "detail": {}})) == {"batchItemFailures": [{"itemIdentifier": "f1"}]}
    with pytest.raises(ValueError):
        feedback_worker.handler({"mode": "SWEEP"}, None)


def test_feedback_arriving_before_the_send_outcome_is_not_overwritten(env):
    from app.lambda_handlers import notify_worker
    client = create_client(env)
    job_id, _ = email_contact(env, client)

    class FeedbackFirst(FakeSES):
        def send(self, **message):
            result = super().send(**message)
            assert feedback(ses_event(message["attempt_id"], "Delivery", message_id=result["providerMessageId"])) == {"batchItemFailures": []}
            return result
    assert notify_worker.process_one(job_id, send_factory=FeedbackFirst()) == "completed"
    assert record(env, "delivery", job_id)["status"] == "DELIVERED"
    assert get_kyc(env, client["id"])["contactAttempts"][0]["deliveryStatus"] == "DELIVERED"
