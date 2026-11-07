"""Channels slice offline (diagram F4.1): email-adapter over SES-received MIME, wa-adapter webhook.

Real Data API adapter over tests/cloud_harness (SQLite). S3 (B05 reads, B08/B06 writes), SQS
and Secrets Manager are fakes; these are contract checks, not SES receipt, verdict-header,
S3 event, API Gateway raw-body, IAM or Aurora acceptance.
"""
import base64
import hashlib
import hmac
import json
import time

import pytest

from test_cloud_runtime import cloud, create_client  # noqa: F401  (fixture)

QUEUE_URL = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-mime-q"
QUEUE_ARN = "arn:aws:sqs:ap-southeast-1:123456789012:g4t1-crm-prod-mime-q"
BUCKET = "g4t1-crm-prod-mime"
SENDER = "amelia.demo@itsag1t7.com"
PHONE = "+6591112222"
SECRET = "s" * 40
PDF = b"%PDF-1.4\n% synthetic statement\n"
WAV = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 24

SES_PASS = ("X-SES-Spam-Verdict: PASS\r\nX-SES-Virus-Verdict: PASS\r\n"
            "Authentication-Results: amazonses.com; spf=pass (spfCheck: domain of amazonses.com) "
            "smtp.mailfrom=0100abc@amazonses.com; dkim=pass header.i=@itsag1t7.com; "
            "dkim=pass header.i=@amazonses.com; dmarc=none header.from=itsag1t7.com;\r\n")


# ---------- fakes ----------

class FakeMail:
    def __init__(self):
        self.objects, self.reads = {}, 0

    def put(self, key, data, version="v1"):
        self.objects[(key, version)] = data
        return {"bucket": BUCKET, "key": key, "versionId": version, "size": len(data)}

    def read(self, key, version_id, *, max_bytes):
        self.reads += 1
        return self.objects[(key, version_id)]


class FakeObjects:
    """S3PrivateObjects.write_once subset: conditional create keeps the first version."""

    def __init__(self, bucket, prefix):
        self.bucket, self.prefix, self.objects, self.fail_next = bucket, prefix, {}, None

    def write_once(self, key, data, *, mime_type):
        if self.fail_next:
            error, self.fail_next = self.fail_next, None
            raise error
        digest = hashlib.sha256(data).hexdigest()
        if key not in self.objects:
            self.objects[key] = (f"ver-{len(self.objects) + 1}", digest)
        assert self.objects[key][1] == digest
        return {"key": self.prefix + key, "versionId": self.objects[key][0], "sha256": digest, "size": len(data), "mimeType": mime_type}


@pytest.fixture
def channels_env(cloud, monkeypatch):
    monkeypatch.setenv("AWS_QUEUE_URL_MIME_Q", QUEUE_URL)
    monkeypatch.setenv("AWS_BUCKET_MIME", BUCKET)
    from app import document_cloud
    from app.aws.storage import S3PrivateObjects
    from test_transcribe_slice import KMS
    from types import SimpleNamespace
    viewer = S3PrivateObjects("g4t1-crm-prod-evidence", "originals/", KMS,
        client=SimpleNamespace(generate_presigned_url=lambda *a, **kw: "https://synthetic.invalid/original"))
    monkeypatch.setattr(document_cloud, "document_store", lambda: viewer)
    client = create_client(cloud, email=SENDER, phone=PHONE)
    return cloud, client, FakeMail(), FakeObjects("g4t1-crm-prod-evidence", "originals/"), FakeObjects("g4t1-crm-prod-audio", "audio/")


def mime(*, sender=SENDER, message_id="<m1@itsag1t7.com>", verdicts=SES_PASS, body="Meeting follow-up: please call me.",
         attachments=(), received="Received: from a.amazonses.com by inbound-smtp\r\n", extra=""):
    head = (f"{received}{verdicts}{extra}From: Amelia <{sender}>\r\nTo: crm@inbox.itsag1t7.com\r\n"
            f"Subject: Follow-up\r\nMessage-ID: {message_id}\r\nMIME-Version: 1.0\r\n")
    if not attachments:
        return (head + "Content-Type: text/plain; charset=utf-8\r\n\r\n" + body + "\r\n").encode()
    parts = [f"--b\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n{body}\r\n"]
    for name, ctype, data, doc_type in attachments:
        typed = f"X-Document-Type: {doc_type}\r\n" if doc_type else ""
        parts.append(f"--b\r\nContent-Type: {ctype}\r\nContent-Disposition: attachment; filename=\"{name}\"\r\n{typed}"
                     f"Content-Transfer-Encoding: base64\r\n\r\n{base64.b64encode(data).decode()}\r\n")
    return (head + "Content-Type: multipart/mixed; boundary=\"b\"\r\n\r\n" + "".join(parts) + "--b--\r\n").encode()


