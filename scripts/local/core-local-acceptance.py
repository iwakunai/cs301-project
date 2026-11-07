"""Core workflow acceptance in disposable stores; never resets the demo database.

Run with the project's Python environment. Receipts identify controlled fault
injections separately from real HTTP operations. UI/screenshots are root-owned.
"""
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
import hashlib
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from fastapi.testclient import TestClient


@contextmanager
def isolated():
    with TemporaryDirectory(prefix="scrooge-core-acceptance-") as temporary:
        with patch.dict(os.environ, {"APP_ENV": "local", "DATABASE_URL": "",
            "SQLITE_PATH": str(Path(temporary) / "test.db"),
            "OBJECT_ROOT": str(Path(temporary) / "objects"),
            "SEED_PROFILE": "regression", "DAILY_IMPORT_ENABLED": "0"}):
            from app.main import app
            from app import storage
            with patch.object(storage, "ROOT", Path(temporary) / "objects"):
                with TestClient(app) as client:
                    yield client


def login(client, role="AGENT"):
    from app.auth import totp, LOCAL_PASSWORD
    addresses = {"AGENT": "weiming.tan@staff.scroogebank.internal",
        "ADMIN": "marcus.lee@staff.scroogebank.internal", "ROOT": "jane.root@staff.scroogebank.internal"}
    response = client.post("/api/v1/auth/login", json={"email": addresses[role],
        "password": LOCAL_PASSWORD, "totp": totp()})
    expect(response, 200)
    return {"X-CSRF-Token": client.cookies.get("csrf_token")}


def expect(response, status, code=None):
    if response.status_code != status:
        raise AssertionError(f"Expected HTTP {status}, got {response.status_code}: {response.text[:1000]}")
    if code and response.json().get("detail", {}).get("code") != code:
        raise AssertionError(f"Expected {code}: {response.text[:1000]}")
    return response.json()


def profile(**changes):
    value = {"firstName": "Acceptance", "lastName": "Client", "dateOfBirth": "1990-04-15",
        "gender": "Female", "email": "core.acceptance@example.test", "phone": "+6590123456",
        "address": "20 Acceptance Lane", "city": "Singapore", "state": "Singapore",
        "country": "Singapore", "postalCode": "018888"}
    return {**value, **changes}


def staff_lifecycle(client):
    headers = login(client, "ROOT")
    admin = expect(client.post("/api/v1/users", headers=headers,
        json={"name": "Acceptance Administrator", "email": "new.admin@example.test", "role": "ADMIN"}), 201)
    expect(client.post("/api/v1/users", headers=headers,
        json={"name": "Wrong Direct Agent", "email": "wrong.agent@example.test", "role": "AGENT"}), 403)
    changed = expect(client.patch(f"/api/v1/users/{admin['id']}", headers=headers,
        json={"name": "Updated Administrator", "expectedVersion": admin["version"]}), 200)
    expect(client.patch(f"/api/v1/users/{admin['id']}", headers=headers,
        json={"name": "Stale Administrator", "expectedVersion": admin["version"]}), 409)
    expect(client.post(f"/api/v1/users/{admin['id']}/disable", headers=headers,
        json={"reason": "Acceptance departure", "expectedVersion": changed["version"]}), 200)
    expect(client.post("/api/v1/users/usr-root-01/disable", headers=headers,
        json={"reason": "Forbidden root departure", "expectedVersion": 1}), 403)
    return {"operations": "Root create/update/disable Administrator; wrong responsibility/root mutation/stale version denied"}


