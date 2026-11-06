"""Domain integration tests use real transactions, queued jobs and HTTP guards."""
from datetime import date, timedelta
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
import time
from uuid import uuid4
from urllib.parse import quote

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app import db, features, jobs, records, storage
from app.auth import current_user


@pytest.fixture
def api(tmp_path, monkeypatch):
    pg = os.getenv("TEST_DATABASE_URL")
    schema = "features_test_" + uuid4().hex if pg else None
    if pg:
        import psycopg
        with psycopg.connect(pg, autocommit=True) as conn:
            conn.execute(f'CREATE SCHEMA "{schema}"')
        monkeypatch.setenv("DATABASE_URL", pg + ("&" if "?" in pg else "?") + "options=" + quote(f"-csearch_path={schema}"))
    else:
        monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "test.db"))
    db.initialize()
    actor = {"id": "agent-1", "name": "Agent One", "role": "AGENT", "status": "ACTIVE"}
    with db.tx() as conn:
        records.save(conn, "user", actor)
        records.save(conn, "user", {**actor, "id": "agent-2"})
        records.save(conn, "client", {
            "id": "client-1", "version": 1, "assignedAgentId": "agent-1", "firstName": "Synthetic",
            "lastName": "Person", "address": "10 Synthetic Street", "country": "Singapore",
            "email": "synthetic@example.test", "phone": "+6581234567", "dateOfBirth": "1990-01-01",
            "gender": "Male", "city": "Singapore", "state": "Singapore",
            "postalCode": "123456", "status": "ACTIVE", "verificationStatus": "VERIFIED", "riskBand": "LOW"})
        records.save(conn, "client", {
            "id": "client-2", "version": 1, "assignedAgentId": "agent-2", "status": "ACTIVE",
            "email": "other@example.test", "phone": "+6587654321", "dateOfBirth": "1990-01-01",
            "verificationStatus": "UNVERIFIED", "firstName": "Other", "lastName": "Person"})
    app = FastAPI()
    app.include_router(features.router)
    app.include_router(storage.router)
    monkeypatch.setattr(storage, "ROOT", tmp_path / "private-objects")
    app.dependency_overrides[current_user] = lambda: actor
    with TestClient(app) as client:
        yield client
    if pg:
        with psycopg.connect(pg, autocommit=True) as conn:
            conn.execute(f'DROP SCHEMA "{schema}" CASCADE')


def create_source(api, content="Email test@example.com; please discuss my account renewal with me."):
    response = api.post("/api/v1/clients/client-1/interaction-sources", json={
        "channel": "INTERNAL_NOTE", "title": "Synthetic meeting", "rawContent": content})
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.parametrize("category", ["PAYSLIP", "SOURCE_OF_WEALTH_DECLARATION", "BROKERAGE_STATEMENT",
    "PROPERTY_SALE_DOC", "BUSINESS_OWNERSHIP_DOC", "COMPANY_FINANCIAL_STATEMENT", "INHERITANCE_GIFT_DOC", "EMPLOYER_LETTER"])
def test_supporting_document_preserves_category_without_satisfying_identity(api, category):
    response = api.post("/api/v1/clients/client-1/evidence-uploads", json={
        "fileName": "supporting.png", "fileSizeBytes": 120, "mimeType": "image/png",
        "documentType": category})
    assert response.status_code == 202, response.text
    with db.tx() as conn:
        evidence = records.load(conn, "evidence", response.json()["evidenceId"])
        assert evidence["documentType"] == category
        assert evidence["uploadStatus"] == "REGISTERED"
        review = features.onboarding(conn, "client-1")
        assert all(not item["isSatisfied"] for item in review["evidenceChecklist"])