def deliver(env, raw, key="raw/abc123", version="v1"):
    from app.lambda_handlers import email_adapter
    cloud, client, mail, documents, audio = env
    ref = mail.put(key, raw, version)
    return email_adapter.ingest(ref, store_factory=lambda: mail, attachments_factory=lambda: (documents, audio))


def sqs_event(*refs, arn=QUEUE_ARN):
    return {"Records": [{"messageId": f"m{i}", "eventSource": "aws:sqs", "eventSourceARN": arn,
                         "body": json.dumps({"Records": [{"eventSource": "aws:s3", "eventName": "ObjectCreated:Put",
                                                          "s3": {"bucket": {"name": r.get("bucket", BUCKET)},
                                                                 "object": {"key": r["key"], "versionId": r["versionId"], "size": r["size"]}}}]})}
                        for i, r in enumerate(refs)]}


def sources(cloud, client_id):
    return [json.loads(r["data"]) for r in cloud.sql("SELECT data FROM records WHERE kind='source' AND client_id=?", (client_id,))]


def audit_events(cloud, action):
    return [json.loads(r["data"]) for r in cloud.sql("SELECT data FROM audit_events")
            if json.loads(r["data"])["action"] == action]


# ---------- email-adapter: accept, dedupe ----------

def test_aligned_dkim_without_dmarc_policy_is_accepted(channels_env):
    cloud, client = channels_env[:2]
    assert deliver(channels_env, mime()) == "ingested"
    [src] = sources(cloud, client["id"])
    assert src["channel"] == "EMAIL" and src["intakeAdapter"] == "SES_EMAIL_ADAPTER"
    assert src["sourceMetadata"]["sender"] == SENDER and src["sourceMetadata"]["rawObject"] == {"key": "raw/abc123", "versionId": "v1"}
    assert src["rawContent"].startswith("Meeting follow-up")
    assert audit_events(cloud, "EMAIL_SOURCE_INGESTED")


def test_redelivery_and_smtp_retry_are_duplicates(channels_env):
    cloud, client = channels_env[:2]
    assert deliver(channels_env, mime()) == "ingested"
    assert deliver(channels_env, mime()) == "duplicate"
    retry = mime(received="Received: from b.amazonses.com by inbound-smtp-2\r\n",
                 verdicts=SES_PASS.replace("smtp.mailfrom=0100abc", "smtp.mailfrom=0100xyz"))
    assert deliver(channels_env, retry, key="raw/def456") == "duplicate"
    assert len(sources(cloud, client["id"])) == 1


def test_same_message_id_with_different_content_is_refused(channels_env):
    deliver(channels_env, mime())
    assert deliver(channels_env, mime(body="Different body"), key="raw/other") == "refused:MESSAGE_REPLAY_CONFLICT"


# ---------- email-adapter: sender trust ----------

@pytest.mark.parametrize("verdicts,code", [
    (SES_PASS.replace("X-SES-Spam-Verdict: PASS", "X-SES-Spam-Verdict: FAIL"), "SPAM"),
    (SES_PASS.replace("X-SES-Virus-Verdict: PASS", "X-SES-Virus-Verdict: FAIL"), "VIRUS"),
    (SES_PASS.replace("dkim=pass header.i=@itsag1t7.com", "dkim=fail header.i=@itsag1t7.com"), "SENDER_UNAUTHENTICATED"),
    (SES_PASS.replace("Authentication-Results: amazonses.com", "Authentication-Results: mx.attacker.test"), "VERDICT_MISSING"),
    ("", "VERDICT_MISSING"),
])
def test_verdict_failures_are_refused(channels_env, verdicts, code):
    assert deliver(channels_env, mime(verdicts=verdicts)) == "refused:" + code
    assert not sources(channels_env[0], channels_env[1]["id"])


