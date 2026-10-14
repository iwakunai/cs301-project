"""F6 scheduling/completion regression checks in disposable local state."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from app import audit, db, features, jobs, records, worker
from test_features import api, determine_risk, test_registered_bytes_candidates_require_explicit_human_acceptance as completed_cycles


def due_cycle(api, monkeypatch, *, execute=True):
    # Existing fixture exercises accepted originals, human decisions and two
    # cycles. Its OCR adapter is a test double, never real-provider evidence.
    completed_cycles(api, monkeypatch)
    with db.tx() as conn:
        review = records.load(conn, "kyc", "client-1")
        conn.execute("UPDATE jobs SET status='COMPLETED' WHERE kind='KYC_REVIEW'")
    moment = datetime.fromisoformat(review["riskAssessment"]["nextReviewDate"]).replace(tzinfo=features.risk_rules.PROJECT_TIMEZONE) + timedelta(days=1)
    monkeypatch.setenv("DAILY_IMPORT_ENABLED", "0")
    assert worker.sweep_scheduled(moment)["reviewsQueued"] == 1
    with db.tx() as conn:
        row = conn.execute("SELECT id FROM jobs WHERE kind='KYC_REVIEW' AND status='PENDING' ORDER BY created_at DESC LIMIT 1").fetchone()
        job = jobs.get(conn, row["id"])
        if execute:
            features.execute_job(conn, job)
    monkeypatch.setattr(features.risk_rules, "project_today", lambda: moment.date())
    monkeypatch.setattr(features, "now", lambda: moment.isoformat())
    return moment


def test_completion_uses_server_day_and_only_exact_cycle_task(api, monkeypatch):
    moment = due_cycle(api, monkeypatch)
    review = determine_risk(api)
    predicted = (moment.date() + timedelta(days=30)).isoformat()
    response = api.put("/api/v1/clients/client-1/kyc/confirm-risk", json={
        "expectedVersion": review["reviewVersion"], "confirmedBand": "HIGH",
        "reason": "Synthetic Agent reasoned prototype override to test short review interval",
        "nextReviewDate": predicted})
    assert response.status_code == 200, response.text
    review = response.json()
    review = api.post("/api/v1/clients/client-1/kyc/contacts", json={
        "expectedVersion": review["reviewVersion"], "channel": "PHONE", "target": "+6581234567",
        "contactEvidence": "Successful synthetic client conversation"}).json()
    review = api.post("/api/v1/clients/client-1/kyc/response", json={
        "expectedVersion": review["reviewVersion"], "contactAttemptId": review["contactAttempts"][0]["id"],
        "evidenceNotes": "Client confirmed current synthetic details"}).json()
    unrelated = api.post("/api/v1/clients/client-1/tasks", json={
        "title": "Periodic KYC review", "description": "Unrelated task with same title",
        "dueDate": predicted, "priority": "LOW"}).json()
    late = moment + timedelta(days=31)
    monkeypatch.setattr(features.risk_rules, "project_today", lambda: late.date())
    monkeypatch.setattr(features, "now", lambda: late.isoformat())
    body = {"expectedVersion": review["reviewVersion"], "confirmedBand": "HIGH",
            "nextReviewDate": predicted, "evidenceNotes": "Existing approved originals and actual response reviewed"}
    with db.tx() as conn:
        task = records.load(conn, "task", review["activeReviewTaskId"])
        actual_cycle = task["kycReviewVersion"]
        task["kycReviewVersion"] = actual_cycle + 1
        records.save(conn, "task", task, "client-1", expected=task["version"])
    refused = api.put("/api/v1/clients/client-1/kyc/complete", json=body)
    assert refused.status_code == 409
    assert refused.json()["detail"]["code"] == "KYC_TASK_LINK_INVALID"
    with db.tx() as conn:
        assert records.load(conn, "kyc", "client-1")["reviewStatus"] == "IN_REVIEW"
        task = records.load(conn, "task", review["activeReviewTaskId"])
        assert task["status"] == "PENDING"
        task["kycReviewVersion"] = actual_cycle
        records.save(conn, "task", task, "client-1", expected=task["version"])
        task_before = dict(task)
    def rejected_review_save(*args, **kwargs):
        features.fail(409, "VERSION_CONFLICT", "Simulated late review write conflict")
    with monkeypatch.context() as conflict:
        conflict.setattr(features, "save_review", rejected_review_save)
        rolled_back = api.put("/api/v1/clients/client-1/kyc/complete", json=body)
        assert rolled_back.status_code == 409
    with db.tx() as conn:
        assert records.load(conn, "task", review["activeReviewTaskId"]) == task_before
        assert records.load(conn, "kyc", "client-1")["reviewStatus"] == "IN_REVIEW"
    accepted = api.put("/api/v1/clients/client-1/kyc/complete", json=body)
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["riskAssessment"]["nextReviewDate"] == (late.date() + timedelta(days=30)).isoformat()
    with db.tx() as conn:
        assert records.load(conn, "task", review["activeReviewTaskId"])["status"] == "COMPLETED"
        assert records.load(conn, "task", unrelated["id"])["status"] == "PENDING"


@pytest.mark.parametrize("capture_outage", [False, True])
def test_scheduled_expiry_has_service_audit_and_repairs_after_outage(api, monkeypatch, capture_outage):
    api.post("/api/v1/clients/client-1/kyc/contacts", json={
        "channel": "PHONE", "target": "+6581234567", "contactEvidence": "Successful synthetic contact",
        "expectedVersion": 1})
    monkeypatch.setenv("DAILY_IMPORT_ENABLED", "0")
    def unavailable(*args, **kwargs):
        raise RuntimeError("Simulated independent audit outage")
    with monkeypatch.context() as outage:
        if capture_outage:
            outage.setattr(audit, "capture", unavailable)
        assert worker.sweep_scheduled(datetime.now(timezone.utc) + timedelta(days=20))["reviewsExpired"] == 1
    assert records.request_context.get() is None
    with db.tx() as conn:
        assert records.load(conn, "kyc", "client-1")["reviewStatus"] == "EXPIRED"
        revision = conn.execute("SELECT r.*,ctx.actor_data FROM revisions r JOIN revision_context ctx ON ctx.id=r.id WHERE r.kind='kyc' ORDER BY r.created_at DESC LIMIT 1").fetchone()
        assert json.loads(revision["actor_data"])["role"] == "SERVICE"
    assert audit.reconcile() == (1 if capture_outage else 0)
    assert audit.reconcile() == 0
    with db.tx() as conn:
        event = json.loads(conn.execute("SELECT data FROM audit_events WHERE id=?", (revision["id"],)).fetchone()["data"])
        assert event["actorRole"] == "SERVICE"
        assert event["sourceRevisionId"] == revision["id"]
        assert event["timestamp"] == revision["created_at"]
        assert "reviewStatus" in event["changedFields"]


def test_kyc_worker_retains_repairable_service_task_and_review_revisions(api, monkeypatch):
    due_cycle(api, monkeypatch, execute=False)
    monkeypatch.setenv("WORKER_KINDS", "KYC_REVIEW")
    def unavailable(*args, **kwargs):
        raise RuntimeError("Simulated independent audit outage")
    with monkeypatch.context() as outage:
        outage.setattr(audit, "capture", unavailable)
        assert worker.tick()
    assert records.request_context.get() is None
    with db.tx() as conn:
        review = records.load(conn, "kyc", "client-1")
        task = records.load(conn, "task", review["activeReviewTaskId"])
        assert review["reviewStatus"] == "IN_REVIEW" and task["status"] == "PENDING"
        revisions = conn.execute("SELECT r.id,r.kind,ctx.actor_data FROM revisions r JOIN revision_context ctx ON ctx.id=r.id LEFT JOIN audit_events a ON a.id=r.id WHERE a.id IS NULL AND r.kind IN ('kyc','task')").fetchall()
    assert {row["kind"] for row in revisions} == {"kyc", "task"}
    assert all(json.loads(row["actor_data"])["role"] == "SERVICE" for row in revisions)
    assert audit.reconcile() == 2
    assert audit.reconcile() == 0


def test_rolled_back_sweep_never_publishes_a_success_revision(api, monkeypatch):
    api.post("/api/v1/clients/client-1/kyc/contacts", json={
        "channel": "PHONE", "target": "+6581234567", "contactEvidence": "Successful synthetic contact",
        "expectedVersion": 1})
    real_sweep = features.sweep_due
    def failed_sweep(conn, at):
        assert real_sweep(conn, at)["reviewsExpired"] == 1
        raise RuntimeError("Failure after expiry write but before commit")
    monkeypatch.setattr(features, "sweep_due", failed_sweep)
    with pytest.raises(RuntimeError):
        worker.sweep_scheduled(datetime.now(timezone.utc) + timedelta(days=20))
    assert records.request_context.get() is None
    with db.tx() as conn:
        assert records.load(conn, "kyc", "client-1")["reviewStatus"] == "IN_REVIEW"
        assert conn.execute("SELECT COUNT(*) AS n FROM revision_context").fetchone()["n"] == 0
        assert conn.execute("SELECT COUNT(*) AS n FROM audit_events").fetchone()["n"] == 0
    # capture_revisions resolves persisted IDs; the rolled-back ID is absent.
    assert audit.reconcile() == 0