def queued_proposal(api, *, reviewable=True):
    source = create_source(api)
    response = api.post(f"/api/v1/clients/client-1/interaction-sources/{source['id']}/ai-jobs",
                        json={"expectedVersion": source["version"], "expectedClientVersion": 1})
    assert response.status_code == 202, response.text
    job_id = response.json()["jobId"]
    with db.tx() as conn:
        job = jobs.get(conn, job_id)
        assert not records.list_records(conn, "proposal", "client-1")
        result = features.execute_job(conn, job)
        proposal = records.load(conn, "proposal", result["proposalId"])
    if reviewable:
        # The deterministic fixture supplies evidence, not a pretend AI summary.
        # Simulate the explicit staff-authored draft needed by decision tests.
        response = api.patch(f"/api/v1/clients/client-1/ai-proposals/{proposal['id']}", json={
            "expectedVersion": proposal["version"], "proposedSummary": "A renewal discussion was requested."})
        assert response.status_code == 200, response.text
        with db.tx() as conn:
            proposal = records.load(conn, "proposal", proposal["id"])
    return source, job_id, proposal


def test_delayed_ai_candidate_is_masked_and_never_updates_profile(api):
    source, job_id, proposal = queued_proposal(api)
    assert proposal["provider"] == "DETERMINISTIC_LOCAL_FIXTURE"
    assert "test@example.com" not in proposal["proposedSummary"]
    assert "[EMAIL]" in proposal["sourceEvidenceQuotes"][0]
    assert proposal["proposedClientFields"] == {}
    assert proposal["proposedFollowUpTasks"] == []
    with db.tx() as conn:
        assert records.load(conn, "client", "client-1")["version"] == 1
        assert not records.list_records(conn, "approved", "client-1")
    body = {"decision": "APPROVE", "expectedVersion": proposal["version"], "expectedClientVersion": 1}
    url = f"/api/v1/clients/client-1/ai-proposals/{proposal['id']}/review"
    response = api.post(url, json=body)
    assert response.status_code == 200, response.text
    assert response.json()["approvedInteractionId"]
    assert api.post(url, json=body).status_code == 409
    with db.tx() as conn:
        assert len(records.list_records(conn, "approved", "client-1")) == 1
        assert records.load(conn, "client", "client-1")["version"] == 1


def test_parent_binding_and_arbitrary_dto_fields_are_rejected(api):
    source, job_id, proposal = queued_proposal(api)
    assert api.get(f"/api/v1/clients/client-2/interaction-jobs/{job_id}").status_code == 403
    assert api.get(f"/api/v1/clients/client-1/interaction-jobs/missing").status_code == 404
    response = api.patch(f"/api/v1/clients/client-1/ai-proposals/{proposal['id']}",
                         json={"status": "APPROVED", "expectedVersion": proposal["version"]})
    assert response.status_code == 422
    response = api.post("/api/v1/clients/client-2/interaction-sources", json={
        "channel": "EMAIL", "title": "Cannot write", "rawContent": "Other owner's record"})
    assert response.status_code == 403


def test_profile_change_invalidates_proposal_even_with_refreshed_body(api):
    source, job_id, proposal = queued_proposal(api)
    with db.tx() as conn:
        client = records.load(conn, "client", "client-1")
        client["address"] = "20 New Synthetic Street"
        records.save(conn, "client", client, expected=1)
    response = api.post(f"/api/v1/clients/client-1/ai-proposals/{proposal['id']}/review", json={
        "decision": "APPROVE", "expectedVersion": proposal["version"], "expectedClientVersion": 2})
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "STALE_CLIENT"


def test_queued_owner_change_cannot_complete_ai(api):
    source = create_source(api)
    response = api.post(f"/api/v1/clients/client-1/interaction-sources/{source['id']}/ai-jobs",
                        json={"expectedVersion": 1, "expectedClientVersion": 1})
    with db.tx() as conn:
        client = records.load(conn, "client", "client-1")
        client["assignedAgentId"] = "agent-2"
        records.save(conn, "client", client, expected=1)
    with pytest.raises(HTTPException) as caught, db.tx() as conn:
        features.execute_job(conn, jobs.get(conn, response.json()["jobId"]))
    assert caught.value.detail["code"] == "STALE_JOB_OWNER"