def test_forged_verdicts_below_the_ses_headers_are_ignored(channels_env):
    real_fail = SES_PASS.replace("X-SES-Spam-Verdict: PASS", "X-SES-Spam-Verdict: FAIL")
    assert deliver(channels_env, mime(verdicts=real_fail, extra="X-SES-Spam-Verdict: PASS\r\n")) == "refused:SPAM"
    forged_auth = "Authentication-Results: amazonses.com; dmarc=pass header.from=itsag1t7.com\r\n"
    unaligned = SES_PASS.replace("dkim=pass header.i=@itsag1t7.com", "dkim=fail")
    assert deliver(channels_env, mime(verdicts=unaligned, extra=forged_auth), key="raw/b") == "refused:SENDER_UNAUTHENTICATED"
    # Limit: with no SES header at all, a sender-written copy would be topmost. The receipt rule
    # always scans (tofu test), so SES always prepends both verdict headers; see D-CH2.


def test_dkim_for_an_unrelated_domain_is_not_aligned(channels_env):
    other = SES_PASS.replace("dkim=pass header.i=@itsag1t7.com", "dkim=pass header.i=@attacker.test")
    assert deliver(channels_env, mime(verdicts=other)) == "refused:SENDER_UNAUTHENTICATED"


def test_dmarc_pass_accepts_an_external_sender(channels_env):
    cloud = channels_env[0]
    gmail = create_client(cloud, email="ben.demo@gmail.test", phone="+6593334444")
    verdicts = ("X-SES-Spam-Verdict: PASS\r\nX-SES-Virus-Verdict: PASS\r\n"
                "Authentication-Results: amazonses.com; spf=pass; dkim=pass header.i=@gmail.test; dmarc=pass header.from=gmail.test;\r\n")
    assert deliver(channels_env, mime(sender="ben.demo@gmail.test", verdicts=verdicts)) == "ingested"
    assert sources(cloud, gmail["id"])


@pytest.mark.parametrize("sender_header,code", [
    ("From: a@itsag1t7.com, b@itsag1t7.com\r\n", "SENDER_INVALID"),
    ("Sender: relay@attacker.test\r\n", "SENDER_INVALID"),
])
def test_ambiguous_senders_are_refused(channels_env, sender_header, code):
    raw = mime(extra=sender_header)
    if sender_header.startswith("From:"):
        raw = raw.replace(f"From: Amelia <{SENDER}>\r\n".encode(), b"")
    assert deliver(channels_env, raw) == "refused:" + code


def test_unbound_sender_is_refused_and_audited_without_the_address(channels_env):
    cloud = channels_env[0]
    assert deliver(channels_env, mime(sender="stranger@itsag1t7.com")) == "refused:CHANNEL_IDENTITY_MISMATCH"
    [event] = audit_events(cloud, "EMAIL_REFUSED")
    assert event["outcome"] == "DENIED" and event["reasonCode"] == "CHANNEL_IDENTITY_MISMATCH"
    assert event["entityId"] == "raw/abc123?versionId=v1"
    assert "stranger" not in json.dumps(event)
    # Redelivery records the refusal once (stable event ID per object version).
    deliver(channels_env, mime(sender="stranger@itsag1t7.com"))
    assert len(audit_events(cloud, "EMAIL_REFUSED")) == 1


def test_disabled_owner_refuses(channels_env):
    cloud, client = channels_env[:2]
    with_owner_status(cloud, "usr-agent-a", "DISABLED")
    assert deliver(channels_env, mime()) == "refused:CHANNEL_CLIENT_UNAVAILABLE"


def with_owner_status(cloud, user_id, status):
    from app import db, records
    with db.tx() as c:
        user = records.load(c, "user", user_id)
        user["status"] = status
        records.save(c, "user", user, expected=user["version"])


def test_message_without_message_id_or_plain_text_is_refused(channels_env):
    assert deliver(channels_env, mime().replace(b"Message-ID: <m1@itsag1t7.com>\r\n", b"")) == "refused:MESSAGE_ID_REQUIRED"
    html = mime().replace(b"text/plain", b"text/html")
    assert deliver(channels_env, html, key="raw/h") == "refused:PLAIN_TEXT_REQUIRED"


# ---------- email-adapter: attachments (D-CH1) ----------

