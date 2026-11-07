"""Shared mail hardening over isolated Data API/SQLite and object doubles.

These exercise actual intake/worker repository logic, not live SES/S3/Aurora locking.
"""
from concurrent.futures import ThreadPoolExecutor
import json
import threading

import pytest

from app import audit, channels, db, jobs, records
from app.lambda_handlers import email_adapter
from test_cloud_runtime import cloud
from test_channels_slice import (channels_env, deliver, mime, PDF, WAV, SENDER,
                                 sources, audit_events, sqs_event, QUEUE_ARN, BUCKET)
from test_transcribe_slice import KMS


def read_evidence(cloud, identity):
    return json.loads(cloud.sql("SELECT data FROM records WHERE kind='evidence' AND id=?", (identity,))[0]["data"])


def test_real_mail_cannot_choose_category_but_local_staff_mime_can():
    raw = mime(attachments=[("statement.pdf", "application/pdf", PDF, "PASSPORT")])
    from app.features import DOCUMENT_CATEGORIES
    assert channels.parse_mail(raw, categories=DOCUMENT_CATEGORIES, default_type=channels.UNCLASSIFIED)["attachments"][0][0]["documentType"] == "UNCLASSIFIED"
    assert channels.parse_mail(raw, categories=DOCUMENT_CATEGORIES, default_type="BANK_STATEMENT")["attachments"][0][0]["documentType"] == "PASSPORT"


def test_staged_objects_are_outside_sql_and_survive_final_rollback(channels_env, monkeypatch):
    cloud, client, _, documents, _ = channels_env
    write = documents.write_once
    writes = []
    def stage(*args, **kwargs):
        assert not cloud.rds.open, "S3 I/O must not hold an Aurora transaction"
        receipt = write(*args, **kwargs)
        writes.append(receipt)
        return receipt
    monkeypatch.setattr(documents, "write_once", stage)
    bind = channels.CloudAttachmentStore.bind
    def fail_after_bind(*args, **kwargs):
        bind(*args, **kwargs)
        raise RuntimeError("Synthetic SQL failure after bindings")
    monkeypatch.setattr(channels.CloudAttachmentStore, "bind", staticmethod(fail_after_bind))
    raw = mime(attachments=[("statement.pdf", "application/pdf", PDF, "PASSPORT")])
    with pytest.raises(RuntimeError):
        deliver(channels_env, raw)
    assert not sources(cloud, client["id"])
    assert not cloud.sql("SELECT id FROM uploads")
    assert len(documents.objects) == 1
    monkeypatch.setattr(channels.CloudAttachmentStore, "bind", staticmethod(bind))
    assert deliver(channels_env, raw) == "ingested"
    assert writes[0] == writes[1]
    assert len(documents.objects) == len(sources(cloud, client["id"])[0]["attachmentIds"]) == 1
    assert deliver(channels_env, raw) == "duplicate"
    assert len(writes) == 2, "Committed duplicates must not restage attachments"


def test_lost_s3_acknowledgement_reuses_the_same_original(channels_env, monkeypatch):
    cloud, client, _, documents, _ = channels_env
    write, attempts = documents.write_once, []
    def uncertain(*args, **kwargs):
        receipt = write(*args, **kwargs)
        attempts.append(receipt)
        if len(attempts) == 1:
            raise TimeoutError("Synthetic lost object acknowledgement")
        return receipt
    monkeypatch.setattr(documents, "write_once", uncertain)
    raw = mime(attachments=[("statement.pdf", "application/pdf", PDF, None)])
    with pytest.raises(TimeoutError):
        deliver(channels_env, raw)
    assert not sources(cloud, client["id"])
    assert deliver(channels_env, raw) == "ingested"
    assert attempts[0] == attempts[1]
    assert len(documents.objects) == 1


@pytest.mark.parametrize("field,value", [("versionId", "null"), ("sha256", "0" * 64), ("key", "other/key")])
def test_inconsistent_staged_receipt_cannot_be_bound(channels_env, monkeypatch, field, value):
    cloud, client, _, documents, _ = channels_env
    write = documents.write_once
    monkeypatch.setattr(documents, "write_once", lambda *args, **kwargs:{**write(*args, **kwargs), field:value})
    with pytest.raises(ValueError):
        deliver(channels_env, mime(attachments=[("statement.pdf", "application/pdf", PDF, None)]))
    assert not sources(cloud, client["id"])
    assert not cloud.sql("SELECT id FROM uploads")