def test_email_acceptance_is_not_response_and_does_not_anchor_deadline(api):
    response = api.post("/api/v1/clients/client-1/kyc/contacts", json={
        "channel": "EMAIL", "target": "synthetic@example.test", "expectedVersion": 1})
    assert response.status_code == 200, response.text
    with db.tx() as conn:
        row = conn.execute("SELECT id FROM jobs WHERE kind='NOTIFICATION'").fetchone()
        features.execute_job(conn, jobs.get(conn, row["id"]))
    review = api.get("/api/v1/clients/client-1/kyc").json()
    assert review["contactAttempts"][0]["deliveryStatus"] == "ACCEPTED"
    assert not review["contactAttempts"][0]["clientResponded"]
    assert not review["isDeadlineAnchored"]
    response = api.put("/api/v1/clients/client-1/kyc/complete", json={
        "expectedVersion": review["reviewVersion"], "confirmedBand": "LOW",
        "nextReviewDate": (datetime.now(timezone(timedelta(hours=8))).date() + timedelta(days=180)).isoformat(), "evidenceNotes": "Synthetic result"})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "ACTUAL_RESPONSE_REQUIRED"


@pytest.mark.parametrize("channel", ["REGISTERED_MAIL", "PHONE", "IN_PERSON"])
def test_contact_notes_survive_reload_without_changing_contact_semantics(api, channel):
    notes = "Synthetic staff notes: address evidence requested; no client reply received.\nKeep this exact narrative."
    body = {"channel": channel, "target": "Synthetic test contact", "contactEvidence": notes, "expectedVersion": 1}
    result = api.post("/api/v1/clients/client-1/kyc/contacts", json=body)
    assert result.status_code == 200, result.text
    review = api.get("/api/v1/clients/client-1/kyc").json()
    attempt = review["contactAttempts"][0]
    assert attempt["contactEvidence"] == notes
    assert not attempt["clientResponded"]
    assert review["isDeadlineAnchored"] == (channel != "REGISTERED_MAIL")
    assert attempt["deliveryStatus"] == ("REQUESTED" if channel == "REGISTERED_MAIL" else "DELIVERED")
    if channel == "REGISTERED_MAIL":
        assert attempt["deliveryFeedbackNote"] == "Attempt recorded; no qualifying contact evidence yet."
        assert not review.get("responseDeadlineDate")
    assert api.post("/api/v1/clients/client-1/kyc/contacts", json=body).status_code == 409
    assert api.post("/api/v1/clients/client-2/kyc/contacts", json=body).status_code == 403
    with db.tx() as conn:
        assert conn.execute("SELECT COUNT(*) AS n FROM jobs WHERE kind='NOTIFICATION'").fetchone()["n"] == 0


def test_first_human_contact_anchors_once_and_hold_blocks_completion(api):
    body = {"channel": "PHONE", "target": "+6581234567", "contactEvidence": "Agent spoke to the synthetic client", "expectedVersion": 1}
    response = api.post("/api/v1/clients/client-1/kyc/contacts", json=body)
    assert response.status_code == 200, response.text
    review = response.json()
    deadline = review["responseDeadlineDate"]
    body["expectedVersion"] = review["reviewVersion"]
    review = api.post("/api/v1/clients/client-1/kyc/contacts", json=body).json()
    assert review["responseDeadlineDate"] == deadline
    assert sum(a["qualifiesDeadlineAnchor"] for a in review["contactAttempts"]) == 1
    response = api.post("/api/v1/clients/client-1/kyc/hold", json={"expectedVersion": review["reviewVersion"], "reason": "Resolve mismatched documentation"})
    assert response.status_code == 200, response.text
    review = response.json()
    response = api.put("/api/v1/clients/client-1/kyc/complete", json={
        "expectedVersion": review["reviewVersion"], "confirmedBand": "LOW", "evidenceNotes": "Actual synthetic response",
        "nextReviewDate": (datetime.now(timezone(timedelta(hours=8))).date() + timedelta(days=180)).isoformat()})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "CANNOT_COMPLETE_ON_HOLD"


def test_onboarding_requires_complete_evidence_and_guarded_candidate_fields(api):
    review = api.get("/api/v1/clients/client-1/onboarding").json()
    decision = {"expectedVersion": review["reviewVersion"], "expectedClientVersion": 1,
                "decision": "APPROVED", "notes": "I reviewed synthetic original documents", "candidateOverrides": {}}
    response = api.put("/api/v1/clients/client-1/onboarding/decision", json=decision)
    assert response.status_code == 422
    with db.tx() as conn:
        review.update({"declarationStatus": "SUBMITTED", "evidenceChecklist": [], "activeOcrJobs": []})
        records.save(conn, "onboarding", review, client_id="client-1")
    decision["candidateOverrides"] = {"assignedAgentId": "agent-2"}
    response = api.put("/api/v1/clients/client-1/onboarding/decision", json=decision)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "INVALID_CANDIDATE"