def test_typed_document_and_audio_are_bound_to_exact_versions(channels_env):
    cloud, client, _, documents, audio = channels_env
    raw = mime(attachments=[("statement.pdf", "application/pdf", PDF, "BANK_STATEMENT"), ("note.wav", "audio/wav", WAV, None)])
    assert deliver(channels_env, raw) == "ingested"
    [src] = [s for s in sources(cloud, client["id"]) if s["channel"] == "EMAIL"]
    assert len(src["attachmentIds"]) == 2 and "attachmentRefusals" not in src
    doc_id, audio_id = src["attachmentIds"]
    [upload] = cloud.sql("SELECT * FROM uploads WHERE id=?", (doc_id,))
    assert upload["accepted_path"] == f"s3://{documents.bucket}/originals/{doc_id}?versionId=ver-1"
    assert upload["digest"] == hashlib.sha256(PDF).hexdigest()
    [evidence] = [json.loads(r["data"]) for r in cloud.sql("SELECT data FROM records WHERE kind='evidence' AND id=?", (doc_id,))]
    assert evidence["uploadStatus"] == "UPLOADED" and evidence["acceptedVersion"] == "ver-1" and evidence["s3Key"] == f"originals/{doc_id}"
    assert evidence["documentType"] == "UNCLASSIFIED" and evidence["attachmentStatus"] == "STORED_AWAITING_PROCESSING"
    assert evidence["channelSourceId"] == src["id"]
    assert audio.objects and list(audio.objects) == [audio_id]
    # Real-mail document headers are untrusted: Agent classification is mandatory.
    jobs = {r["kind"]: r["status"] for r in cloud.sql("SELECT kind,status FROM jobs WHERE client_id=? AND kind IN ('DOCUMENT','AUDIO')", (client["id"],))}
    assert jobs == {"DOCUMENT": "WAITING_CLASSIFICATION", "AUDIO": "PENDING"}
    from app.lambda_handlers import publisher
    assert all(r["kind"] == "AUDIT" for r in publisher.claim(["AUDIT"], int(time.time())))
    pending = cloud.sql("SELECT o.status FROM outbox o JOIN jobs j ON j.id=o.job_id WHERE j.kind IN ('DOCUMENT','AUDIO')")
    assert sorted(r["status"] for r in pending) == ["HELD", "PENDING"]


def test_untyped_document_is_unclassified_and_held(channels_env):
    cloud, client = channels_env[:2]
    assert deliver(channels_env, mime(attachments=[("scan.pdf", "application/pdf", PDF, None)])) == "ingested"
    [src] = sources(cloud, client["id"])
    [evidence] = [json.loads(r["data"]) for r in cloud.sql("SELECT data FROM records WHERE kind='evidence' AND id=?", (src["attachmentIds"][0],))]
    assert evidence["documentType"] == "UNCLASSIFIED"
    [job] = cloud.sql("SELECT j.status AS job, o.status AS outbox FROM jobs j JOIN outbox o ON o.job_id=j.id WHERE j.id=?", (evidence["jobId"],))
    assert job == {"job": "WAITING_CLASSIFICATION", "outbox": "HELD"}


def test_unknown_document_type_header_is_unclassified_not_refused(channels_env):
    cloud, client = channels_env[:2]
    assert deliver(channels_env, mime(attachments=[("x.pdf", "application/pdf", PDF, "MADE_UP")])) == "ingested"
    [src] = sources(cloud, client["id"])
    [evidence] = [json.loads(r["data"]) for r in cloud.sql("SELECT data FROM records WHERE kind='evidence' AND id=?", (src["attachmentIds"][0],))]
    assert evidence["documentType"] == "UNCLASSIFIED"


def test_unsupported_attachment_is_refused_but_the_message_is_kept(channels_env):
    cloud, client, _, documents, _ = channels_env
    raw = mime(attachments=[("notes.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", b"PK\x03\x04", None),
                            ("fake.pdf", "application/pdf", b"not a pdf", "BANK_STATEMENT")])
    assert deliver(channels_env, raw) == "ingested"
    [src] = sources(cloud, client["id"])
    assert src["attachmentIds"] == [] and not documents.objects
    assert src["attachmentRefusals"] == [{"fileName": "notes.docx", "code": "UNSUPPORTED_FORMAT"},
                                         {"fileName": "fake.pdf", "code": "INVALID_BYTES"}]
    assert not cloud.sql("SELECT id FROM uploads")


