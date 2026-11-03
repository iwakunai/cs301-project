import json
import boto3
import pytest
from botocore.exceptions import ReadTimeoutError
from botocore.stub import Stubber
from app.aws.common import CloudConfigurationError, make_client, require_sg_arn
from app.aws.messaging import SQSJobs, SESNotifications, AuditCaptureDispatch, process_sqs_batch

QUEUE = "https://sqs.ap-southeast-1.amazonaws.com/000000000000/ai-work"
ARN = "arn:aws:sqs:ap-southeast-1:000000000000:ai-work"


def sdk(service):
    return boto3.client(service, region_name="ap-southeast-1", aws_access_key_id="offline", aws_secret_access_key="offline")


def envelope(job="job-1", kind="AI"):
    return {"schemaVersion": 1, "kind": kind, "jobId": job}


def record(mid, job="job-1", kind="AI"):
    return {"messageId": mid, "eventSource": "aws:sqs", "eventSourceARN": ARN, "body": json.dumps(envelope(job, kind))}


def test_live_client_is_disabled_by_default():
    with pytest.raises(CloudConfigurationError):
        make_client("sqs")


def test_clients_use_singapore_and_no_hidden_write_retries(monkeypatch):
    monkeypatch.setenv("AWS_ADAPTERS_ENABLED", "1")
    client = make_client("sqs")
    assert client.meta.region_name == "ap-southeast-1"
    assert client.meta.config.retries["total_max_attempts"] == 1
    monkeypatch.setenv("AWS_REGION", "us-east-1")
    with pytest.raises(CloudConfigurationError):
        make_client("sqs")


def test_arn_rejects_cross_region_or_wrong_service():
    assert require_sg_arn(ARN, "sqs") == ARN
    for wrong in [ARN.replace("ap-southeast-1", "us-east-1"), ARN.replace(":sqs:", ":sns:")]:
        with pytest.raises(CloudConfigurationError):
            require_sg_arn(wrong, "sqs")


def test_queue_send_contains_only_stable_reference_and_marks_only_acceptance():
    client = sdk("sqs")
    with Stubber(client) as stub:
        stub.add_response("send_message", {"MessageId": "delivery-1"}, {
            "QueueUrl": QUEUE, "MessageBody": json.dumps(envelope(), sort_keys=True)})
        assert SQSJobs({"AI": QUEUE}, client=client).send("AI", "job-1") == {
            "status": "PUBLISHED", "messageId": "delivery-1", "jobId": "job-1"}
        stub.assert_no_pending_responses()


def test_queue_timeout_is_not_retried_or_claimed_published():
    class Timeout:
        calls = 0
        def send_message(self, **kwargs):
            self.calls += 1
            raise ReadTimeoutError(endpoint_url="https://sqs.invalid")
    client = Timeout()
    with pytest.raises(ReadTimeoutError):
        SQSJobs({"AI": QUEUE}, client=client).send("AI", "job-1")
    assert client.calls == 1


@pytest.mark.parametrize("url", [QUEUE.replace("ap-southeast-1", "us-east-1"), QUEUE + ".fifo", QUEUE + "?token=x", "http://localhost/jobs"])
def test_queue_configuration_is_server_scoped(url):
    with pytest.raises(CloudConfigurationError):
        SQSJobs({"AI": url}, client=object())


def test_partial_batch_retries_only_failed_delivery():
    handled = []
    def process(kind, job_id):
        if job_id == "bad":
            raise RuntimeError("untrusted provider detail must not appear in response")
        handled.append((kind, job_id))
    result = process_sqs_batch({"Records": [record("m-1"), record("m-2", "bad")]},
                               expected_queue_arn=ARN, allowed_kinds={"AI"}, process=process)
    assert result == {"batchItemFailures": [{"itemIdentifier": "m-2"}]}
    assert handled == [("AI", "job-1")]


def test_duplicate_jobs_are_left_for_the_durable_consumer_receipt():
    committed = set()
    def process(kind, job):
        committed.add(job)  # Stand-in for a SQL uniqueness receipt, not queue dedup.
    assert process_sqs_batch({"Records": [record("m-1"), record("m-2")]},
        expected_queue_arn=ARN, allowed_kinds={"AI"}, process=process) == {"batchItemFailures": []}
    assert committed == {"job-1"}


@pytest.mark.parametrize("mutate", [
    lambda r: r.update(eventSourceARN=ARN.replace("ai-work", "other-work")),
    lambda r: r.update(body=json.dumps({**envelope(), "rawText": "private input"})),
    lambda r: r.update(body=json.dumps(envelope(kind="AUDIT"))),
    lambda r: r.update(body=json.dumps({**envelope(), "schemaVersion": True})),
    lambda r: r.update(body="invalid json"),
])
def test_untrusted_records_never_reach_domain_callback(mutate):
    value = record("m-1"); mutate(value)
    assert process_sqs_batch({"Records": [value]}, expected_queue_arn=ARN, allowed_kinds={"AI"},
                             process=lambda *args: pytest.fail("Unexpected dispatch")) == {
                                 "batchItemFailures": [{"itemIdentifier": "m-1"}]}


