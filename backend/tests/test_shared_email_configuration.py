"""Shared intake visibility and KYC reply routing with no provider access."""
import pytest
from botocore.stub import Stubber
from app.capabilities import email_intake_policy
from app.aws.messaging import SESNotifications
from test_aws_messaging import sdk
from test_cloud_runtime import cloud
from test_reminders_kyc_notify_slice import env, create_client, email_contact, get_kyc


@pytest.mark.parametrize("setting", [None, "", "0", "true", "unknown"])
def test_unpublished_intake_has_no_address(monkeypatch, setting):
    if setting is None:
        monkeypatch.delenv("EMAIL_INTAKE_AVAILABLE", raising=False)
    else:
        monkeypatch.setenv("EMAIL_INTAKE_AVAILABLE", setting)
    monkeypatch.setenv("EMAIL_INTAKE_ADDRESS", "crm@inbox.example.test")
    assert email_intake_policy({"role": "AGENT"}) == {"enabled": False}


@pytest.mark.parametrize("address", ["", "crm", "crm@example.test\r\nBcc: other@example.test", "a b@example.test", "crm@bad..test", "x" * 255])
def test_invalid_intake_configuration_fails_closed(monkeypatch, address):
    monkeypatch.setenv("EMAIL_INTAKE_AVAILABLE", "1")
    monkeypatch.setenv("EMAIL_INTAKE_ADDRESS", address)
    assert email_intake_policy({"role": "AGENT"}) == {"enabled": False}


@pytest.mark.parametrize("role", ["ADMIN", "ROOT", None])
def test_intake_guidance_does_not_expand_role_access(monkeypatch, role):
    monkeypatch.setenv("EMAIL_INTAKE_AVAILABLE", "1")
    monkeypatch.setenv("EMAIL_INTAKE_ADDRESS", "crm@inbox.example.test")
    assert email_intake_policy({"role": role}) == {"enabled": False}


def test_agent_receives_exact_operator_published_address(monkeypatch):
    monkeypatch.setenv("EMAIL_INTAKE_AVAILABLE", "1")
    monkeypatch.setenv("EMAIL_INTAKE_ADDRESS", "crm@inbox.example.test")
    assert email_intake_policy({"role": "AGENT"}) == {"enabled": True, "address": "crm@inbox.example.test"}


def test_ses_reply_to_is_an_explicit_optional_send_field():
    client = sdk("sesv2")
    adapter = SESNotifications("no-reply@example.test", configuration_set="feedback", client=client)
    with Stubber(client) as stub:
        stub.add_response("send_email", {"MessageId": "message-1"}, {
            "FromEmailAddress": "no-reply@example.test", "Destination": {"ToAddresses": ["client@example.test"]},
            "Content": {"Simple": {"Subject": {"Data": "Review", "Charset": "UTF-8"},
                                   "Body": {"Text": {"Data": "Review details", "Charset": "UTF-8"}}}},
            "EmailTags": [{"Name": "attemptId", "Value": "attempt-1"}], "ConfigurationSetName": "feedback",
            "ReplyToAddresses": ["crm@inbox.example.test"]})
        outcome = adapter.send(to_address="client@example.test", subject="Review", text="Review details", attempt_id="attempt-1",
                               reply_to_address="crm@inbox.example.test")
        assert outcome["status"] == "ACCEPTED"
        stub.assert_no_pending_responses()


def test_invalid_reply_to_never_calls_ses():
    class Never:
        def send_email(self, **kwargs):
            pytest.fail("Invalid configuration must not send email")
    adapter = SESNotifications("no-reply@example.test", configuration_set="feedback", client=Never())
    with pytest.raises(ValueError):
        adapter.send(to_address="client@example.test", subject="Review", text="Review details", attempt_id="attempt-1",
                     reply_to_address="crm@example.test\r\nBcc:other@example.test")


def test_only_kyc_contact_advertises_reply_address(monkeypatch):
    from app.lambda_handlers import notify_worker
    monkeypatch.setenv("SES_REPLY_TO_ADDRESS", "crm@inbox.example.test")
    job = {"payload": {"attemptId": "attempt-1"}}
    assert notify_worker._reply_to(job) == "crm@inbox.example.test"
    assert "crm@inbox.example.test" in notify_worker._message(job)[1]
    assert "reply to this message" in notify_worker._message(job)[1]
    for purpose in ("CLIENT_DELETED", "CLIENT_CREATED", "CLIENT_UPDATED"):
        other = {"payload": {"purpose": purpose}}
        assert notify_worker._reply_to(other) is None
        assert "crm@inbox.example.test" not in notify_worker._message(other)[1]
    assert notify_worker._reply_to({"payload": {"purpose": "CLIENT_DELETED", "attemptId": "invalid"}}) is None
    monkeypatch.delenv("SES_REPLY_TO_ADDRESS")
    assert notify_worker._reply_to(job) is None
    assert "reply" not in notify_worker._message(job)[1].lower()


def test_configured_kyc_worker_sends_reply_to_once_without_recording_response(env, monkeypatch):
    from app.lambda_handlers import notify_worker
    monkeypatch.setenv("SES_REPLY_TO_ADDRESS", "crm@inbox.example.test")
    client = create_client(env)
    job_id, _ = email_contact(env, client)
    class Sender:
        def __init__(self): self.calls = []
        def __call__(self): return self
        def send(self, **message):
            self.calls.append(message)
            return {"status": "ACCEPTED", "providerMessageId": "message-reply-1"}
    sender = Sender()
    assert notify_worker.process_one(job_id, send_factory=sender) == "completed"
    assert notify_worker.process_one(job_id, send_factory=sender) == "duplicate"
    assert len(sender.calls) == 1
    assert sender.calls[0]["reply_to_address"] == "crm@inbox.example.test"
    assert "crm@inbox.example.test" in sender.calls[0]["text"]
    attempt = get_kyc(env, client["id"])["contactAttempts"][0]
    assert attempt["clientResponded"] is False
    assert attempt["qualifiesDeadlineAnchor"] is False
