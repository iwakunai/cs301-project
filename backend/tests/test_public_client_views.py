"""Public DTO and financial-guard regressions on disposable authenticated stores."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from app import db, records
from test_security import security_api, login, owned_client, profile


def assert_public_profile(value):
    assert value["id"] and value["version"] >= 1
    assert value["assignedAgentName"]
    assert {"assignedAgentId", "approvedOnboardingFacts", "internalFutureField"}.isdisjoint(value)


@pytest.mark.parametrize("role", ["AGENT", "ADMIN"])
def test_profile_list_detail_allowlist_omits_unknown_storage_fields(security_api, role):
    client_id = owned_client()["id"]
    with db.tx() as conn:
        row = records.load(conn, "client", client_id)
        row["internalFutureField"] = "internal-sentinel"
        records.save(conn, "client", row, expected=row["version"])
    login(security_api, role)
    detail = security_api.get(f"/api/v1/clients/{client_id}")
    assert detail.status_code == 200, detail.text
    assert_public_profile(detail.json())
    listed = security_api.get("/api/v1/clients", params={"pageSize": 100})
    assert listed.status_code == 200, listed.text
    assert_public_profile(next(row for row in listed.json()["items"] if row["id"] == client_id))
    assert "internal-sentinel" not in detail.text + listed.text


def test_create_replay_update_noop_verify_all_project_public_profiles(security_api):
    csrf = login(security_api)
    headers = {**csrf, "Idempotency-Key": "public-client-test"}
    data = profile()
    created = security_api.post("/api/v1/clients", json=data, headers=headers)
    assert created.status_code == 201, created.text
    original = created.json()
    assert_public_profile(original)
    with db.tx() as conn:
        cached = conn.execute("SELECT id,response FROM idempotency").fetchone()
        response = json.loads(cached["response"])
        response["internalFutureField"] = "legacy-cached-sentinel"
        conn.execute("UPDATE idempotency SET response=? WHERE id=?", (json.dumps(response), cached["id"]))
    replay = security_api.post("/api/v1/clients", json=data, headers=headers)
    assert replay.status_code == 201, replay.text
    assert_public_profile(replay.json())
    assert replay.json()["id"] == original["id"]
    path = f"/api/v1/clients/{original['id']}"
    updated = security_api.patch(path, headers=csrf,
        json={"firstName": "Updated", "expectedVersion": original["version"]})
    assert updated.status_code == 200, updated.text
    assert_public_profile(updated.json())
    unchanged = security_api.patch(path, headers=csrf,
        json={"firstName": "Updated", "expectedVersion": updated.json()["version"]})
    assert unchanged.status_code == 200, unchanged.text
    assert_public_profile(unchanged.json())
    assert unchanged.json()["version"] == updated.json()["version"]
    verified = security_api.post(path + "/verify", headers=csrf,
        json={"reason": "Checked original evidence", "expectedVersion": unchanged.json()["version"]})
    assert verified.status_code == 200, verified.text
    assert_public_profile(verified.json())
    with db.tx() as conn:
        stored = records.load(conn, "client", original["id"])
        assert stored["assignedAgentId"] == "usr-agent-01"


def test_idempotency_replay_still_checks_current_owner(security_api):
    csrf = login(security_api)
    data = profile()
    headers = {**csrf, "Idempotency-Key": "reassigned-client-test"}
    created = security_api.post("/api/v1/clients", json=data, headers=headers)
    assert created.status_code == 201, created.text
    with db.tx() as conn:
        row = records.load(conn, "client", created.json()["id"])
        row.update(assignedAgentId="usr-agent-02", assignedAgentName="Other Agent")
        records.save(conn, "client", row, expected=row["version"])
    replay = security_api.post("/api/v1/clients", json=data, headers=headers)
    assert replay.status_code == 403, replay.text
    assert replay.json()["detail"]["code"] == "FORBIDDEN_OWNERSHIP"


def create_account_record(client_id):
    with db.tx() as conn:
        account = {"id": "dto-guard-account", "clientId": client_id, "version": 1,
            "accountNumber": "SYN-GUARD", "status": "ACTIVE", "currency": "SGD",
            "balanceDecimal": "0.00", "balanceFormatted": "0.00 SGD",
            "snapshotTimestamp": records.now(), "isStaleSnapshot": False}
        records.save(conn, "account", account, client_id=client_id)
    return account


def test_transaction_projection_preserves_filter_paging_and_parent_denial(security_api):
    client_id = owned_client()["id"]
    account = create_account_record(client_id)
    with db.tx() as conn:
        for index in range(3):
            row = {"id": f"source-ref-{index}", "referenceId": f"source-ref-{index}",
                "clientId": client_id, "accountId": account["id"], "type": "CREDIT",
                "status": "POSTED", "description": "Synthetic deposit", "amountDecimal": "12.34",
                "currency": "SGD", "amountFormatted": "12.34 SGD", "bookingDate": "2026-10-12",
                "valueDate": "2026-10-13", "snapshotTimestamp": records.now(),
                "internalFutureField": "never-return-this"}
            records.save(conn, "transaction", row, client_id=client_id)
    login(security_api)
    path = f"/api/v1/accounts/{account['id']}/transactions"
    first = security_api.get(path, params={"limit": 1, "type": "CREDIT", "status": "POSTED"})
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["total"] == 3 and body["nextCursor"] == "1"
    row = body["items"][0]
    assert set(row) == {"referenceId", "type", "status", "description", "amountDecimal",
        "currency", "amountFormatted", "bookingDate", "valueDate"}
    assert row["bookingDate"] != row["valueDate"]
    second = security_api.get(path, params={"limit": 1, "cursor": body["nextCursor"]})
    assert second.json()["items"][0]["referenceId"] != row["referenceId"]
    login(security_api, second=True)
    assert security_api.get(path).status_code == 403
    login(security_api, "ADMIN")
    assert security_api.get(path).status_code == 403


@pytest.mark.parametrize("change,code", [
    ({"balanceDecimal": "0.01"}, "NONZERO_BALANCE"),
    ({"balanceDecimal": "-0.01"}, "NONZERO_BALANCE"),
    ({"isStaleSnapshot": True}, "STALE_BALANCE"),
    ({"snapshotTimestamp": (datetime.now(timezone.utc)-timedelta(hours=25)).isoformat()}, "STALE_BALANCE"),
    ({"pending": True}, "PENDING_TRANSACTIONS"),
])
def test_account_closure_preserves_financial_guards(security_api, change, code):
    client_id = owned_client()["id"]
    account = create_account_record(client_id)
    with db.tx() as conn:
        account.update({key: value for key, value in change.items() if key != "pending"})
        records.save(conn, "account", account, expected=account["version"])
        if change.get("pending"):
            records.save(conn, "transaction", {"id": "pending-guard", "accountId": account["id"],
                "clientId": client_id, "status": "PENDING"}, client_id=client_id)
    csrf = login(security_api)
    response = security_api.post(f"/api/v1/accounts/{account['id']}/close", headers=csrf,
        json={"reason": "Client requested closure", "expectedVersion": account["version"]})
    assert response.status_code == 422, response.text
    assert response.json()["detail"]["code"] == code
    with db.tx() as conn:
        assert records.load(conn, "account", account["id"])["status"] == "ACTIVE"


def test_delete_blocks_open_account_and_retains_closed_history(security_api):
    csrf = login(security_api)
    created = security_api.post("/api/v1/clients", json=profile(), headers=csrf).json()
    account = create_account_record(created["id"])
    path = f"/api/v1/clients/{created['id']}"
    command = {"reason": "Client requested relationship closure", "expectedVersion": created["version"]}
    refused = security_api.request("DELETE", path, json=command, headers=csrf)
    assert refused.status_code == 422, refused.text
    assert refused.json()["detail"]["code"] == "OPEN_ACCOUNTS"
    closed = security_api.post(f"/api/v1/accounts/{account['id']}/close", headers=csrf,
        json={"reason": "Client requested closure", "expectedVersion": account["version"]})
    assert closed.status_code == 200, closed.text
    deleted = security_api.request("DELETE", path, json=command, headers=csrf)
    assert deleted.status_code == 200, deleted.text
    assert security_api.get(path).json()["status"] == "DELETED"
    assert security_api.get(f"/api/v1/accounts/{account['id']}").json()["status"] == "CLOSED"
    repeated = security_api.request("DELETE", path, json=command, headers=csrf)
    assert repeated.status_code == 409 and repeated.json()["detail"]["code"] == "CLIENT_DELETED"
    with db.tx() as conn:
        assert records.load(conn, "client", created["id"])["assignedAgentId"] == "usr-agent-01"
        revision = conn.execute("SELECT after_data FROM revisions WHERE kind='client' AND entity_id=? ORDER BY created_at DESC", (created["id"],)).fetchone()
        assert json.loads(revision["after_data"])["status"] == "DELETED"
        jobs = conn.execute("SELECT payload FROM jobs WHERE kind='NOTIFICATION' AND client_id=?", (created["id"],)).fetchall()
        assert "CLIENT_DELETED" in [json.loads(job["payload"])["purpose"] for job in jobs]