def departure_reassignment(client):
    from app import db, records
    headers = login(client, "ADMIN")
    with db.tx() as conn:
        user = records.load(conn, "user", "usr-agent-01")
        before = [x["id"] for x in records.list_records(conn, "client") if x["assignedAgentId"] == user["id"] and x["status"] != "DELETED"]
        conn.execute("INSERT INTO sessions(digest,user_id,csrf,expires_at) VALUES(?,?,?,?)",
            (hashlib.sha256(b"retained-acceptance-session").hexdigest(), user["id"], "test-csrf", int(time.time()) + 300))
    expect(client.post("/api/v1/users/usr-agent-01/disable", headers=headers,
        json={"reason": "Acceptance departure", "expectedVersion": user["version"]}), 422, "REASSIGN_REQUIRED")
    body = expect(client.post("/api/v1/users/usr-agent-01/disable", headers=headers,
        json={"reason": "Acceptance departure", "expectedVersion": user["version"], "reassignToUserId": "usr-agent-02"}), 200)
    with db.tx() as conn:
        if any(records.load(conn, "client", key)["assignedAgentId"] != "usr-agent-02" for key in before):
            raise AssertionError("Client ownership did not move atomically")
        if conn.execute("SELECT COUNT(*) AS n FROM sessions WHERE user_id=?", (user["id"],)).fetchone()["n"]:
            raise AssertionError("Disabled Agent still has a stored session")
    return {"reassigned": body["reassignedCount"], "sessionsRevoked": True}


def client_validation(client):
    headers = login(client)
    for changes, code in [({"dateOfBirth": "2020-01-01"}, "INVALID_AGE"),
        ({"dateOfBirth": "1900-01-01"}, "INVALID_AGE"),
        ({"firstName": "Bad7"}, "INVALID_NAME"), ({"postalCode": "1234"}, "INVALID_POSTAL_CODE")]:
        expect(client.post("/api/v1/clients", headers=headers, json=profile(**changes)), 422, code)
    first = expect(client.post("/api/v1/clients", headers=headers, json=profile()), 201)
    if (first["verificationStatus"], first["status"]) != ("UNVERIFIED", "INACTIVE"):
        raise AssertionError("New client was activated without manual verification")
    expect(client.post("/api/v1/clients", headers=headers,
        json=profile(email="different@example.test", phone="6590123456")), 409)
    expect(client.post("/api/v1/clients", headers=headers,
        json=profile(email="CORE.ACCEPTANCE@EXAMPLE.TEST", phone="+6590123457")), 409)
    return {"validatedCases": 7, "newClientInactive": True}


def account_lifecycle(client):
    from app import db, records
    headers = login(client)
    item = expect(client.post("/api/v1/clients", headers=headers, json=profile()), 201)
    account_input = {"accountType": "CHECKING", "currency": "SGD", "branch": "Acceptance Branch", "initialDepositDecimal": "100.00"}
    expect(client.post(f"/api/v1/clients/{item['id']}/accounts", headers=headers, json=account_input), 422, "VERIFY_FIRST")
    item = expect(client.post(f"/api/v1/clients/{item['id']}/verify", headers=headers,
        json={"notes": "Manual synthetic originals check", "expectedVersion": item["version"]}), 200)
    account = expect(client.post(f"/api/v1/clients/{item['id']}/accounts", headers=headers, json=account_input), 201)
    if account["balanceDecimal"] != "0.00" or not account["isStaleSnapshot"]:
        raise AssertionError("Initial deposit incorrectly became authoritative money")
    reason = {"reason": "Acceptance account closure", "expectedVersion": account["version"]}
    expect(client.post(f"/api/v1/accounts/{account['id']}/close", headers=headers, json=reason), 422, "STALE_BALANCE")
    expect(client.request("DELETE", f"/api/v1/clients/{item['id']}", headers=headers,
        json={"reason": "Acceptance soft deletion", "expectedVersion": item["version"]}), 422, "OPEN_ACCOUNTS")
    # Controlled SQL injection models an authoritative source balance; it is not a browser money action.
    with db.tx() as conn:
        row = records.load(conn, "account", account["id"])
        row.update(isStaleSnapshot=False, snapshotTimestamp=datetime.now(timezone.utc).isoformat(), balanceDecimal="1.00")
        records.save(conn, "account", row, expected=row["version"])
    reason["expectedVersion"] = row["version"]
    expect(client.post(f"/api/v1/accounts/{account['id']}/close", headers=headers, json=reason), 422, "NONZERO_BALANCE")
    with db.tx() as conn:
        row = records.load(conn, "account", account["id"]); row["balanceDecimal"] = "0.00"
        records.save(conn, "account", row, expected=row["version"])
    reason["expectedVersion"] = row["version"]
    expect(client.post(f"/api/v1/accounts/{account['id']}/close", headers=headers, json=reason), 200)
    expect(client.request("DELETE", f"/api/v1/clients/{item['id']}", headers=headers,
        json={"reason": "Acceptance soft deletion", "expectedVersion": item["version"]}), 200)
    retained = expect(client.get(f"/api/v1/clients/{item['id']}"), 200)
    if retained["status"] != "DELETED": raise AssertionError("Soft deletion did not retain the client")
    return {"steps": "unverified denial → manual verify → account → stale/nonzero denial → controlled fresh zero → closure → retained soft deletion", "controlledSourceBalanceInjection": True}


