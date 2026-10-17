"""Independent acceptance regressions found during actual Core review.

These use disposable stores and real authentication, not live demo mutations.
"""
from app import db, records
from test_security import security_api, login, owned_client
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path


def add_private_financial_facts():
    item = owned_client()
    facts = {"annualIncome": {"fieldKey": "annualIncome", "value": "987654.32",
        "valueType": "MONEY", "currency": "SGD", "candidateId": "private-candidate",
        "evidenceId": "private-source", "sourceSha256": "fixture-hash", "sourceVersion": 1,
        "reviewedBy": "usr-agent-01", "reviewedAt": records.now()}}
    with db.tx() as conn:
        current = records.load(conn, "client", item["id"])
        current["approvedOnboardingFacts"] = facts
        records.save(conn, "client", current, expected=current["version"])
    return item["id"], facts


def test_admin_profile_detail_excludes_approved_financial_facts(security_api):
    client_id, _ = add_private_financial_facts()
    login(security_api, "ADMIN")
    response = security_api.get(f"/api/v1/clients/{client_id}")
    assert response.status_code == 200, response.text
    assert "approvedOnboardingFacts" not in response.json()
    assert "987654.32" not in response.text
    assert "private-source" not in response.text


def test_admin_profile_list_excludes_approved_financial_facts(security_api):
    client_id, _ = add_private_financial_facts()
    login(security_api, "ADMIN")
    response = security_api.get("/api/v1/clients", params={"pageSize": 100})
    assert response.status_code == 200, response.text
    matching = [item for item in response.json()["items"] if item["id"] == client_id]
    assert matching, "Read-only Admin should still see basic client profile"
    assert "approvedOnboardingFacts" not in matching[0]
    assert "987654.32" not in response.text
    assert "private-source" not in response.text


def test_current_owner_profile_omits_unused_financial_evidence(security_api):
    client_id, facts = add_private_financial_facts()
    login(security_api, "AGENT")
    response = security_api.get(f"/api/v1/clients/{client_id}")
    assert response.status_code == 200, response.text
    assert "approvedOnboardingFacts" not in response.json()
    with db.tx() as conn:
        assert records.load(conn, "client", client_id)["approvedOnboardingFacts"] == facts


def test_other_agent_cannot_read_financial_profile(security_api):
    client_id, _ = add_private_financial_facts()
    login(security_api, "AGENT", second=True)
    response = security_api.get(f"/api/v1/clients/{client_id}")
    assert response.status_code == 403, response.text
    assert "987654.32" not in response.text


def test_import_audit_redacts_arbitrary_row_and_exception_content(security_api):
    from app import audit
    run = {"status": "FAILED", "startedAt": "2026-10-07T02:00:00Z", "completedAt": "2026-10-07T02:01:00Z",
        "acceptedCount": 2, "rejectedCount": 1, "totalRecordsProcessed": 3, "progressPercent": 100,
        "failureReason": "private-token SECRET; client.person@example.test",
        "balanceDecimal": "987654.32", "rawRows": [{"name": "Private Client"}],
        "rejectionDetails": [{"recordRef": "client.person@example.test", "reason": "SECRET row content"}]}
    actor = {"id": "local-worker", "name": "Local worker", "role": "SERVICE"}
    audit.capture(actor, "IMPORT_FAILED", "JOB", "redaction-acceptance", processing=run)
    with db.tx() as conn:
        event = json.loads(conn.execute("SELECT data FROM audit_events WHERE entity_id=?", ("redaction-acceptance",)).fetchone()["data"])
    encoded = json.dumps(event)
    for sensitive in ("SECRET", "client.person@example.test", "Private Client", "987654.32"):
        assert sensitive not in encoded
    assert event["processing"]["acceptedCount"] == 2
    assert event["processing"]["rejectedCount"] == 1
    assert event["processing"]["rejectionDetails"][0]["recordRef"] == "[REDACTED]"


def queued_import():
    from app import jobs
    day = datetime.now(timezone.utc).date().isoformat()
    with db.tx() as conn:
        records.save(conn, "import", {"id": "independent-worker-import", "version": 1,
            "status": "PENDING", "startedAt": records.now(), "acceptedCount": 0,
            "rejectedCount": 0, "totalRecordsProcessed": 0})
        queued = jobs.enqueue(conn, "IMPORT", None, {"runId": "independent-worker-import", "date": day})
    return queued, day


