"""Synthetic cloud OCR end-to-end contracts; no AWS/network or cloud acceptance."""
import hashlib
import io
import json
import time
from uuid import uuid4

import pytest
from botocore.exceptions import ReadTimeoutError

from test_cloud_runtime import cloud, create_client  # noqa: F401
from test_transcribe_slice import Objects, KMS


def image_bytes(color="white"):
    from PIL import Image
    output = io.BytesIO()
    Image.new("RGB", (640, 480), color).save(output, format="PNG")
    return output.getvalue()


def line(text, identity="L1", page=1):
    return {"Id": identity, "BlockType": "LINE", "Page": page, "Text": text, "Confidence": 98,
            "Geometry": {"BoundingBox": {"Left": .1, "Top": .1, "Width": .7, "Height": .1}}}


class Ocr:
    def __init__(self):
        self.jobs, self.requests, self.lose_ack = {}, [], False
        self.response = {"JobStatus": "IN_PROGRESS"}

    def start_document_analysis(self, **request):
        self.requests.append(request)
        identity = self.jobs.setdefault(request["ClientRequestToken"], "ocr-" + str(uuid4()))
        if self.lose_ack:
            self.lose_ack = False
            raise ReadTimeoutError(endpoint_url="https://synthetic.invalid")
        return {"JobId": identity}

    def get_document_analysis(self, **request):
        return self.response


@pytest.fixture
def documents(cloud, monkeypatch):
    from app import document_cloud, document_textract
    from app.aws.storage import S3PrivateObjects
    from app.aws.providers import TextractDocuments
    from botocore.endpoint import Endpoint
    def forbidden(*args, **kwargs):
        raise AssertionError("Network forbidden in synthetic document tests")
    monkeypatch.setattr(Endpoint, "make_request", forbidden)
    for key, value in {"AWS_BUCKET_EVIDENCE": "crm-evidence", "AWS_KMS_KEY_ARN": KMS, "TEXTRACT_INTAKE_ENABLED": "1",
        "TEXTRACT_MAX_INFLIGHT": "2", "AWS_QUEUE_URL_DOC_RESULT_Q": "https://sqs.ap-southeast-1.amazonaws.com/123456789012/doc-result-q"}.items():
        monkeypatch.setenv(key, value)
    objects, ocr = Objects(), Ocr()
    store = S3PrivateObjects("crm-evidence", "originals/", KMS, client=objects)
    adapter = TextractDocuments("crm-evidence", "arn:aws:sns:ap-southeast-1:123456789012:AmazonTextract-synthetic",
        "arn:aws:iam::123456789012:role/TextractNotifications", client=ocr)
    monkeypatch.setattr(document_cloud, "document_store", lambda: store)
    process = document_textract.process
    def run(job_id, result=False):
        return process(job_id, result=result, provider_factory=lambda row: adapter, original_factory=lambda: store)
    return cloud, objects, ocr, store, run


def register(documents, *, accept=True, client=None, category="PASSPORT"):
    cloud, objects, ocr, store, run = documents
    index = len(cloud.sql("SELECT id FROM records WHERE kind='client'")) + 1
    client = client or create_client(cloud, email=f"synthetic-{index}@example.test", phone=f"+659000{index:04d}")
    content = image_bytes("white" if category == "PASSPORT" else "ivory")
    response = cloud.http.post(f"/api/v1/clients/{client['id']}/evidence-uploads", headers=cloud.headers("agentA"),
        json={"fileName": "synthetic-passport.png", "mimeType": "image/png", "fileSizeBytes": len(content),
              "sha256": hashlib.sha256(content).hexdigest(), "documentType": category})
    assert response.status_code == 202, response.text
    registration = response.json()
    if accept:
        store.write_once(registration["evidenceId"], content, mime_type="image/png")
        response = cloud.http.post(registration["completionUrl"], headers=cloud.headers("agentA"), json={})
        assert response.status_code == 200, response.text
    return registration, client


def succeed(ocr, text="First name: Ada"):
    ocr.response = {"JobStatus": "SUCCEEDED", "DocumentMetadata": {"Pages": 1}, "Blocks": [line(text)]}


