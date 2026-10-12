"""Independent HTTP guard checks for the local integration release.

Synthetic SQLite tests are not evidence of PostgreSQL races, Cognito or IAM.
"""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def security_api(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "security.db"))
    monkeypatch.setenv("OBJECT_ROOT", str(tmp_path / "objects"))
    from app.main import app
    from app import seed
    seed.initialize()
    with TestClient(app) as client:
        yield client


def login(client, role="AGENT", second=False):
    from app.auth import LOCAL_PASSWORD, totp
    addresses = {"AGENT": "weiming.tan@staff.scroogebank.internal",
                 "ADMIN": "marcus.lee@staff.scroogebank.internal",
                 "ROOT": "jane.root@staff.scroogebank.internal"}
    address = "sarah.jenkins@staff.scroogebank.internal" if second else addresses[role]
    client.cookies.clear()
    response = client.post("/api/v1/auth/login", json={"email": address,
                           "password": LOCAL_PASSWORD, "totp": totp()})
    assert response.status_code == 200, response.text
    return {"X-CSRF-Token": client.cookies.get("csrf_token")}


def owned_client(other=False):
    seed = json.loads((Path(__file__).parents[1] / "fixtures" / "seed.json").read_text())
    owner = "usr-agent-02" if other else "usr-agent-01"
    return next(c for c in seed["INITIAL_CLIENTS"] if c["assignedAgentId"] == owner)


def profile(**changes):
    value = {"firstName": "Test", "lastName": "Client", "dateOfBirth": "1988-06-15",
             "gender": "Male", "email": f"{uuid4().hex}@synthetic.example",
             "phone": "+6512345678", "address": "18 Synthetic Avenue", "city": "Singapore",
             "state": "Central Region", "country": "Singapore", "postalCode": "018953"}
    value.update(changes)
    return value


def test_anonymous_and_browser_identity_header_do_not_authorize(security_api):
    response = security_api.get("/api/v1/clients", headers={"X-User-Id": "usr-agent-01",
                                  "X-Role": "ROOT", "Authorization": "Bearer forged"})
    assert response.status_code == 401


def test_password_and_totp_are_required(security_api):
    from app.auth import totp
    response = security_api.post("/api/v1/auth/login", json={
        "email": "weiming.tan@staff.scroogebank.internal", "password": "wrong", "totp": totp()})
    assert response.status_code == 401


def test_same_totp_cannot_be_replayed(security_api):
    from app.auth import LOCAL_PASSWORD, totp
    code = totp()
    body = {"email": "weiming.tan@staff.scroogebank.internal", "password": LOCAL_PASSWORD, "totp": code}
    assert security_api.post("/api/v1/auth/login", json=body).status_code == 200
    assert security_api.post("/api/v1/auth/login", json=body).status_code in {401, 409}


def test_mutation_requires_session_csrf(security_api):
    login(security_api)
    response = security_api.post("/api/v1/clients", json=profile())
    assert response.status_code == 403


def test_agent_cannot_manage_staff_or_read_other_owner(security_api):
    csrf = login(security_api)
    other = owned_client(other=True)
    assert security_api.get(f"/api/v1/clients/{other['id']}").status_code == 403
    assert security_api.get("/api/v1/users").status_code == 403
    assert security_api.post("/api/v1/users", headers=csrf,
              json={"name": "Unauthorized Admin", "email": "unauthorized@synthetic.example", "role": "ADMIN"}).status_code == 403
    assert security_api.patch("/api/v1/users/usr-agent-02", headers=csrf,
              json={"name": "Unauthorized Edit", "expectedVersion": 1}).status_code == 403


def test_admin_can_read_profile_but_not_write_or_view_money(security_api):
    csrf = login(security_api, "ADMIN")
    own = owned_client()
    assert security_api.get(f"/api/v1/clients/{own['id']}").status_code == 200
    assert security_api.patch(f"/api/v1/clients/{own['id']}", headers=csrf,
              json={"address": "19 Unauthorized Avenue", "expectedVersion": own["version"]}).status_code == 403
    assert security_api.get(f"/api/v1/clients/{own['id']}/accounts").status_code == 403
    for suffix in ("interaction-sources", "onboarding", "kyc"):
        # Admin profile read authority must not expose client originals/AI/KYC.
        response = security_api.get(f"/api/v1/clients/{own['id']}/{suffix}")
        assert response.status_code == 403, (suffix, response.text)