def source_integrity(client):
    from app import imports
    day = "2026-10-07"; data = b'{"schemaVersion":1}'
    manifest = {"schemaVersion": 1, "sizeBytes": len(data), "version": day,
        "downloadUrl": f"http://source:8001/objects/{day}/{day}", "sha256": hashlib.sha256(data).hexdigest()}
    class Reply:
        def __init__(self, body=None, content=None): self.body, self.content = body, content
        def json(self): return self.body
        def raise_for_status(self): pass
    class HTTP:
        def __init__(self, *args, **kwargs):
            if kwargs.get("follow_redirects") is not False: raise AssertionError("Redirects allowed")
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def get(self, url): return Reply(body=manifest) if "/exports/" in url else Reply(content=data)
    with patch.dict(os.environ, {"SOURCE_URL": "http://source:8001"}), patch.object(imports.httpx, "Client", HTTP):
        imports.fetch_manifest({"payload": {"date": day}})
        for change in [{"sha256": "bad-digest"}, {"sizeBytes": 1}, {"downloadUrl": "http://private-intranet/credentials"}]:
            prior = dict(manifest); manifest.update(change)
            try: imports.fetch_manifest({"payload": {"date": day}})
            except ValueError: pass
            else: raise AssertionError(f"Source tampering accepted: {change}")
            manifest.clear(); manifest.update(prior)
    return {"hashSizeURLFailuresRejected": True, "httpTransport": "controlled server responses; not live source"}


def audit_import_requirements(client):
    from app import audit, db, records
    context = {"actor": {"id": "usr-admin-01", "name": "Acceptance Administrator", "role": "ADMIN"}, "revisions": []}
    token = records.request_context.set(context)
    try:
        with db.tx() as conn:
            records.save(conn, "import", {"id": "audit-import-acceptance", "version": 1,
                "status": "PARTIAL", "startedAt": "2026-10-07T02:00:00Z", "completedAt": "2026-10-07T02:00:01Z",
                "acceptedCount": 2, "rejectedCount": 1, "totalRecordsProcessed": 3,
                "rejectionDetails": [{"recordRef": "3", "reason": "Invalid transaction"}]})
        audit.capture_revisions(context["revisions"], "IMPORT_COMPLETED")
    finally: records.request_context.reset(token)
    with db.tx() as conn:
        event = json.loads(conn.execute("SELECT data FROM audit_events WHERE entity_id=?", ("audit-import-acceptance",)).fetchone()["data"])
    required = {"startedAt", "completedAt", "acceptedCount", "rejectedCount", "totalRecordsProcessed", "rejectionDetails"}
    present = set(event) | set(event.get("processing", {}))
    missing = sorted(required - present)
    if missing:
        raise AssertionError("Protected audit lacks F3 required metadata: " + ", ".join(missing))
    return {"protectedImportMetadata": True}