def test_public_waiting_and_provider_stages_are_distinct_without_private_diagnostics(documents):
    from app import db
    cloud, objects, ocr, store, run = documents
    reg, client = register(documents)
    path = f"/api/v1/clients/{client['id']}/onboarding"
    queued = cloud.http.get(path, headers=cloud.headers("agentA")).json()["activeOcrJobs"][0]
    assert queued["processingStage"] == "QUEUED" and queued["acceptedAt"]
    assert run(reg["jobId"]) == "WAITING_PROVIDER"
    running = cloud.http.get(path, headers=cloud.headers("agentA")).json()["activeOcrJobs"][0]
    assert running["processingStage"] == "AWAITING_RESULT"
    assert not any(key in running for key in ("provider_job_id", "last_error_code", "lease_until", "request_json"))
    with db.tx() as conn:
        conn.execute("UPDATE document_provider_jobs SET state='START_UNKNOWN',last_error_code='private-sentinel'")
    checking = cloud.http.get(path, headers=cloud.headers("agentA")).json()["activeOcrJobs"][0]
    assert checking["processingStage"] == "CHECKING_SAVED_JOB"
    assert "private-sentinel" not in str(checking)


def test_registration_acceptance_and_original_viewing_are_bound_and_owner_scoped(documents):
    cloud, objects, ocr, store, run = documents
    reg, client = register(documents, accept=False)
    assert cloud.sql("SELECT status FROM jobs WHERE id=?", (reg["jobId"],))[0]["status"] == "WAITING_UPLOAD"
    assert cloud.sql("SELECT status FROM outbox WHERE job_id=?", (reg["jobId"],))[0]["status"] == "HELD"
    assert cloud.http.post(reg["completionUrl"], headers=cloud.headers("agentA"), json={}).status_code == 404
    store.write_once(reg["evidenceId"], image_bytes(), mime_type="image/png")
    for _ in range(2):
        assert cloud.http.post(reg["completionUrl"], headers=cloud.headers("agentA"), json={}).status_code == 200
    assert cloud.http.post(reg["completionUrl"], headers=cloud.headers("agentA"), json={"versionId": "wrong"}).status_code == 409
    assert cloud.http.post(reg["completionUrl"], headers=cloud.headers("agentB"), json={}).status_code == 403
    assert cloud.http.get(f"/api/v1/evidence/{reg['evidenceId']}/access", headers=cloud.headers("agentB")).status_code == 403
    assert cloud.http.get(f"/api/v1/evidence/{reg['evidenceId']}/access", headers=cloud.headers("agentA")).status_code == 200
    operation, arguments = objects.requests[-1]
    assert arguments["Params"]["Key"] == "originals/" + reg["evidenceId"]
    assert arguments["Params"]["VersionId"] and "ExpectedBucketOwner" not in arguments["Params"]
    assert arguments["Params"]["ResponseCacheControl"] == "no-store" and arguments["ExpiresIn"] == 60
    assert not ocr.requests


def test_full_ocr_creates_candidates_and_reconciliation_but_never_approves(documents):
    cloud, objects, ocr, store, run = documents
    reg, client = register(documents)
    pending = cloud.http.get(f"/api/v1/clients/{client['id']}/onboarding", headers=cloud.headers("agentA")).json()
    assert pending["activeOcrJobs"][0]["status"] == "PENDING"
    assert run(reg["jobId"]) == "WAITING_PROVIDER"
    running = cloud.http.get(f"/api/v1/clients/{client['id']}/onboarding", headers=cloud.headers("agentA")).json()
    assert running["activeOcrJobs"][0]["status"] == "RUNNING"
    request = ocr.requests[0]
    assert request["DocumentLocation"]["S3Object"]["Version"].startswith("v-")
    assert request["DocumentLocation"]["S3Object"]["Name"] == "originals/" + reg["evidenceId"]
    assert run(reg["jobId"], result=True) == "WAITING_PROVIDER"
    succeed(ocr)
    assert run(reg["jobId"], result=True) == "COMPLETED"
    assert run(reg["jobId"], result=True) == "duplicate"
    result = cloud.http.get(f"/api/v1/clients/{client['id']}/document-jobs/{reg['jobId']}", headers=cloud.headers("agentA")).json()
    assert result["extractions"][0]["extractedValue"] == "Ada"
    assert result["extractions"][0]["disposition"] == "PENDING_REVIEW"
    review = cloud.http.get(f"/api/v1/clients/{client['id']}/onboarding", headers=cloud.headers("agentA")).json()
    assert review["status"] == "PENDING_AGENT_DECISION"
    stored = json.loads(cloud.sql("SELECT data FROM records WHERE kind='onboarding' AND id=?", (client["id"],))[0]["data"])
    assert "activeOcrJobs" not in stored
    assert len(review["activeOcrJobs"]) == 1  # Rehydrated from authoritative OCR records.
    assert len(cloud.sql("SELECT id FROM execution_results WHERE id=?", (reg["jobId"],))) == 1
    assert not cloud.sql("SELECT id FROM jobs WHERE kind='AI'")