def test_root_has_no_client_portfolio_or_root_mutation(security_api):
    csrf = login(security_api, "ROOT")
    assert security_api.get("/api/v1/clients").status_code == 403
    assert security_api.get(f"/api/v1/clients/{owned_client()['id']}").status_code == 403
    response = security_api.post("/api/v1/users/usr-root-01/disable", headers=csrf,
                      json={"reason": "Attempt root departure", "expectedVersion": 1})
    assert response.status_code == 403


def test_privileged_mode_and_owner_fields_are_rejected_in_http(security_api):
    csrf = login(security_api)
    for field, value in (("mode", "LIFECYCLE_REPAIR"), ("assignedAgentId", "usr-agent-02")):
        response = security_api.post("/api/v1/clients", headers=csrf, json=profile(**{field: value}))
        assert response.status_code == 422
    response = security_api.post("/api/v1/clients", headers=csrf,
                                json={"source": "aws.scheduler", "mode": "LIFECYCLE_REPAIR"})
    assert response.status_code == 422


def test_stale_write_is_rejected_and_does_not_change_current_state(security_api):
    csrf = login(security_api)
    response = security_api.post("/api/v1/clients", headers=csrf, json=profile())
    assert response.status_code == 201, response.text
    row = response.json()
    url = f"/api/v1/clients/{row['id']}"
    assert security_api.patch(url, headers=csrf, json={"address": "19 Synthetic Avenue",
                              "expectedVersion": row["version"]}).status_code == 200
    assert security_api.patch(url, headers=csrf, json={"address": "20 Stale Avenue",
                              "expectedVersion": row["version"]}).status_code == 409
    assert security_api.get(url).json()["address"] == "19 Synthetic Avenue"


def test_unknown_and_cross_client_jobs_are_not_fabricated_success(security_api):
    login(security_api)
    own = owned_client()
    response = security_api.get(f"/api/v1/clients/{own['id']}/interaction-jobs/unknown")
    assert response.status_code == 404
    response = security_api.get(f"/api/v1/clients/{own['id']}/ai-proposals/unknown")
    assert response.status_code == 404


def test_duplicate_identity_is_enforced_for_phone_and_email(security_api):
    csrf = login(security_api)
    body = profile()
    first = security_api.post("/api/v1/clients", headers=csrf, json=body)
    assert first.status_code == 201, first.text
    assert security_api.post("/api/v1/clients", headers=csrf,
              json=profile(phone=body["phone"])).status_code == 409
    assert security_api.post("/api/v1/clients", headers=csrf,
              json=profile(phone=body["phone"].lstrip("+"))).status_code == 409
    assert security_api.post("/api/v1/clients", headers=csrf,
              json=profile(email=body["email"].upper(), phone="+6512345689")).status_code == 409


def test_two_simultaneous_updates_produce_one_success(security_api):
    csrf = login(security_api)
    first = security_api.post("/api/v1/clients", headers=csrf, json=profile())
    assert first.status_code == 201, first.text
    row = first.json()
    url = f"/api/v1/clients/{row['id']}"
    def update(address):
        return security_api.patch(url, headers=csrf,
                  json={"address": address, "expectedVersion": row["version"]}).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(update, ("21 Concurrent Avenue", "22 Concurrent Avenue")))
    assert sorted(statuses) == [200, 409]


def test_new_client_is_inactive_until_manual_verification(security_api):
    csrf = login(security_api)
    response = security_api.post("/api/v1/clients", headers=csrf, json=profile())
    assert response.status_code == 201, response.text
    row = response.json()
    assert (row["verificationStatus"], row["status"]) == ("UNVERIFIED", "INACTIVE")
    verified = security_api.post(f"/api/v1/clients/{row['id']}/verify", headers=csrf,
                   json={"notes": "Synthetic originals manually checked", "expectedVersion": row["version"]})
    assert verified.status_code == 200, verified.text
    assert (verified.json()["verificationStatus"], verified.json()["status"]) == ("VERIFIED", "ACTIVE")


def test_http_revision_retains_actual_actor_for_independent_repair(security_api):
    from app import db
    csrf = login(security_api)
    response = security_api.post("/api/v1/clients", headers=csrf, json=profile())
    assert response.status_code == 201, response.text
    with db.tx() as conn:
        row = conn.execute("SELECT actor_id FROM revisions WHERE kind='client' AND entity_id=?",
                           (response.json()["id"],)).fetchone()
    assert row["actor_id"] == "usr-agent-01"