def test_registered_bytes_candidates_require_explicit_human_acceptance(api, monkeypatch):
    raw = b"%PDF-1.4\n% Synthetic-only document fixture\n%%EOF"
    for doc_type in ["PASSPORT", "PROOF_OF_ADDRESS"]:
        registration = api.post("/api/v1/clients/client-1/evidence-uploads", json={
            "documentType": doc_type, "fileName": "synthetic.pdf", "fileSizeBytes": len(raw), "mimeType": "application/pdf"})
        assert registration.status_code == 202, registration.text
        registration = registration.json()
        uploaded = api.put(registration["directUploadUrl"], content=raw, headers={"Content-Type": "application/pdf"})
        assert uploaded.status_code == 200, uploaded.text
        with db.tx() as conn:
            # Domain acceptance test double, not an OCR-quality claim. Real
            # image/PDF/audio provider runs live in test_media + media-smoke.py.
            lines = ["First name: Synthetic", "Last name: Person"] if doc_type == "PASSPORT" else ["Address: 10 Synthetic Street", "Postal code: 123456"]
            features.execute_job(conn, jobs.get(conn, registration["jobId"]), media_result={
                "provider": "TEST_OCR_ADAPTER", "sourceSha256": hashlib.sha256(raw).hexdigest(),
                "rawText": "\n".join(lines), "pages": [{"pageNumber": 1, "lines": [
                    {"text": line, "confidencePercent": 50, "boundingBox": {"left": 0, "top": 0, "width": 100, "height": 20}} for line in lines]}]})
    review = api.get("/api/v1/clients/client-1/onboarding").json()
    assert len(review["activeOcrJobs"]) == 2
    assert all('provider' not in job and job['fileName'] == 'synthetic.pdf' for job in review['activeOcrJobs'])
    with db.tx() as conn:
        assert all(job['provider'] == 'TEST_OCR_ADAPTER' for job in records.list_records(conn, 'ocr', 'client-1'))
    response = api.put("/api/v1/clients/client-1/onboarding/declarations", json={
        "expectedVersion": review["reviewVersion"], "notes": "Synthetic declared current identity and residence",
        "sourceOfFunds": "Employment salary", "sourceOfWealth": "Long-term employment savings"})
    assert response.status_code == 200, response.text
    review = response.json()
    body = {"expectedVersion": review["reviewVersion"], "expectedClientVersion": 1,
            "decision": "APPROVED", "notes": "I inspected both exact synthetic originals", "candidateOverrides": {}}
    url = "/api/v1/clients/client-1/onboarding/decision"
    response = api.put(url, json=body)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "UNRESOLVED_CANDIDATES"
    body["candidateOverrides"] = {x["fieldKey"]: x["extractedValue"] for job in review["activeOcrJobs"] for x in job["extractions"]}
    response = api.put(url, json=body)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "APPROVED"
    with db.tx() as conn:
        client = records.load(conn, "client", "client-1")
        assert client["version"] == 2
        assert client["status"] == "ACTIVE"
        assert client["verificationStatus"] == "VERIFIED"
        assert len(records.list_records(conn, "decision", client_id="client-1")) == 1
    review = api.get("/api/v1/clients/client-1/kyc").json()
    next_date = (datetime.now(timezone(timedelta(hours=8))).date() + timedelta(days=180)).isoformat()
    review = determine_risk(api, review)
    confirmed = api.put("/api/v1/clients/client-1/kyc/confirm-risk", json={
        "expectedVersion": review["reviewVersion"], "confirmedBand": "LOW", "reason": "Synthetic identity and address reviewed", "nextReviewDate": next_date})
    assert confirmed.status_code == 200, confirmed.text
    review = confirmed.json()
    contacted = api.post("/api/v1/clients/client-1/kyc/contacts", json={"channel": "PHONE", "target": "+6581234567",
                       "contactEvidence": "Successful synthetic conversation", "expectedVersion": review["reviewVersion"]})
    assert contacted.status_code == 200, contacted.text
    review = contacted.json()
    wrong_contact = api.post("/api/v1/clients/client-1/kyc/response", json={"expectedVersion": review["reviewVersion"],
                            "evidenceNotes": "Synthetic client responded", "contactAttemptId": "other-client-contact"})
    assert wrong_contact.status_code == 422
    responded = api.post("/api/v1/clients/client-1/kyc/response", json={"expectedVersion": review["reviewVersion"],
                        "evidenceNotes": "Synthetic client supplied requested information", "contactAttemptId": review["contactAttempts"][0]["id"]})
    assert responded.status_code == 200, responded.text
    completed = api.put("/api/v1/clients/client-1/kyc/complete", json={"expectedVersion": responded.json()["reviewVersion"],
                        "confirmedBand": "LOW", "nextReviewDate": next_date, "evidenceNotes": "Both approved originals and actual client response reviewed"})
    assert completed.status_code == 200, completed.text
    assert completed.json()["reviewStatus"] == "COMPLETED"
    future = datetime.now(timezone.utc) + timedelta(days=181)
    with db.tx() as conn:
        assert features.sweep_due(conn, future)["reviewsQueued"] == 1
        assert features.sweep_due(conn, future)["reviewsQueued"] == 0
        assert records.load(conn, "kyc", "client-1")["reviewStatus"] == "COMPLETED"
        row = conn.execute("SELECT id FROM jobs WHERE kind='KYC_REVIEW'").fetchone()
        job = jobs.get(conn, row["id"])
        result = features.execute_job(conn, job)
        assert result["taskId"]
        assert features.execute_job(conn, job)["suppressed"]
        assert records.load(conn, "kyc", "client-1")["reviewStatus"] == "IN_REVIEW"
        assert len(records.list_records(conn, "task", client_id="client-1")) == 1
        assert records.load(conn, "onboarding", "client-1")["status"] == "APPROVED"
        original_ocr_count = len(records.list_records(conn, "ocr", client_id="client-1"))
    # A periodic cycle can reuse those same approved originals. Freeze both
    # policy day and evidence timestamps; this is a domain test, not an AWS run.
    cycle_day = future.astimezone(features.risk_rules.PROJECT_TIMEZONE).date()
    monkeypatch.setattr(features.risk_rules, "project_today", lambda: cycle_day)
    monkeypatch.setattr(features, "now", lambda: future.isoformat())
    review = determine_risk(api)
    cycle_next_date = (cycle_day + timedelta(days=180)).isoformat()
    confirmed = api.put("/api/v1/clients/client-1/kyc/confirm-risk", json=risk_confirmation(
        review, nextReviewDate=cycle_next_date))
    assert confirmed.status_code == 200, confirmed.text
    contacted = api.post("/api/v1/clients/client-1/kyc/contacts", json={"channel": "PHONE", "target": "+6581234567",
        "contactEvidence": "Existing synthetic identity and address remain unchanged", "expectedVersion": confirmed.json()["reviewVersion"]})
    assert contacted.status_code == 200, contacted.text
    review = contacted.json()
    responded = api.post("/api/v1/clients/client-1/kyc/response", json={"expectedVersion": review["reviewVersion"],
        "evidenceNotes": "Client confirms no material change requiring new documents", "contactAttemptId": review["contactAttempts"][0]["id"]})
    assert responded.status_code == 200, responded.text
    completed = api.put("/api/v1/clients/client-1/kyc/complete", json={"expectedVersion": responded.json()["reviewVersion"],
        "confirmedBand": "LOW", "nextReviewDate": cycle_next_date, "evidenceNotes": "Reused existing approved exact originals after confirming no material change"})
    assert completed.status_code == 200, completed.text
    assert len(completed.json()["completionHistory"]) == 2
    with db.tx() as conn:
        assert len(records.list_records(conn, "ocr", client_id="client-1")) == original_ocr_count
        task = records.load(conn, "task", completed.json()["activeReviewTaskId"])
        assert task["status"] == "COMPLETED"
        assert task["inAppReminderEnabled"] is False
        assert task["kycReviewVersion"] == completed.json()["activeReviewCycleVersion"]