def test_lost_start_ack_replays_same_request_and_never_creates_second_provider_job(documents):
    cloud, objects, ocr, store, run = documents
    reg, _ = register(documents)
    ocr.lose_ack = True
    with pytest.raises(ValueError):
        run(reg["jobId"])
    assert cloud.sql("SELECT state FROM document_provider_jobs")[0]["state"] == "START_UNKNOWN"
    assert run(reg["jobId"], result=True) == "START_UNKNOWN"
    assert len(ocr.requests) == 1  # Read-only result role must never call Start/PassRole.
    assert run(reg["jobId"]) == "WAITING_PROVIDER"
    assert len(ocr.jobs) == 1 and ocr.requests[0] == ocr.requests[1]


@pytest.mark.parametrize("change", ["owner", "disabled", "deleted", "closed", "cycle", "version"])
def test_stale_completion_cannot_enroll_candidates(documents, change):
    cloud, objects, ocr, store, run = documents
    reg, client = register(documents)
    run(reg["jobId"])
    from app import db, records
    with db.tx() as c:
        if change in {"owner", "deleted"}:
            entity = records.load(c, "client", client["id"])
            entity.update({"assignedAgentId": "usr-agent-b"} if change == "owner" else {"status": "DELETED"})
            records.save(c, "client", entity, expected=entity["version"])
        elif change == "disabled":
            entity = records.load(c, "user", "usr-agent-a")
            entity["status"] = "INACTIVE"
            records.save(c, "user", entity, expected=entity["version"])
        elif change == "version":
            entity = records.load(c, "evidence", reg["evidenceId"])
            records.save(c, "evidence", entity, expected=entity["version"])
        else:
            records.save(c, "onboarding", {"id": client["id"], "clientId": client["id"], "version": 1,
                "status": "APPROVED" if change == "closed" else "IN_PROGRESS", "reviewCycle": 2,
                "evidenceChecklist": [], "activeOcrJobs": []}, client_id=client["id"])
    succeed(ocr)
    assert run(reg["jobId"], result=True) == "SUPPRESSED"
    assert not cloud.sql("SELECT id FROM records WHERE kind='ocr'")


def test_admission_counts_outstanding_jobs_and_lease_fences_overlapping_deliveries(documents):
    cloud, objects, ocr, store, run = documents
    from app import document_provider_jobs as repo
    regs = [register(documents)[0] for _ in range(3)]
    first = repo.claim(regs[0]["jobId"])
    with pytest.raises(repo.ClaimHeld):
        repo.claim(regs[0]["jobId"])
    run(regs[1]["jobId"])
    with pytest.raises(repo.ClaimHeld):
        run(regs[2]["jobId"])
    from app import db
    with db.tx() as c:
        c.execute("UPDATE document_provider_jobs SET lease_until=0 WHERE job_id=?", (first["job_id"],))
    replacement = repo.claim(first["job_id"])
    assert replacement["generation"] > first["generation"]
    with pytest.raises(repo.ClaimHeld):
        repo.finish(first, error="SYNTHETIC")


@pytest.mark.parametrize("status,warnings", [("FAILED", False), ("PARTIAL_SUCCESS", False), ("SUCCEEDED", True)])
def test_partial_failed_or_warning_results_are_visible_failures(documents, status, warnings):
    cloud, objects, ocr, store, run = documents
    reg, _ = register(documents)
    run(reg["jobId"])
    succeed(ocr)
    ocr.response["JobStatus"] = status
    if warnings:
        ocr.response["Warnings"] = [{"ErrorCode": "SYNTHETIC"}]
    assert run(reg["jobId"], result=True) == "FAILED"
    assert cloud.sql("SELECT status FROM jobs WHERE id=?", (reg["jobId"],))[0]["status"] == "FAILED"
    assert not cloud.sql("SELECT id FROM records WHERE kind='ocr'")