def test_closed_review_cycle_refuses_only_the_document(channels_env):
    cloud, client = channels_env[:2]
    from app import db, records
    with db.tx() as c:
        records.save(c, "onboarding", {"id": client["id"], "clientId": client["id"], "status": "APPROVED", "version": 1}, client_id=client["id"])
    raw = mime(attachments=[("statement.pdf", "application/pdf", PDF, "BANK_STATEMENT"), ("note.wav", "audio/wav", WAV, None)])
    assert deliver(channels_env, raw) == "ingested"
    [src] = [s for s in sources(cloud, client["id"]) if s["channel"] == "EMAIL"]
    assert src["attachmentRefusals"] == [{"fileName": "statement.pdf", "code": "REVIEW_CLOSED"}]
    assert len(src["attachmentIds"]) == 1


def test_transient_s3_failure_retries_with_the_same_evidence_ids(channels_env):
    cloud, client, _, documents, _ = channels_env
    raw = mime(attachments=[("statement.pdf", "application/pdf", PDF, "BANK_STATEMENT")])
    documents.fail_next = TimeoutError("S3 timed out")
    with pytest.raises(TimeoutError):
        deliver(channels_env, raw)
    assert not sources(cloud, client["id"]) and not cloud.sql("SELECT id FROM uploads")
    assert deliver(channels_env, raw) == "ingested"
    [src] = sources(cloud, client["id"])
    assert list(documents.objects) == src["attachmentIds"]


def test_attachment_total_over_the_bound_refuses_the_message(channels_env, monkeypatch):
    from app.lambda_handlers import email_adapter
    monkeypatch.setattr(email_adapter, "ATTACHMENT_BYTES", 16)
    raw = mime(attachments=[("statement.pdf", "application/pdf", PDF, "BANK_STATEMENT")])
    assert deliver(channels_env, raw) == "refused:CHANNEL_ATTACHMENT_LIMIT"


# ---------- email-adapter: queue envelope ----------

def test_batch_accepts_only_its_queue_bucket_and_prefix(channels_env, monkeypatch):
    from app.lambda_handlers import email_adapter
    seen = []
    monkeypatch.setattr(email_adapter, "ingest", lambda ref: seen.append(ref) or "ingested")
    good = {"key": "raw/a%2Bb", "versionId": "v1", "size": 10}
    result = email_adapter.process_batch(sqs_event(good, {**good, "key": "other/x"}, {**good, "bucket": "someone-else"}),
                                         expected_queue_arn=QUEUE_ARN, bucket=BUCKET, ingest_one=email_adapter.ingest)
    assert result == {"batchItemFailures": [{"itemIdentifier": "m1"}, {"itemIdentifier": "m2"}]}
    assert [r["key"] for r in seen] == ["raw/a+b"]
    foreign = email_adapter.process_batch(sqs_event(good, arn=QUEUE_ARN.replace("mime-q", "doc-q")),
                                          expected_queue_arn=QUEUE_ARN, bucket=BUCKET, ingest_one=email_adapter.ingest)
    assert foreign == {"batchItemFailures": [{"itemIdentifier": "m0"}]}


def test_s3_test_event_and_ses_setup_object_are_acknowledged(channels_env):
    from app.lambda_handlers import email_adapter
    test_event = {"Records": [{"messageId": "t1", "eventSource": "aws:sqs", "eventSourceARN": QUEUE_ARN,
                               "body": json.dumps({"Service": "Amazon S3", "Event": "s3:TestEvent", "Bucket": BUCKET})}]}
    assert email_adapter.process_batch(test_event, expected_queue_arn=QUEUE_ARN, bucket=BUCKET) == {"batchItemFailures": []}
    assert deliver(channels_env, b"setup", key="raw/AMAZON_SES_SETUP_NOTIFICATION") == "ignored"


def test_oversized_object_is_refused_before_reading(channels_env):
    from app.lambda_handlers import email_adapter
    mail = channels_env[2]
    ref = {"bucket": BUCKET, "key": "raw/big", "versionId": "v1", "size": email_adapter.MAX_MIME_BYTES + 1}
    assert email_adapter.ingest(ref, store_factory=lambda: mail) == "refused:MESSAGE_TOO_LARGE"
    assert mail.reads == 0


# ---------- classification (UNCLASSIFIED -> category) ----------