def test_real_import_failure_has_safe_final_metadata(security_api, monkeypatch):
    from app import jobs, worker
    queued, _ = queued_import()
    with db.tx() as conn:
        conn.execute("UPDATE jobs SET attempts=2 WHERE id=?", (queued["jobId"],))
    def unavailable(job):
        raise ValueError("SECRET provider token and client.person@example.test")
    monkeypatch.setattr(worker.imports, "fetch_manifest", unavailable)
    monkeypatch.setenv("WORKER_KINDS", "IMPORT")
    assert worker.tick()
    with db.tx() as conn:
        job = jobs.get(conn, queued["jobId"])
        run = records.load(conn, "import", "independent-worker-import")
        event = json.loads(conn.execute("SELECT data FROM audit_events WHERE id=?", (queued["jobId"] + ":FAILED",)).fetchone()["data"])
    assert job["status"] == "FAILED" and run["status"] == "FAILED"
    assert datetime.fromisoformat(run["completedAt"]).tzinfo is not None
    assert event["action"] == "IMPORT_FAILED" and event["outcome"] == "FAILED"
    assert event["processing"]["status"] == "FAILED"
    assert event["processing"]["startedAt"] == run["startedAt"]
    assert event["processing"]["completedAt"] == run["completedAt"]
    assert all(key in event["processing"] for key in ("acceptedCount", "rejectedCount", "totalRecordsProcessed", "failureReason"))
    assert "SECRET" not in json.dumps(event) and "client.person@example.test" not in json.dumps(event)


def test_import_capture_outage_is_repaired_from_worker_revision(security_api, monkeypatch):
    from app import audit, jobs, worker
    queued, day = queued_import()
    fixture = json.loads((Path(__file__).parents[1] / "fixtures/source.json").read_text())
    for balance in fixture["balances"]: balance["snapshotTimestamp"] = day + "T00:00:00+00:00"
    raw = json.dumps({"schemaVersion": 1, "exportDate": day, **fixture}).encode()
    manifest = {"version": day, "sha256": hashlib.sha256(raw).hexdigest()}
    monkeypatch.setenv("WORKER_KINDS", "IMPORT")
    monkeypatch.setattr(worker.imports, "fetch_manifest", lambda job: (manifest, raw))
    original = audit.capture
    def unavailable(*args, **kwargs): raise RuntimeError("Controlled capture outage")
    monkeypatch.setattr(audit, "capture", unavailable)
    assert worker.tick()
    with db.tx() as conn:
        assert jobs.get(conn, queued["jobId"])["status"] == "COMPLETED"
        run = records.load(conn, "import", "independent-worker-import")
        assert conn.execute("SELECT COUNT(*) AS n FROM audit_events WHERE id=?", (queued["jobId"] + ":COMPLETED",)).fetchone()["n"] == 0
    monkeypatch.setattr(audit, "capture", original)
    assert audit.reconcile() >= 1
    assert audit.reconcile() == 0
    with db.tx() as conn:
        events = [json.loads(row["data"]) for row in conn.execute("SELECT data FROM audit_events WHERE entity_id=?", (run["id"],)).fetchall()]
    repaired = next(event for event in events if event["action"] == "RETAINED_REVISION_REPAIRED")
    assert repaired["actorUserId"] == "local-worker"
    assert repaired["processing"]["acceptedCount"] == run["acceptedCount"]
    assert repaired["processing"]["completedAt"] == run["completedAt"]
    assert repaired["sourceRevisionId"]


def test_staff_portfolio_count_tracks_creation_and_reassignment(security_api):
    from test_security import profile
    csrf = login(security_api, "AGENT")
    with db.tx() as conn:
        clients = records.list_records(conn, "client")
        before = sum(cl["assignedAgentId"] == "usr-agent-01" and cl["status"] != "DELETED" for cl in clients)
        target_before = sum(cl["assignedAgentId"] == "usr-agent-02" and cl["status"] != "DELETED" for cl in clients)
    assert security_api.post("/api/v1/clients", headers=csrf, json=profile()).status_code == 201
    admin_csrf = login(security_api, "ADMIN")
    users = security_api.get("/api/v1/users").json()
    source = next(u for u in users if u["id"] == "usr-agent-01")
    assert source["assignedClientCount"] == before + 1
    response = security_api.post("/api/v1/users/usr-agent-01/disable", headers=admin_csrf,
        json={"reason":"Synthetic handover check", "reassignToUserId":"usr-agent-02", "expectedVersion":source["version"]})
    assert response.status_code == 200, response.text
    users = security_api.get("/api/v1/users").json()
    assert next(u for u in users if u["id"] == "usr-agent-01")["assignedClientCount"] == 0
    assert next(u for u in users if u["id"] == "usr-agent-02")["assignedClientCount"] == target_before + before + 1


def test_directory_band_filter_excludes_unconfirmed_defaults(security_api):
    login(security_api)
    all_rows = security_api.get("/api/v1/clients", params={"pageSize":100}).json()["items"]
    assert all_rows and all(not row["riskConfirmed"] for row in all_rows)
    for band in ("LOW", "MEDIUM", "HIGH"):
        filtered = security_api.get("/api/v1/clients", params={"riskBand":band,"pageSize":1}).json()
        assert filtered["items"] == []
        assert filtered["total"] == 0
        assert filtered["hasMore"] is False