def test_mock_channel_hmac_and_message_replay_guards(api, monkeypatch):
    secret = "synthetic-local-signature-fixture-301"
    monkeypatch.setenv("LOCAL_CHANNEL_SECRET", secret)
    raw = json.dumps({"clientId": "client-1", "messageId": "synthetic-message-1", "sender": "+6581234567", "text": "Please discuss renewal."}).encode()
    stamp = str(int(time.time()))
    def headers(data=raw, timestamp=stamp):
        return {"Content-Type": "application/json", "X-Channel-Timestamp": timestamp,
                "X-Channel-Signature": hmac.new(secret.encode(), timestamp.encode() + b"." + data, hashlib.sha256).hexdigest()}
    url = "/api/v1/channels/mock-whatsapp"
    assert api.post(url, content=raw, headers={**headers(), "X-Channel-Signature": "invalid"}).status_code == 401
    assert api.post(url, content=raw, headers=headers(timestamp="1")).status_code == 401
    wrong_binding = raw.replace(b"client-1", b"client-2")
    assert api.post(url, content=wrong_binding, headers=headers(wrong_binding)).status_code == 403
    first = api.post(url, content=raw, headers=headers())
    assert first.status_code == 201, first.text
    second = api.post(url, content=raw, headers=headers())
    assert second.json()["id"] == first.json()["id"]
    changed = raw.replace(b"discuss renewal", b"change everything")
    assert api.post(url, content=changed, headers=headers(changed)).status_code == 409
    other_sender = raw.replace(b"client-1", b"client-2").replace(b"+6581234567", b"+6587654321")
    assert api.post(url, content=other_sender, headers=headers(other_sender)).status_code == 409
    with db.tx() as conn:
        assert len(records.list_records(conn, "source", client_id="client-1")) == 1