def test_short_inbound_reply_remains_unapproved_and_does_not_queue_ai(channels_env):
    cloud, client = channels_env[:2]
    before = cloud.sql("SELECT data FROM records WHERE kind='client' AND id=?", (client["id"],))[0]["data"]
    assert deliver(channels_env, mime(body="Yes.")) == "ingested"
    [source] = sources(cloud, client["id"])
    assert source["rawContent"].strip() == "Yes." and source["aiStatus"] == "NONE"
    assert not cloud.sql("SELECT id FROM jobs WHERE kind='AI'")
    assert not cloud.sql("SELECT id FROM records WHERE kind IN ('approved','task','kyc')")
    assert cloud.sql("SELECT data FROM records WHERE kind='client' AND id=?", (client["id"],))[0]["data"] == before


def test_simultaneous_deliveries_commit_one_source_and_attachment(channels_env, monkeypatch):
    cloud, client, _, documents, _ = channels_env
    barrier, write = threading.Barrier(2), documents.write_once
    def stage(*args, **kwargs):
        barrier.wait(timeout=10)
        return write(*args, **kwargs)
    monkeypatch.setattr(documents, "write_once", stage)
    raw = mime(attachments=[("statement.pdf", "application/pdf", PDF, None)])
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda _: deliver(channels_env, raw), range(2)))
    assert sorted(outcomes) == ["duplicate", "ingested"]
    assert len(sources(cloud, client["id"])) == len(cloud.sql("SELECT id FROM uploads")) == len(documents.objects) == 1


@pytest.mark.parametrize("change", ["owner", "email", "disabled"])
def test_identity_and_active_owner_rechecked_after_object_io(channels_env, monkeypatch, change):
    cloud, client, _, documents, _ = channels_env
    write = documents.write_once
    def stage(*args, **kwargs):
        receipt = write(*args, **kwargs)
        with db.tx() as conn:
            saved = records.load(conn, "client", client["id"])
            if change == "owner":
                saved.update(assignedAgentId="usr-agent-b", assignedAgentName="Agent B")
            elif change == "email":
                saved["email"] = "replacement@example.test"
            else:
                owner = records.load(conn, "user", saved["assignedAgentId"])
                owner["status"] = "DISABLED"
                records.save(conn, "user", owner, expected=owner["version"])
            if change != "disabled":
                records.save(conn, "client", saved, expected=saved["version"])
        return receipt
    monkeypatch.setattr(documents, "write_once", stage)
    raw = mime(attachments=[("statement.pdf", "application/pdf", PDF, None)])
    if change == "owner":
        with pytest.raises(channels.EmailIntakeChanged):
            deliver(channels_env, raw)
    else:
        assert deliver(channels_env, raw).startswith("refused:CHANNEL_")
    assert not sources(cloud, client["id"])
    assert not cloud.sql("SELECT id FROM uploads")
    assert len(documents.objects) == 1, "Staged bytes are retained, never compensated by deletion"
    if change == "owner":
        monkeypatch.setattr(documents, "write_once", write)
        assert deliver(channels_env, raw) == "ingested"
        job = cloud.sql("SELECT payload FROM jobs WHERE kind='DOCUMENT'")[0]
        assert json.loads(job["payload"])["ownerId"] == "usr-agent-b"


@pytest.mark.parametrize("state,cycle", [("APPROVED", 1), ("IN_PROGRESS", 2)])
def test_review_change_during_staging_refuses_document_only(channels_env, monkeypatch, state, cycle):
    cloud, client, _, documents, audio = channels_env
    write = documents.write_once
    def stage(*args, **kwargs):
        receipt = write(*args, **kwargs)
        with db.tx() as conn:
            records.save(conn, "onboarding", {"id":client["id"], "clientId":client["id"], "status":state,
                "reviewCycle":cycle, "reviewVersion":1, "version":1}, client_id=client["id"])
        return receipt
    monkeypatch.setattr(documents, "write_once", stage)
    raw = mime(attachments=[("statement.pdf", "application/pdf", PDF, None), ("note.wav", "audio/wav", WAV, None)])
    assert deliver(channels_env, raw) == "ingested"
    email = next(item for item in sources(cloud, client["id"]) if item["channel"] == "EMAIL")
    assert email["attachmentRefusals"] == [{"fileName":"statement.pdf", "code":"REVIEW_CLOSED"}]
    assert len(email["attachmentIds"]) == len(audio.objects) == 1
    assert not cloud.sql("SELECT id FROM jobs WHERE kind IN ('AI','DOCUMENT')")