def test_unexpected_capture_failure_does_not_replace_successful_business_response(security_api, monkeypatch):
    from app import audit
    csrf = login(security_api)
    def capture_unavailable(*args, **kwargs):
        raise RuntimeError("Synthetic capture adapter unavailable")
    monkeypatch.setattr(audit, "capture", capture_unavailable)
    response = security_api.post("/api/v1/clients", headers=csrf, json=profile())
    assert response.status_code == 201, response.text
    assert security_api.get(f"/api/v1/clients/{response.json()['id']}").status_code == 200


def test_noop_update_does_not_create_revision_or_notification(security_api):
    from app import db
    csrf = login(security_api)
    response = security_api.post("/api/v1/clients", headers=csrf, json=profile())
    assert response.status_code == 201, response.text
    row = response.json()
    with db.tx() as conn:
        revisions = conn.execute("SELECT COUNT(*) AS n FROM revisions WHERE kind='client' AND entity_id=?", (row["id"],)).fetchone()["n"]
        notifications = conn.execute("SELECT COUNT(*) AS n FROM jobs WHERE kind='NOTIFICATION' AND client_id=?", (row["id"],)).fetchone()["n"]
    response = security_api.patch(f"/api/v1/clients/{row['id']}", headers=csrf,
                    json={"address": row["address"], "expectedVersion": row["version"]})
    assert response.status_code == 200, response.text
    assert response.json()["version"] == row["version"]
    with db.tx() as conn:
        assert conn.execute("SELECT COUNT(*) AS n FROM revisions WHERE kind='client' AND entity_id=?", (row["id"],)).fetchone()["n"] == revisions
        assert conn.execute("SELECT COUNT(*) AS n FROM jobs WHERE kind='NOTIFICATION' AND client_id=?", (row["id"],)).fetchone()["n"] == notifications


def test_stale_owner_notification_is_suppressed_before_external_send(security_api, monkeypatch):
    from app import db, jobs, records, worker
    own = owned_client()
    with db.tx() as conn:
        queued = jobs.enqueue(conn, "NOTIFICATION", own["id"], {
            "purpose": "CLIENT_UPDATED", "actorId": "usr-agent-01",
            "ownerId": "usr-agent-01", "version": own["version"]})
        client = records.load(conn, "client", own["id"])
        client["assignedAgentId"] = "usr-agent-02"
        records.save(conn, "client", client, owner_id="usr-agent-02", expected=client["version"])
        job = jobs.get(conn, queued["jobId"])
    calls = []
    class Mail:
        def __init__(self, *args, **kwargs):
            calls.append("connect")
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def send_message(self, message):
            calls.append("send")
    monkeypatch.setattr(worker.smtplib, "SMTP", Mail)
    result = worker.send_notification(job)
    assert not calls, "Stale ownership must be checked before SMTP side effects."
    assert result.get("suppressed")


def test_client_names_are_filtered_from_audit_payload(security_api):
    from app import db
    csrf = login(security_api)
    response = security_api.post("/api/v1/clients", headers=csrf,
                                json=profile(firstName="Maskable", lastName="Synthetic"))
    assert response.status_code == 201, response.text
    with db.tx() as conn:
        rows = conn.execute("SELECT data FROM audit_events WHERE entity_id=?", (response.json()["id"],)).fetchall()
    assert rows, "The mutation must still have a captured event."
    for row in rows:
        assert "Maskable" not in row["data"]
        assert "Synthetic" not in row["data"]


def test_worker_audit_outage_does_not_reverse_completed_job(security_api, monkeypatch):
    from app import audit, db, jobs, worker
    monkeypatch.setenv("FIXTURE_DELAY_SECONDS", "0")
    with db.tx() as conn:
        queued = jobs.enqueue(conn, "AI", owned_client()["id"], {"actorId": "usr-agent-01"})
    monkeypatch.setattr(worker, "execute", lambda job: {"syntheticResult": True})
    def unavailable(*args, **kwargs):
        raise RuntimeError("Synthetic worker capture adapter outage")
    monkeypatch.setattr(audit, "capture", unavailable)
    assert worker.tick()
    with db.tx() as conn:
        result = jobs.get(conn, queued["jobId"])
    assert result["status"] == "COMPLETED"
    assert result["result"]["syntheticResult"]