def audit_actual_import_worker(client):
    from app import db, jobs, records, worker
    # Real durable job/worker/domain/audit path, with a deterministic source transport.
    day = datetime.now(timezone.utc).date().isoformat()
    fixture = json.loads((ROOT / "backend/fixtures/source.json").read_text(encoding="utf-8"))
    for balance in fixture["balances"]: balance["snapshotTimestamp"] = day + "T00:00:00+00:00"
    document = {"schemaVersion": 1, "exportDate": day, **fixture}
    raw = json.dumps(document).encode()
    manifest = {"version": day, "sha256": hashlib.sha256(raw).hexdigest()}
    with db.tx() as conn:
        records.save(conn, "import", {"id": "worker-import-acceptance", "version": 1,
            "status": "PENDING", "startedAt": records.now()})
        queued = jobs.enqueue(conn, "IMPORT", None, {"runId": "worker-import-acceptance", "date": day})
    with patch.object(worker.imports, "fetch_manifest", return_value=(manifest, raw)), patch.dict(os.environ, {"WORKER_KINDS": "IMPORT"}):
        if not worker.tick(): raise AssertionError("Import worker did not claim the genuine queued job")
    with db.tx() as conn:
        job = jobs.get(conn, queued["jobId"])
        if job["status"] != "COMPLETED": raise AssertionError(f"Import job failed: {job}")
        run = records.load(conn, "import", "worker-import-acceptance")
        events = [json.loads(row["data"]) for row in conn.execute("SELECT data FROM audit_events").fetchall()]
    events = [event for event in events if event["action"] == "IMPORT_COMPLETED"]
    if not events: raise AssertionError("Real import worker completion missing from audit")
    metadata = events[-1].get("processing", events[-1].get("importProcessing", {}))
    required = {"acceptedCount", "rejectedCount", "totalRecordsProcessed", "startedAt", "completedAt", "status"}
    missing = sorted(required - metadata.keys())
    if missing: raise AssertionError("Real worker audit lacks F3 metadata: " + ", ".join(missing))
    for key in required:
        if metadata[key] != run[key]: raise AssertionError(f"Audit does not reflect committed import {key}")
    return {"workerPath": "queued IMPORT → real tick → domain commit → independent protected audit", "sourceTransport": "controlled fixture bytes", "acceptedCount": run["acceptedCount"]}


def main():
    if "--runtime-only" in sys.argv:
        return runtime()
    cases = [staff_lifecycle, departure_reassignment, client_validation, account_lifecycle,
        source_integrity, audit_import_requirements, audit_actual_import_worker]
    receipt = {"timestamp": datetime.now(timezone.utc).isoformat(), "scope": "isolated actual HTTP/Core and controlled source/audit fault cases",
        "database": "disposable SQLite, not live PostgreSQL", "ui": "not inspected by this script", "cases": []}
    for case in cases:
        started = time.monotonic()
        try:
            with isolated() as client: details = case(client)
            entry = {"case": case.__name__, "status": "PASS", "details": details}
        except Exception as exc:
            entry = {"case": case.__name__, "status": "FAIL", "error": str(exc)}
        entry["seconds"] = round(time.monotonic() - started, 3)
        receipt["cases"].append(entry)
        print(json.dumps(entry))
    destination = ROOT / "docs/archive/local-acceptance/Core-Receipt.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    return 1 if any(case["status"] == "FAIL" for case in receipt["cases"]) else 0