def test_mime_normalization_deduplicates_and_rejects_html_only(api):
    mime = "From: synthetic@example.test\nTo: agent@example.test\nMessage-ID: <local-synthetic-1>\nSubject: Renewal follow-up\nContent-Type: text/plain; charset=utf-8\n\nPlease arrange a review."
    url = "/api/v1/clients/client-1/email-intake"
    response = api.post(url, json={"mime": mime})
    assert response.status_code == 201, response.text
    assert response.json()["channel"] == "EMAIL"
    assert "intakeAdapter" not in response.json()
    with db.tx() as conn:
        assert records.load(conn, "source", response.json()["id"])["intakeAdapter"] == "LOCAL_MIME_ADAPTER"
    assert api.post(url, json={"mime": mime}).json()["id"] == response.json()["id"]
    assert api.post(url, json={"mime": mime.replace("text/plain", "text/html")}).status_code == 422


def test_trusted_sweep_is_idempotent_and_hold_prevents_expiry(api):
    today = datetime.now(timezone.utc)
    task = api.post("/api/v1/clients/client-1/tasks", json={"title": "Synthetic due follow-up", "description": "Local in-app only",
                    "dueDate": today.date().isoformat(), "priority": "LOW"}).json()
    with db.tx() as conn:
        assert features.sweep_due(conn, today)["remindersQueued"] == 1
        assert features.sweep_due(conn, today)["remindersQueued"] == 0
        row = conn.execute("SELECT id FROM jobs WHERE kind='REMINDER'").fetchone()
        job = jobs.get(conn, row["id"])
        first = features.execute_job(conn, job)
        second = features.execute_job(conn, job)
        assert first["reminderId"] == second["reminderId"]
        assert len(records.list_records(conn, "reminder", client_id="client-1")) == 1
    review = api.post("/api/v1/clients/client-1/kyc/contacts", json={"channel": "PHONE", "target": "+6581234567",
                      "contactEvidence": "Successful synthetic phone contact", "expectedVersion": 1}).json()
    api.post("/api/v1/clients/client-1/kyc/hold", json={"reason": "Clarify missing documents", "expectedVersion": review["reviewVersion"]})
    with db.tx() as conn:
        assert features.sweep_due(conn, today + timedelta(days=20))["reviewsExpired"] == 0
        assert records.load(conn, "kyc", "client-1")["reviewStatus"] == "ON_HOLD"
    held = api.get("/api/v1/clients/client-1/kyc").json()
    resolved = api.post("/api/v1/clients/client-1/kyc/resolve-hold", json={"reason": "Documentation clarified", "expectedVersion": held["reviewVersion"]})
    assert resolved.status_code == 200
    with db.tx() as conn:
        assert features.sweep_due(conn, today + timedelta(days=20))["reviewsExpired"] == 1
        assert features.sweep_due(conn, today + timedelta(days=20))["reviewsExpired"] == 0
        assert records.load(conn, "client", "client-1")["status"] == "ACTIVE"