def test_agent_classifies_and_releases_the_held_job(channels_env):
    cloud, client = channels_env[:2]
    deliver(channels_env, mime(attachments=[("scan.pdf", "application/pdf", PDF, None)]))
    review = cloud.http.get(f"/api/v1/clients/{client['id']}/onboarding", headers=cloud.headers("agentA")).json()
    [item] = review["unclassifiedEvidence"]
    url = f"/api/v1/clients/{client['id']}/evidence/{item['evidenceId']}/document-type"
    body = {"documentType": "PASSPORT", "expectedVersion": item["version"]}
    assert cloud.http.put(url, json=body, headers=cloud.headers("admin")).status_code == 403
    assert cloud.http.put(url, json=body, headers=cloud.headers("agentB")).status_code in {403, 404}
    assert cloud.http.put(url, json={**body, "documentType": "UNCLASSIFIED"}, headers=cloud.headers("agentA")).status_code == 422
    assert cloud.http.put(url, json={**body, "expectedVersion": 99}, headers=cloud.headers("agentA")).status_code == 409
    response = cloud.http.put(url, json=body, headers=cloud.headers("agentA"))
    assert response.status_code == 200 and response.json()["documentType"] == "PASSPORT"
    [job] = cloud.sql("SELECT j.status AS job, o.status AS outbox FROM jobs j JOIN outbox o ON o.job_id=j.id WHERE j.kind='DOCUMENT'")
    assert job == {"job": "PENDING", "outbox": "PENDING"}
    assert cloud.http.put(url, json={**body, "expectedVersion": response.json()["version"]},
                          headers=cloud.headers("agentA")).json()["detail"]["code"] == "ALREADY_CLASSIFIED"
    review = cloud.http.get(f"/api/v1/clients/{client['id']}/onboarding", headers=cloud.headers("agentA")).json()
    assert review["unclassifiedEvidence"] == []
    access = cloud.http.get(f"/api/v1/evidence/{item['evidenceId']}/access", headers=cloud.headers("agentA"))
    assert access.status_code == 200 and access.json()["accessUrl"] == "https://synthetic.invalid/original"
    assert audit_events(cloud, "EVIDENCE_CLASSIFIED")


# ---------- wa-adapter ----------

def wa_event(body, *, stamp=None, secret=SECRET, signature=None, b64=False, path="/api/v1/channels/whatsapp"):
    raw = json.dumps(body).encode() if isinstance(body, dict) else body
    stamp = str(int(time.time())) if stamp is None else stamp
    sig = signature or hmac.new(secret.encode(), stamp.encode() + b"." + raw, hashlib.sha256).hexdigest()
    return {"resource": path, "path": path, "httpMethod": "POST", "isBase64Encoded": b64,
            "headers": {"Content-Type": "application/json", "X-Channel-Timestamp": stamp, "X-Channel-Signature": sig},
            "body": base64.b64encode(raw).decode() if b64 else raw.decode(), "requestContext": {"stage": "live"}}


def wa(env, event, secret=SECRET):
    from app.lambda_handlers import wa_adapter
    response = wa_adapter.handle(event, key_source=lambda: secret)
    return response["statusCode"], json.loads(response["body"])


def message(client, **changes):
    return {"clientId": client["id"], "messageId": "wa-1", "sender": "+65 9111 2222", "text": "Can we meet Friday?", **changes}


def test_signed_message_is_ingested_once(channels_env):
    cloud, client = channels_env[:2]
    status, body = wa(channels_env, wa_event(message(client)))
    assert status == 201 and body["channel"] == "WHATSAPP_MESSAGE"
    again = wa(channels_env, wa_event(message(client)))
    assert again == (201, body)
    assert wa(channels_env, wa_event(message(client), b64=True))[0] == 201
    assert len(sources(cloud, client["id"])) == 1
    assert audit_events(cloud, "CHANNEL_SOURCE_INGESTED")


def test_replay_with_different_bytes_conflicts(channels_env):
    client = channels_env[1]
    wa(channels_env, wa_event(message(client)))
    status, body = wa(channels_env, wa_event(message(client, text="Changed")))
    assert status == 409 and body["detail"]["code"] == "MESSAGE_REPLAY_CONFLICT"


@pytest.mark.parametrize("change,status,code", [
    ({"signature": "0" * 64}, 401, "INVALID_CHANNEL_SIGNATURE"),
    ({"stamp": str(int(time.time()) - 301)}, 401, "STALE_CHANNEL_SIGNATURE"),
    ({"stamp": "soon"}, 401, "STALE_CHANNEL_SIGNATURE"),
    ({"secret": "another-secret-of-at-least-thirty-two-chars"}, 401, "INVALID_CHANNEL_SIGNATURE"),
])
def test_signature_and_timestamp_are_checked(channels_env, change, status, code):
    result = wa(channels_env, wa_event(message(channels_env[1]), **change))
    assert result[0] == status and result[1]["detail"]["code"] == code