def runtime():
    """Live local PostgreSQL HTTP acceptance; creates one labelled test staff record.

    Existing demo clients, models and assigned Agents are not modified. The new
    staff record is retained disabled, as required by soft-deletion policy.
    """
    import httpx
    from app.auth import LOCAL_PASSWORD, totp
    receipt = {"timestamp": datetime.now(timezone.utc).isoformat(),
        "scope": "live localhost HTTP and independent source; PostgreSQL",
        "ui": "not inspected by this script", "cases": []}
    with httpx.Client(base_url="http://127.0.0.1:8000", timeout=15, follow_redirects=False) as client:
        health = expect(client.get("/health"), 200)
        if health.get("environment") != "local" or health.get("database") != "postgresql":
            raise RuntimeError("Runtime acceptance only supports the confirmed local PostgreSQL instance")
        for role, email in [("ADMIN", "marcus.lee@staff.scroogebank.internal"), ("ROOT", "jane.root@staff.scroogebank.internal")]:
            client.cookies.clear()
            expect(client.post("/api/v1/auth/login", json={"email": email, "password": LOCAL_PASSWORD, "totp": totp()}), 200)
            headers = {"X-CSRF-Token": client.cookies.get("csrf_token")}
            if role == "ADMIN":
                suffix = str(int(time.time()))
                item = expect(client.post("/api/v1/users", headers=headers,
                    json={"name": "Local Acceptance Agent", "email": f"acceptance.agent.{suffix}@example.test", "role": "AGENT"}), 201)
                updated = expect(client.patch(f"/api/v1/users/{item['id']}", headers=headers,
                    json={"name": "Local Acceptance Agent Updated", "expectedVersion": item["version"]}), 200)
                expect(client.patch(f"/api/v1/users/{item['id']}", headers=headers,
                    json={"name": "Rejected Stale Name", "expectedVersion": item["version"]}), 409)
                expect(client.post(f"/api/v1/users/{item['id']}/disable", headers=headers,
                    json={"reason": "Completed local acceptance check", "expectedVersion": updated["version"]}), 200)
                expect(client.post("/api/v1/users", headers=headers,
                    json={"name": "Rejected Administrator", "email": f"rejected.admin.{suffix}@example.test", "role": "ADMIN"}), 403)
                audit = expect(client.get("/api/v1/audit-events", params={"limit": 100}), 200)
                matching = [event for event in audit["items"] if event["entityId"] == item["id"]]
                if not matching: raise AssertionError("Live staff mutation missing from protected audit")
                receipt["cases"].append({"case": "live_admin_staff_lifecycle", "status": "PASS",
                    "retainedDisabledTestAgentId": item["id"], "auditEventCount": len(matching), "reassignedDemoClients": 0})
                runs = expect(client.get("/api/v1/import-runs", params={"limit": 100}), 200)
                receipt["cases"].append({"case": "live_existing_import_status", "status": "PASS",
                    "observedRuns": [{"id": run["id"], "status": run["status"], "accepted": run["acceptedCount"], "rejected": run["rejectedCount"]} for run in runs["items"]]})
            else:
                expect(client.post("/api/v1/users/usr-root-01/disable", headers=headers,
                    json={"reason": "Forbidden root test", "expectedVersion": 1}), 403)
                expect(client.get("/api/v1/clients"), 403)
                expect(client.get("/api/v1/audit-events"), 403)
                receipt["cases"].append({"case": "live_root_scope", "status": "PASS", "rootMutationClientAndAuditAccessDenied": True})
            expect(client.post("/api/v1/auth/logout", headers=headers), 200)
    with httpx.Client(base_url="http://127.0.0.1:8001", timeout=10, follow_redirects=False) as source:
        day = (datetime.now(timezone.utc) + timedelta(hours=8) - timedelta(days=1)).date().isoformat()
        manifest = expect(source.get(f"/exports/{day}"), 200)
        path = urlparse(manifest["downloadUrl"]).path
        if path != f"/objects/{day}/{day}": raise AssertionError("Unexpected independent source object path")
        data = source.get(path); data.raise_for_status()
        if len(data.content) != manifest["sizeBytes"] or hashlib.sha256(data.content).hexdigest() != manifest["sha256"]:
            raise AssertionError("Actual source content does not match manifest")
        document = data.json()
        receipt["cases"].append({"case": "live_source_manifest_bytes", "status": "PASS", "sizeBytes": len(data.content),
            "sha256": manifest["sha256"], "transactionCount": len(document["transactions"]), "balanceCount": len(document["balances"]), "provider": manifest["provider"]})
    destination = ROOT / "docs/archive/local-acceptance/Core-Runtime-Receipt.json"
    destination.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__": raise SystemExit(main())