def test_expired_request_is_not_started_again(documents):
    cloud, objects, ocr, store, run = documents
    reg, _ = register(documents)
    run(reg["jobId"])
    from app import db
    with db.tx() as c:
        c.execute("UPDATE document_provider_jobs SET created_at=? WHERE job_id=?", (int(time.time())-7*86400, reg["jobId"]))
    assert run(reg["jobId"], result=True) == "FAILED"
    assert len(ocr.requests) == 1


def test_result_queue_validates_identity_and_uses_saved_job_not_message_data(documents, monkeypatch):
    cloud, objects, ocr, store, run = documents
    from app import document_textract
    from app.lambda_handlers import doc_result
    reg, _ = register(documents)
    run(reg["jobId"])
    row = cloud.sql("SELECT * FROM document_provider_jobs")[0]
    message = {"API": "StartDocumentAnalysis", "Status": "SUCCEEDED", "JobId": row["provider_job_id"],
        "JobTag": row["request_token"], "DocumentLocation": {"S3Bucket": "crm-evidence", "S3ObjectName": row["original_key"]}}
    record = {"messageId": str(uuid4()), "eventSource": "aws:sqs", "eventSourceARN": "arn:aws:sqs:ap-southeast-1:123456789012:doc-result-q", "body": json.dumps(message)}
    monkeypatch.setattr(document_textract, "process", lambda job_id, result=False: run(job_id, result))
    succeed(ocr)
    assert doc_result.handler({"Records": [record]}, None) == {"batchItemFailures": []}
    message["JobId"] = "unrelated-job"
    record["body"] = json.dumps(message)
    assert doc_result.handler({"Records": [record]}, None)["batchItemFailures"]


def test_intake_disabled_and_missing_checksum_are_clear_refusals(documents, monkeypatch):
    cloud, *_ = documents
    client = create_client(cloud)
    data = {"fileName": "synthetic.png", "mimeType": "image/png", "fileSizeBytes": 10, "documentType": "PASSPORT"}
    url = f"/api/v1/clients/{client['id']}/evidence-uploads"
    assert cloud.http.post(url, headers=cloud.headers("agentA"), json=data).status_code == 422
    monkeypatch.setenv("TEXTRACT_INTAKE_ENABLED", "0")
    assert cloud.http.post(url, headers=cloud.headers("agentA"), json=data).status_code == 503


@pytest.mark.parametrize("content,mime", [(b"broken", "application/pdf"), (b"wrong", "image/png")])
def test_corrupt_documents_fail_before_provider_start(content, mime):
    from app.document_decode import dimensions
    from app.media import MediaError
    with pytest.raises(MediaError):
        dimensions(content, mime)


def test_missing_notification_is_repaired_from_durable_provider_binding(documents, monkeypatch):
    cloud, objects, ocr, store, run = documents
    from app import db, document_textract
    reg, _ = register(documents)
    run(reg["jobId"])
    succeed(ocr)
    with db.tx() as c:
        c.execute("UPDATE document_provider_jobs SET next_check_at=0")
    monkeypatch.setattr(document_textract, "process", lambda job_id, result=False: run(job_id, result))
    context = type("Context", (), {"get_remaining_time_in_millis": lambda self: 180000})()
    assert document_textract.repair(context, result=True) == {"processed": 1}
    assert cloud.sql("SELECT status FROM jobs WHERE id=?", (reg["jobId"],))[0]["status"] == "COMPLETED"