def test_async_callback_is_not_acknowledged_without_execution():
    processed = []

    async def process(kind, job_id):
        processed.append(job_id)

    # Also covers synchronous wrappers that return a coroutine.
    for callback in (process, lambda kind, job_id: process(kind, job_id)):
        assert process_sqs_batch({"Records": [record("m-1")]}, expected_queue_arn=ARN,
                                 allowed_kinds={"AI"}, process=callback) == {
                                     "batchItemFailures": [{"itemIdentifier": "m-1"}]}
    assert processed == []


def test_http_envelope_cannot_choose_a_worker_or_schedule():
    with pytest.raises(ValueError):
        process_sqs_batch({"Records": [record("m-1")], "requestContext": {}},
                         expected_queue_arn=ARN, allowed_kinds={"AI"}, process=lambda *args: None)


def test_all_delivery_ids_are_validated_before_any_side_effect():
    with pytest.raises(ValueError):
        process_sqs_batch({"Records": [record("m-1"), {"body": "{}"}]}, expected_queue_arn=ARN,
                         allowed_kinds={"AI"}, process=lambda *args: pytest.fail("Unexpected dispatch"))


def sender(client):
    return SESNotifications("crm@example.test", configuration_set="delivery-events", client=client)


def send(adapter):
    return adapter.send(to_address="client@example.test", subject="Synthetic update", text="Synthetic-only notification.", attempt_id="attempt-1")


def test_ses_returns_acceptance_not_delivery_or_client_response():
    client = sdk("sesv2")
    with Stubber(client) as stub:
        stub.add_response("send_email", {"MessageId": "provider-1"}, {
            "FromEmailAddress": "crm@example.test", "Destination": {"ToAddresses": ["client@example.test"]},
            "Content": {"Simple": {"Subject": {"Data": "Synthetic update", "Charset": "UTF-8"},
                                   "Body": {"Text": {"Data": "Synthetic-only notification.", "Charset": "UTF-8"}}}},
            "EmailTags": [{"Name": "attemptId", "Value": "attempt-1"}], "ConfigurationSetName": "delivery-events"})
        assert send(sender(client)) == {"attemptId": "attempt-1", "status": "ACCEPTED", "provider": "SES", "providerMessageId": "provider-1"}
        stub.assert_no_pending_responses()


def test_ses_timeout_retains_unknown_and_performs_one_attempt():
    class Timeout:
        calls = 0
        def send_email(self, **kwargs):
            self.calls += 1
            raise ReadTimeoutError(endpoint_url="https://ses.invalid")
    client = Timeout()
    assert send(sender(client))["status"] == "UNKNOWN"
    assert client.calls == 1


@pytest.mark.parametrize("http, expected", [(400, "FAILED"), (500, "UNKNOWN")])
def test_ses_distinguishes_rejection_from_ambiguous_server_error(http, expected):
    client = sdk("sesv2")
    with Stubber(client) as stub:
        stub.add_client_error("send_email", service_error_code="MessageRejected" if http == 400 else "InternalFailure", http_status_code=http)
        assert send(sender(client))["status"] == expected
        stub.assert_no_pending_responses()


def test_audit_async_acceptance_does_not_claim_delivery():
    client = sdk("lambda")
    arn = "arn:aws:lambda:ap-southeast-1:000000000000:function:audit-capture"
    event = {"schemaVersion": 1, "eventId": "event-1", "sourceKind": "REVISION", "sourceId": "revision-1"}
    with Stubber(client) as stub:
        stub.add_response("invoke", {"StatusCode": 202}, {
            "FunctionName": arn, "InvocationType": "Event", "Payload": json.dumps(event, sort_keys=True).encode()})
        assert AuditCaptureDispatch(arn, client=client).submit(event_id="event-1", source_kind="REVISION", source_id="revision-1") == {
            "eventId": "event-1", "status": "ACCEPTED"}
        stub.assert_no_pending_responses()


def test_audit_capture_outage_reports_gap_without_business_rollback():
    class Timeout:
        def invoke(self, **kwargs):
            raise ReadTimeoutError(endpoint_url="https://lambda.invalid")
    arn = "arn:aws:lambda:ap-southeast-1:000000000000:function:audit-capture"
    assert AuditCaptureDispatch(arn, client=Timeout()).submit(event_id="event-1", source_kind="REVISION", source_id="revision-1")["status"] == "UNKNOWN"


def test_aws_opt_in_does_not_bypass_cloud_runtime_guard():
    import os
    import subprocess
    import sys
    env = {**os.environ, "APP_ENV": "aws", "AWS_ADAPTERS_ENABLED": "1"}
    result = subprocess.run([sys.executable, "-c", "import app.main"], env=env, capture_output=True, text=True)
    assert result.returncode != 0
    # app.runtime refuses: no Aurora/Cognito configuration, and the repo's fixture credentials exist.
    assert "Cloud startup refused" in result.stderr and "fixture seed files" in result.stderr