def determine_risk(api, review=None, **changes):
    review = review or api.get("/api/v1/clients/client-1/kyc").json()
    body = {"expectedVersion": review["reviewVersion"], "reason": "Inspected current synthetic risk declarations and originals",
            "pepIndicator": False, "highRiskGeography": False, "complexOwnership": False,
            "multipleWealthSources": False, "materialUnresolvedDiscrepancy": False,
            "missingImportantEvidence": False, **changes}
    response = api.put("/api/v1/clients/client-1/kyc/risk-inputs", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def risk_confirmation(review, **changes):
    return {"expectedVersion": review["reviewVersion"], "confirmedBand": "LOW",
            "reason": "I reviewed the stated current synthetic factors",
            "nextReviewDate": (datetime.now(timezone(timedelta(hours=8))).date() + timedelta(days=180)).isoformat(), **changes}


def test_risk_confirmation_cannot_turn_unknown_into_verified_false(api):
    review = api.get("/api/v1/clients/client-1/kyc").json()
    assert review["riskAssessment"]["isProvisional"]
    response = api.put("/api/v1/clients/client-1/kyc/confirm-risk", json=risk_confirmation(review))
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "RISK_INPUTS_REQUIRED"
    with db.tx() as conn:
        assert records.load(conn, "client", "client-1")["version"] == 1


@pytest.mark.parametrize("invalid", ["false", "true", 0, 1, None])
def test_risk_http_determinations_require_literal_booleans(api, invalid):
    review = api.get("/api/v1/clients/client-1/kyc").json()
    body = {"expectedVersion": review["reviewVersion"], "reason": "Reviewed synthetic evidence",
            "pepIndicator": invalid, "highRiskGeography": False, "complexOwnership": False,
            "multipleWealthSources": False, "materialUnresolvedDiscrepancy": False,
            "missingImportantEvidence": False}
    response = api.put("/api/v1/clients/client-1/kyc/risk-inputs", json=body)
    assert response.status_code == 422


def test_risk_http_actor_and_source_versions_are_stamped_not_browser_controlled(api):
    review = determine_risk(api)
    factors = review["riskInputs"]
    assert factors["confirmedBy"] == "agent-1"
    assert factors["clientVersion"] == 1
    assert factors["onboardingVersion"] == 1
    assert factors["confirmedAt"]
    response = api.put("/api/v1/clients/client-1/kyc/risk-inputs", json={
        "expectedVersion": review["reviewVersion"], "reason": "Inspected synthetic current factors",
        **{key: False for key in ("pepIndicator", "highRiskGeography", "complexOwnership", "multipleWealthSources", "materialUnresolvedDiscrepancy", "missingImportantEvidence")},
        "confirmedBy": "root-forged-by-browser"})
    assert response.status_code == 422


def test_risk_http_cross_owner_determination_is_denied(api):
    review = determine_risk(api)
    body = {"expectedVersion": 1, "reason": "Inspected synthetic current factors",
            **{key: False for key in ("pepIndicator", "highRiskGeography", "complexOwnership", "multipleWealthSources", "materialUnresolvedDiscrepancy", "missingImportantEvidence")}}
    response = api.put("/api/v1/clients/client-2/kyc/risk-inputs", json=body)
    assert response.status_code == 403


def test_risk_http_policy_date_guard_and_self_write_rebase(api):
    review = determine_risk(api, pepIndicator=True, complexOwnership=True)
    assert review["riskAssessment"]["calculatedScore"] == 6  # Missing original also contributes +1.
    assert review["riskAssessment"]["suggestedBand"] == "HIGH"
    wrong_date = risk_confirmation(review, confirmedBand="HIGH")
    response = api.put("/api/v1/clients/client-1/kyc/confirm-risk", json=wrong_date)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "REVIEW_DATE_POLICY"
    body = risk_confirmation(review, confirmedBand="HIGH", nextReviewDate=(datetime.now(timezone(timedelta(hours=8))).date() + timedelta(days=30)).isoformat())
    response = api.put("/api/v1/clients/client-1/kyc/confirm-risk", json=body)
    assert response.status_code == 200, response.text
    confirmed = response.json()
    assert confirmed["riskAssessment"]["isConfirmedByStaff"]
    assert confirmed["riskInputs"]["clientVersion"] == 2
    assert confirmed["riskInputs"]["confirmedBy"] == "agent-1"
    with db.tx() as conn:
        client = records.load(conn, "client", "client-1")
        features.current_risk(conn, client, confirmed)
        assert client["riskBand"] == "HIGH"
    updated = determine_risk(api, confirmed, pepIndicator=False, complexOwnership=False)
    assert not updated["riskAssessment"]["isConfirmedByStaff"]
    assert updated["riskInputs"]["version"] == 2


@pytest.mark.parametrize("source", ["client", "onboarding"])
def test_risk_http_stale_source_versions_prevent_confirmation(api, source):
    review = determine_risk(api)
    with db.tx() as conn:
        if source == "client":
            row = records.load(conn, "client", "client-1")
            row["address"] = "A newly changed synthetic address"
            records.save(conn, "client", row, expected=1)
        else:
            row = features.onboarding(conn, "client-1")
            row["declarationNotes"] = "Changed synthetic onboarding information"
            row["reviewVersion"] = 2
            row["version"] = 2
            records.save(conn, "onboarding", row, client_id="client-1")
    response = api.put("/api/v1/clients/client-1/kyc/confirm-risk", json=risk_confirmation(review))
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "RISK_INPUTS_REQUIRED"


@pytest.mark.parametrize("change", ["client", "onboarding", "policy", "age"])
def test_kyc_read_projects_stale_confirmation_without_writing(api, monkeypatch, change):
    review = determine_risk(api)
    confirmed = api.put("/api/v1/clients/client-1/kyc/confirm-risk", json=risk_confirmation(review))
    assert confirmed.status_code == 200, confirmed.text
    with db.tx() as conn:
        stored = records.load(conn, "kyc", "client-1")
        if change == "client":
            client = records.load(conn, "client", "client-1")
            client["address"] = "Changed synthetic address after confirmation"
            records.save(conn, "client", client, expected=client["version"])
        elif change == "onboarding":
            evidence = features.onboarding(conn, "client-1")
            evidence["reviewVersion"] += 1
            evidence["version"] = evidence["reviewVersion"]
            records.save(conn, "onboarding", evidence, "client-1")
        elif change == "age":
            stored["riskInputs"]["confirmedAt"] = "2020-01-01T00:00:00+00:00"
            records.save(conn, "kyc", stored, "client-1", expected=stored["version"])
            stored = records.load(conn, "kyc", "client-1")
        else:
            monkeypatch.setenv("KYC_REVIEW_DAYS_LOW", "181")
        revisions_before = conn.execute("SELECT COUNT(*) AS n FROM revisions").fetchone()["n"]
    visible = api.get("/api/v1/clients/client-1/kyc")
    assert visible.status_code == 200, visible.text
    projected = visible.json()
    risk = projected["riskAssessment"]
    assert not risk["isConfirmedByStaff"]
    assert "confirmedBand" not in risk
    assert risk["previousConfirmation"]["confirmedBand"] == "LOW"
    assert "reconfirm" in risk["notice"]
    assert projected["reviewVersion"] == stored["reviewVersion"]
    with db.tx() as conn:
        assert records.load(conn, "kyc", "client-1") == stored
        assert conn.execute("SELECT COUNT(*) AS n FROM revisions").fetchone()["n"] == revisions_before