def test_start_repair_recovers_published_job_after_admission_deferral(documents, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from app import db, document_provider_jobs, document_textract, records

    cloud, _, ocr, _, run = documents
    first, second, waiting, fresh, unpublished, old = [register(documents)[0] for _ in range(6)]
    held, _ = register(documents, accept=False)
    assert run(first["jobId"]) == run(second["jobId"]) == "WAITING_PROVIDER"
    with pytest.raises(document_provider_jobs.ClaimHeld, match="admission is full"):
        run(waiting["jobId"])

    published_at = (datetime.now(timezone.utc) - timedelta(seconds=90)).isoformat()
    with db.tx() as c:
        c.execute("UPDATE outbox SET status='PUBLISHED',published_at=? WHERE job_id=?",
                  (published_at, waiting["jobId"]))
        c.execute("UPDATE outbox SET status='PUBLISHED',published_at=? WHERE job_id=?",
                  (records.now(), fresh["jobId"]))
        c.execute("UPDATE outbox SET status='PUBLISHED',published_at=? WHERE job_id=?",
                  ((datetime.now(timezone.utc) - timedelta(hours=24)).isoformat(), old["jobId"]))

    monkeypatch.setattr(document_textract, "process", run)
    context = type("Context", (), {"get_remaining_time_in_millis": lambda self: 60000})()
    assert document_textract.repair(context) == {"processed": 0}
    assert len(ocr.requests) == 2

    succeed(ocr)
    assert run(first["jobId"], result=True) == "COMPLETED"
    assert document_textract.repair(context) == {"processed": 1}
    assert run(waiting["jobId"]) == "WAITING_PROVIDER"  # A later SQS delivery reuses the binding.
    assert len(ocr.requests) == len(ocr.jobs) == 3
    assert run(second["jobId"], result=True) == "COMPLETED"
    assert document_textract.repair(context) == {"processed": 0}
    for registration, status in [(fresh, "PENDING"), (unpublished, "PENDING"), (old, "PENDING"), (held, "WAITING_UPLOAD")]:
        assert cloud.sql("SELECT status FROM jobs WHERE id=?", (registration["jobId"],))[0]["status"] == status


def test_unclassified_channel_style_evidence_is_held_until_agent_classifies(documents):
    cloud, objects, ocr, store, run = documents
    from app import db, records
    reg, client = register(documents)
    with db.tx() as c:
        ev = records.load(c, "evidence", reg["evidenceId"])
        ev["documentType"] = "UNCLASSIFIED"
        records.save(c, "evidence", ev, expected=ev["version"])
        c.execute("UPDATE jobs SET status='WAITING_CLASSIFICATION' WHERE id=?", (reg["jobId"],))
        c.execute("UPDATE outbox SET status='HELD' WHERE job_id=?", (reg["jobId"],))
    from app.document_provider_jobs import ClaimHeld
    with pytest.raises(ClaimHeld):
        run(reg["jobId"])
    assert not ocr.requests
    response = cloud.http.put(f"/api/v1/clients/{client['id']}/evidence/{reg['evidenceId']}/document-type",
        headers=cloud.headers("agentA"), json={"documentType": "PASSPORT", "expectedVersion": ev["version"]})
    assert response.status_code == 200, response.text
    assert run(reg["jobId"]) == "WAITING_PROVIDER"


def test_document_metadata_checks_pdf_tiff_pages_without_running_local_ocr():
    from app.document_decode import dimensions
    from app.media import MediaError
    from PIL import Image
    image = Image.new("RGB", (200, 300), "white")
    for mime, format in [("image/jpeg", "JPEG"), ("image/png", "PNG")]:
        output = io.BytesIO()
        image.save(output, format=format)
        assert dimensions(output.getvalue(), mime) == {1: [200, 300]}
    for mime, format in [("application/pdf", "PDF"), ("image/tiff", "TIFF")]:
        output = io.BytesIO()
        image.save(output, format=format, save_all=True, append_images=[image])
        assert len(dimensions(output.getvalue(), mime)) == 2
    output = io.BytesIO()
    image.save(output, format="TIFF", save_all=True, append_images=[image] * 10)
    with pytest.raises(MediaError):
        dimensions(output.getvalue(), "image/tiff")


def test_paginated_ocr_is_collected_and_form_relationships_retain_source(documents):
    cloud, objects, ocr, store, run = documents
    reg, client = register(documents)
    run(reg["jobId"])
    def field(identity, entity, child, relationships=()):
        return {"Id": identity, "BlockType": "KEY_VALUE_SET", "Page": 1, "Confidence": 97, "EntityTypes": [entity],
            "Geometry": line("")["Geometry"], "Relationships": [{"Type": "CHILD", "Ids": [child]}, *relationships]}
    key = field("K1", "KEY", "W1", [{"Type": "VALUE", "Ids": ["V1"]}])
    value = field("V1", "VALUE", "W2")
    responses = [
        {"JobStatus": "SUCCEEDED", "DocumentMetadata": {"Pages": 1}, "NextToken": "next", "Blocks": [line("Document heading"), key]},
        {"JobStatus": "SUCCEEDED", "DocumentMetadata": {"Pages": 1}, "Blocks": [value,
            {"Id": "W1", "BlockType": "WORD", "Page": 1, "Text": "First name"},
            {"Id": "W2", "BlockType": "WORD", "Page": 1, "Text": "Ada"}]}]
    calls = []
    def get(**request):
        calls.append(request)
        return responses[len(calls)-1]
    ocr.get_document_analysis = get
    assert run(reg["jobId"], result=True) == "COMPLETED"
    assert calls[1]["NextToken"] == "next"
    result = json.loads(cloud.sql("SELECT data FROM records WHERE kind='ocr'")[0]["data"])
    candidate = result["extractions"][0]
    assert candidate["extractedValue"] == "Ada" and candidate["sourceBlockIds"] == ["K1", "V1"]
    assert candidate["sourceVersion"].startswith("v-")


def test_cloud_agent_explicitly_reviews_candidates_before_evidence_approval(documents):
    cloud, objects, ocr, store, run = documents
    first, client = register(documents)
    second, _ = register(documents, client=client, category="PROOF_OF_ADDRESS")
    for reg, text in [(first, "First name: Ada"), (second, "Address: 1 Synthetic Road")]:
        run(reg["jobId"])
        succeed(ocr, text)
        assert run(reg["jobId"], result=True) == "COMPLETED"
    url = f"/api/v1/clients/{client['id']}/onboarding"
    headers = cloud.headers("agentA")
    review = cloud.http.get(url, headers=headers).json()
    response = cloud.http.put(url+"/declarations", headers=headers, json={"expectedVersion":review["reviewVersion"],
        "notes":"Synthetic source declarations reviewed", "sourceOfFunds":"Employment salary", "sourceOfWealth":"Savings"})
    assert response.status_code == 200, response.text
    review = response.json()
    body = {"decision":"APPROVED", "notes":"Agent inspected the synthetic originals and resolved all findings",
            "expectedVersion":review["reviewVersion"], "expectedClientVersion":client["version"], "candidateDecisions":[]}
    refused = cloud.http.put(url+"/decision", headers=headers, json=body)
    assert refused.status_code == 422 and refused.json()["detail"]["code"] == "UNRESOLVED_CANDIDATES"
    body["candidateDecisions"] = [{"candidateId":c["candidateId"], "disposition":"APPROVED", "reason":"Checked against exact original"}
        for job in review["activeOcrJobs"] for c in job["extractions"]]
    approved = cloud.http.put(url+"/decision", headers=headers, json=body)
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"
    fresh = cloud.http.get(url, headers=headers).json()
    assert len(fresh["activeOcrJobs"]) == 2
    assert all(c["disposition"] == "APPROVED" for j in fresh["activeOcrJobs"] for c in j["extractions"])


def test_collection_permission_failure_does_not_release_outstanding_provider_admission(documents):
    from botocore.exceptions import ClientError
    cloud, objects, ocr, store, run = documents
    reg, _ = register(documents)
    run(reg["jobId"])
    def denied(**kwargs):
        raise ClientError({"Error":{"Code":"AccessDeniedException"}}, "GetDocumentAnalysis")
    ocr.get_document_analysis = denied
    with pytest.raises(ValueError):
        run(reg["jobId"], result=True)
    assert cloud.sql("SELECT state FROM document_provider_jobs")[0]["state"] == "COLLECTING"
    assert cloud.sql("SELECT status FROM jobs WHERE id=?", (reg["jobId"],))[0]["status"] == "RUNNING"


def test_large_ocr_result_fails_atomically_without_partial_candidates(documents):
    cloud, objects, ocr, store, run = documents
    reg, client = register(documents)
    run(reg["jobId"])
    succeed(ocr, "X" * 26000)
    assert run(reg["jobId"], result=True) == "FAILED"
    assert not cloud.sql("SELECT id FROM records WHERE kind='ocr'")
    review = cloud.http.get(f"/api/v1/clients/{client['id']}/onboarding", headers=cloud.headers("agentA")).json()
    assert review["activeOcrJobs"][0]["status"] == "FAILED"
    assert review["activeOcrJobs"][0]["errorMessage"]