def test_binding_owner_schema_and_media(channels_env):
    cloud, client = channels_env[:2]
    other = create_client(cloud, email="other@example.test", phone="+6595556666")
    assert wa(channels_env, wa_event(message(other)))[1]["detail"]["code"] == "CHANNEL_IDENTITY_MISMATCH"
    assert wa(channels_env, wa_event({"clientId": client["id"]}))[1]["detail"]["code"] == "INVALID_CHANNEL_PAYLOAD"
    media = message(client, messageId="wa-2", attachments=[{"fileName": "id.pdf", "mimeType": "application/pdf",
                                                            "documentType": "PASSPORT", "dataBase64": base64.b64encode(PDF).decode()}])
    assert wa(channels_env, wa_event(media)) == (422, {"detail": {"code": "CHANNEL_MEDIA_UNSUPPORTED",
                                                                  "message": "This channel accepts text only; send documents by email or direct upload."}})
    with_owner_status(cloud, "usr-agent-a", "DISABLED")
    assert wa(channels_env, wa_event(message(client, messageId="wa-3")))[1]["detail"]["code"] == "CHANNEL_CLIENT_UNAVAILABLE"
    assert not sources(cloud, client["id"])


def test_unconfigured_key_wrong_route_and_size(channels_env):
    client = channels_env[1]
    assert wa(channels_env, wa_event(message(client)), secret="")[0] == 503
    assert wa(channels_env, wa_event(message(client), path="/api/v1/channels/other"))[0] == 404
    huge = wa_event(message(client, text="x" * 100))
    huge["body"] = "x" * (3 * 1024 * 1024)
    assert wa(channels_env, huge)[0] == 413


def test_signing_key_is_cached_and_an_empty_container_is_unconfigured(monkeypatch):
    from app.lambda_handlers import wa_adapter

    class NotFound(Exception):
        response = {"Error": {"Code": "ResourceNotFoundException"}}

    class Secrets:
        def __init__(self, value=None):
            self.value, self.calls = value, 0

        def get_secret_value(self, SecretId):
            self.calls += 1
            if self.value is None:
                raise NotFound()
            return {"SecretString": self.value}

    monkeypatch.setenv("CHANNEL_SIGNING_SECRET_NAME", "g4t1-crm-prod/channel-signing")
    monkeypatch.setattr(wa_adapter, "_secret", {"value": None, "until": 0})
    assert wa_adapter.signing_key(Secrets(), now=0) == ""
    client = Secrets(SECRET)
    assert wa_adapter.signing_key(client, now=1) == SECRET and wa_adapter.signing_key(client, now=200) == SECRET
    assert client.calls == 1 and wa_adapter.signing_key(client, now=400) == SECRET and client.calls == 2


def test_signing_key_uses_a_permitted_secrets_manager_client(monkeypatch):
    """Regression (5 Nov 2026 rollout): the default client went through make_client, whose service
    allowlist lacked secretsmanager, so every live request answered 503 CHANNEL_NOT_CONFIGURED."""
    import boto3
    from app.lambda_handlers import wa_adapter

    made = []

    class Secrets:
        def get_secret_value(self, SecretId):
            return {"SecretString": SECRET}

    monkeypatch.setenv("AWS_ADAPTERS_ENABLED", "1")
    monkeypatch.setenv("CHANNEL_SIGNING_SECRET_NAME", "g4t1-crm-prod/channel-signing")
    monkeypatch.setattr(boto3, "client", lambda service, **kw: made.append((service, kw["region_name"])) or Secrets())
    monkeypatch.setattr(wa_adapter, "_secret", {"value": None, "until": 0})
    assert wa_adapter.signing_key(now=0) == SECRET
    assert made == [("secretsmanager", "ap-southeast-1")]


# ---------- local routes still behave as before ----------

def test_trace_free_fingerprint_ignores_only_trace_headers():
    from app import channels
    base = mime()
    assert channels.mail_fingerprint(base) == channels.mail_fingerprint(mime(received="Received: elsewhere\r\n"))
    assert channels.mail_fingerprint(base) != channels.mail_fingerprint(mime(body="Other"))
    assert channels.mail_fingerprint(base) != channels.mail_fingerprint(mime(extra="Cc: x@y.test\r\n"))
