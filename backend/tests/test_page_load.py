"""Statement counts for page loads: lists must not cost more reads per client, and the dashboard's
follow-up tasks must come from one request with the same access rules as the per-client route."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import core, db, features, records
from app.auth import current_user

AGENT = {"id": "agent-1", "name": "Agent One", "role": "AGENT", "status": "ACTIVE"}


def client_record(id, owner="agent-1", number=0):
    return {"id": id, "version": 1, "assignedAgentId": owner, "assignedAgentName": "Agent", "firstName": "Synthetic",
            "lastName": id, "address": "10 Synthetic Street", "country": "Singapore", "email": f"{id}@example.test",
            "phone": f"+658123{number:04d}", "dateOfBirth": "1990-01-01", "gender": "Male", "city": "Singapore",
            "state": "Singapore", "postalCode": "123456", "status": "ACTIVE", "verificationStatus": "VERIFIED",
            "riskBand": "LOW"}


def task_record(id, client_id):
    return {"id": id, "clientId": client_id, "version": 1, "title": id, "description": "Synthetic.",
            "dueDate": "2026-12-01", "priority": "MEDIUM", "status": "PENDING"}


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "page-load.db"))
    db.initialize()
    actor = dict(AGENT)
    with db.tx() as conn:
        records.save(conn, "user", actor)
        records.save(conn, "user", {**actor, "id": "agent-2"})

    def add_clients(count, owner="agent-1", start=0):
        with db.tx() as conn:
            for number in range(start, start + count):
                id = f"c{number}"
                records.save(conn, "client", client_record(id, owner, number))
                records.save(conn, "task", task_record(f"t{number}a", id), id)
                records.save(conn, "task", task_record(f"t{number}b", id), id)

    app = FastAPI()
    app.include_router(core.router)
    app.include_router(features.router)
    app.dependency_overrides[current_user] = lambda: actor
    statements = []
    original = db.Connection.execute

    def counting(self, sql, parameters=()):
        statements.append(sql)
        return original(self, sql, parameters)

    monkeypatch.setattr(db.Connection, "execute", counting)
    with TestClient(app) as http:
        http.add_clients, http.actor, http.statements = add_clients, actor, statements
        yield http


def counted(world, path, **kwargs):
    world.statements.clear()
    response = world.get(path, **kwargs)
    return response, len(world.statements)


def test_client_list_statements_do_not_grow_with_clients(world):
    world.add_clients(1)
    one, one_count = counted(world, "/api/v1/clients")
    world.add_clients(7, start=1)
    eight, eight_count = counted(world, "/api/v1/clients")
    assert one.status_code == eight.status_code == 200
    assert len(one.json()["items"]) == 1 and len(eight.json()["items"]) == 8
    assert eight_count == one_count


def test_risk_band_filter_statements_do_not_grow_with_clients(world):
    world.add_clients(2)
    _, small = counted(world, "/api/v1/clients", params={"riskBand": "LOW"})
    world.add_clients(6, start=2)
    response, large = counted(world, "/api/v1/clients", params={"riskBand": "LOW"})
    assert response.status_code == 200 and large == small


def test_list_items_match_the_single_client_view(world):
    world.add_clients(3)
    listed = world.get("/api/v1/clients").json()["items"]
    assert [item["id"] for item in listed] == ["c0", "c1", "c2"]
    for item in listed:
        assert world.get(f"/api/v1/clients/{item['id']}").json() == item


def test_related_records_returns_kyc_and_onboarding_by_client(world):
    world.add_clients(2)
    with db.tx() as conn:
        records.save(conn, "kyc", {"clientId": "c0", "id": "c0", "riskAssessment": {"suggestedBand": "LOW"}}, "c0")
        records.save(conn, "onboarding", {"clientId": "c1", "id": "c1", "approved": True}, "c1")
        found = core.related_records(conn, ["c0", "c1", "missing"])
        assert found[("kyc", "c0")]["riskAssessment"]["suggestedBand"] == "LOW"
        assert found[("onboarding", "c1")]["approved"] is True
        assert ("kyc", "c1") not in found and ("onboarding", "missing") not in found
        assert core.related_records(conn, []) == {}


def test_related_records_handles_more_ids_than_one_statement(world):
    ids = [f"missing-{number}" for number in range(250)]
    with db.tx() as conn:
        world.statements.clear()
        assert core.related_records(conn, ids) == {}
    assert len(world.statements) == 3


def test_bulk_tasks_match_per_client_routes_in_request_order(world):
    world.add_clients(3)
    bulk = world.get("/api/v1/follow-up-tasks", params={"clientId": ["c2", "c0"]})
    assert bulk.status_code == 200, bulk.text
    expected = world.get("/api/v1/clients/c2/tasks").json() + world.get("/api/v1/clients/c0/tasks").json()
    assert bulk.json() == expected and len(expected) == 4


def test_bulk_tasks_statements_do_not_grow_with_clients(world):
    world.add_clients(1)
    _, one = counted(world, "/api/v1/follow-up-tasks", params={"clientId": ["c0"]})
    world.add_clients(9, start=1)
    response, ten = counted(world, "/api/v1/follow-up-tasks", params={"clientId": [f"c{n}" for n in range(10)]})
    assert response.status_code == 200 and len(response.json()) == 20
    assert ten == one


def test_bulk_tasks_ignores_duplicate_ids(world):
    world.add_clients(1)
    response = world.get("/api/v1/follow-up-tasks", params={"clientId": ["c0", "c0"]})
    assert response.status_code == 200 and len(response.json()) == 2


def test_bulk_tasks_deny_another_agents_client(world):
    world.add_clients(1)
    world.add_clients(1, owner="agent-2", start=1)
    response = world.get("/api/v1/follow-up-tasks", params={"clientId": ["c0", "c1"]})
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "FORBIDDEN_OWNERSHIP"
    assert "t1a" not in response.text


def test_bulk_tasks_unknown_client_is_not_found(world):
    world.add_clients(1)
    response = world.get("/api/v1/follow-up-tasks", params={"clientId": ["c0", "nope"]})
    assert response.status_code == 404


@pytest.mark.parametrize("role", ["ADMIN", "ROOT"])
def test_bulk_tasks_stay_agent_only(world, role):
    world.add_clients(1)
    world.actor["role"] = role
    response = world.get("/api/v1/follow-up-tasks", params={"clientId": ["c0"]})
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "FORBIDDEN_ROLE"


def test_bulk_tasks_require_between_one_and_one_hundred_ids(world):
    assert world.get("/api/v1/follow-up-tasks").status_code == 422
    too_many = [f"c{number}" for number in range(101)]
    assert world.get("/api/v1/follow-up-tasks", params={"clientId": too_many}).status_code == 422


def test_admin_staff_list_counts_non_deleted_clients_per_agent(world):
    world.add_clients(3)
    world.add_clients(1, owner="agent-2", start=3)
    with db.tx() as conn:
        deleted = records.load(conn, "client", "c2")
        records.save(conn, "client", {**deleted, "status": "DELETED"}, expected=deleted["version"])
    world.actor["role"] = "ADMIN"
    staff = {row["id"]: row for row in world.get("/api/v1/users").json()}
    assert staff["agent-1"]["assignedClientCount"] == 2
    assert staff["agent-2"]["assignedClientCount"] == 1


def test_admin_staff_list_does_not_read_clients_one_by_one(world):
    world.actor["role"] = "ADMIN"
    world.add_clients(1)
    _, one = counted(world, "/api/v1/users")
    world.add_clients(8, start=1)
    _, nine = counted(world, "/api/v1/users")
    assert nine == one


AUDIT_INDEXES = {"audit_events_recent", "audit_events_actor", "audit_events_action_actor"}


def test_local_schema_creates_the_audit_indexes(world):
    with db.tx() as conn:
        names = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='audit_events'").fetchall()}
    assert AUDIT_INDEXES <= names


def test_last_sign_in_lookup_uses_the_action_index(world):
    with db.tx() as conn:
        plan = " ".join(str(tuple(r)) for r in conn.execute(
            "EXPLAIN QUERY PLAN SELECT actor_id, MAX(timestamp) AS last FROM audit_events "
            "WHERE json_extract(data,'$.action')=? AND outcome='SUCCESS' AND actor_id IN (?,?) GROUP BY actor_id",
            ("LOGIN_COMPLETE", "a", "b")).fetchall())
    assert "audit_events_action_actor" in plan


def test_migration_five_creates_the_same_indexes_on_the_cloud_harness(tmp_path):
    from cloud_harness import migrate
    import sqlite3
    migrate(tmp_path / "m.db")
    with sqlite3.connect(tmp_path / "m.db") as raw:
        names = {r[0] for r in raw.execute("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='audit_events'")}
    assert AUDIT_INDEXES <= names