def test_email_attachments_enter_real_document_audio_repository_claims(channels_env, monkeypatch):
    cloud, client, _, documents, audio = channels_env
    monkeypatch.setenv("AWS_BUCKET_EVIDENCE", documents.bucket)
    monkeypatch.setenv("AWS_BUCKET_AUDIO", audio.bucket)
    monkeypatch.setenv("AWS_KMS_KEY_ARN", KMS)
    raw = mime(attachments=[("statement.pdf", "application/pdf", PDF, "PASSPORT"), ("note.wav", "audio/wav", WAV, None)])
    assert deliver(channels_env, raw) == "ingested"
    email = next(item for item in sources(cloud, client["id"]) if item["channel"] == "EMAIL")
    document, recording = (read_evidence(cloud, identity) for identity in email["attachmentIds"])
    with db.tx() as conn:
        channels.classify(conn, client["id"], document["id"], "BANK_STATEMENT", document["version"])
    from app import document_provider_jobs, audio_provider_jobs
    doc_claim = document_provider_jobs.claim(document["jobId"])
    audio_claim = audio_provider_jobs.claim(recording["jobId"])
    assert doc_claim["state"] == audio_claim["state"] == "PREPARING"
    assert doc_claim["original_key"] == document["s3Key"]
    assert audio_claim["original_version"] == recording["acceptedVersion"]
    assert doc_claim["review_cycle"] == 1
    assert not cloud.sql("SELECT id FROM jobs WHERE kind='AI'")
    assert not cloud.sql("SELECT id FROM records WHERE kind IN ('approved','task')")


def test_refusal_audit_and_outbox_must_commit_before_queue_ack(channels_env, monkeypatch, caplog):
    cloud, _, mail, documents, audio = channels_env
    ref = mail.put("raw/refusal", mime(sender="stranger@itsag1t7.com"))
    enqueue = jobs.enqueue
    def unavailable(*args, **kwargs):
        raise RuntimeError("private-message-marker must not be logged")
    monkeypatch.setattr(jobs, "enqueue", unavailable)
    def ingest(ref):
        return email_adapter.ingest(ref, store_factory=lambda:mail, attachments_factory=lambda:(documents,audio))
    caplog.clear()
    assert email_adapter.process_batch(sqs_event(ref), expected_queue_arn=QUEUE_ARN, bucket=BUCKET,
        ingest_one=ingest) == {"batchItemFailures":[{"itemIdentifier":"m0"}]}
    assert not audit_events(cloud, "EMAIL_REFUSED")
    assert "private-message-marker" not in caplog.text and "stranger" not in caplog.text
    monkeypatch.setattr(jobs, "enqueue", enqueue)
    assert email_adapter.process_batch(sqs_event(ref), expected_queue_arn=QUEUE_ARN, bucket=BUCKET,
        ingest_one=ingest) == {"batchItemFailures":[]}
    assert ingest(ref) == "refused:CHANNEL_IDENTITY_MISMATCH"
    [event] = audit_events(cloud, "EMAIL_REFUSED")
    deliveries = [job for job in cloud.sql("SELECT payload FROM jobs WHERE kind='AUDIT'")
                  if json.loads(job["payload"])["eventId"] == event["id"]]
    assert len(deliveries) == 1


def test_ordinary_audit_capture_remains_nonfatal_and_confirmed_dedupe_is_bounded(channels_env, monkeypatch):
    actor = email_adapter.SERVICE
    args = (actor, "EMAIL_REFUSED", "EMAIL", "raw/opaque-version")
    assert audit.capture_confirmed(*args, event_id="stable-test", outcome="DENIED", reason="INVALID_MIME") is True
    assert audit.capture_confirmed(*args, event_id="stable-test", outcome="DENIED", reason="INVALID_MIME") is True
    assert audit.capture_confirmed(*args, event_id="stable-test", outcome="DENIED", reason="SPAM") is False
    with monkeypatch.context() as patch:
        patch.setattr(jobs, "enqueue", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("unavailable")))
        assert audit.capture(*args, event_id="new-test") is None
        assert audit.capture_confirmed(*args, event_id="new-test") is False


def test_confirmed_refusal_reconciles_unknown_commit_and_missing_delivery(channels_env):
    cloud = channels_env[0]
    actor = email_adapter.SERVICE
    args = (actor, "EMAIL_REFUSED", "EMAIL", "raw/opaque-version")
    cloud.rds.fail_commit = True
    try:
        assert audit.capture_confirmed(*args, event_id="unknown-test", reason="SPAM") is False
    finally:
        cloud.rds.fail_commit = False
    assert audit.capture_confirmed(*args, event_id="unknown-test", reason="SPAM") is True
    with db.tx() as conn:
        candidates = conn.execute("SELECT id,payload FROM jobs WHERE kind='AUDIT'").fetchall()
        matching = [job for job in candidates if json.loads(job["payload"])["eventId"] == "unknown-test"]
        assert len(matching) == 1
        conn.execute("DELETE FROM outbox WHERE job_id=?", (matching[0]["id"],))
    assert audit.capture_confirmed(*args, event_id="unknown-test", reason="SPAM") is True
    rows = cloud.sql("SELECT j.payload FROM jobs j JOIN outbox o ON o.job_id=j.id WHERE j.kind='AUDIT'")
    assert len([row for row in rows if json.loads(row["payload"])["eventId"] == "unknown-test"]) == 1
