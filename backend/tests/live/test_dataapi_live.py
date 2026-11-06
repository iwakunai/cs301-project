"""Live Aurora Data API contract for the ? -> :pN shim. Never in CI; skipped unless LIVE_AURORA=1.

Run against a SEPARATE, already-migrated database (scripts/migrate.py --apply with
AURORA_DATABASE=<test db>), never a database holding demo or staff data:

    LIVE_AURORA=1 AWS_ADAPTERS_ENABLED=1 AURORA_CLUSTER_ARN=... AURORA_SECRET_ARN=... \
    AURORA_DATABASE=crm_contract_test python -m pytest tests/live -q

Rows use a unique run prefix and are deleted afterwards. These tests are the evidence
for the Data API shim; the offline harness (tests/cloud_harness.py) is not.
"""
import json
import os
import uuid

import pytest

pytestmark = pytest.mark.skipif(os.getenv("LIVE_AURORA") != "1", reason="live Aurora contract tests are opt-in")
RUN = "live-" + uuid.uuid4().hex[:12]


@pytest.fixture(scope="module", autouse=True)
def aws_mode():
    if os.getenv("AURORA_DATABASE", "") in {"", "crm"}:
        pytest.skip("Use a separate migrated contract-test database, not the Gate database.")
    os.environ["APP_ENV"] = "aws"
    yield
    from app import db
    with db.tx() as c:
        for table, column in (("records", "id"), ("audit_events", "id"), ("client_identities", "id")):
            c.execute(f"DELETE FROM {table} WHERE {column} LIKE ?", (RUN + "%",))


def rid(suffix):
    return f"{RUN}-{suffix}"


def test_records_round_trip_unicode_nulls_and_large_json():
    from app import db, records
    big = {"id": rid("big"), "note": "新加坡 ✓ " + "x" * 200_000, "empty": None}
    with db.tx() as c:
        records.save(c, "note", big)
    with db.tx() as c:
        loaded = records.load(c, "note", rid("big"))
    assert loaded["note"] == big["note"] and loaded["empty"] is None and loaded["version"] == 1


def test_version_conflict_is_409():
    from fastapi import HTTPException
    from app import db, records
    with db.tx() as c:
        records.save(c, "note", {"id": rid("v")})
    with pytest.raises(HTTPException) as raised:
        with db.tx() as c:
            records.save(c, "note", {"id": rid("v")}, expected=7)
    assert raised.value.status_code == 409


def test_for_update_on_conflict_rowcount_and_bigint():
    from app import db
    with db.tx() as c:
        c.execute("SELECT id FROM records WHERE kind='note' AND id=? FOR UPDATE", (rid("v"),)).fetchall()
        first = c.execute("INSERT INTO audit_events(id,data,timestamp,actor_id,entity_id,outcome) VALUES(?,?,?,?,?,?) ON CONFLICT DO NOTHING",
                          (rid("a"), json.dumps({"action": "LIVE_TEST"}), "2026-11-03T00:00:00+00:00", "x", "y", "SUCCESS")).rowcount
        second = c.execute("INSERT INTO audit_events(id,data,timestamp,actor_id,entity_id,outcome) VALUES(?,?,?,?,?,?) ON CONFLICT DO NOTHING",
                           (rid("a"), "{}", "2026-11-03T00:00:00+00:00", "x", "y", "SUCCESS")).rowcount
        epoch = c.execute("SELECT CAST(? AS BIGINT) AS v", (2 ** 40,)).fetchone()["v"]
    assert (first, second, epoch) == (1, 0, 2 ** 40)


def test_jsonb_filter_limit_offset():
    from app import db
    with db.tx() as c:
        rows = c.execute("SELECT id FROM audit_events WHERE data::jsonb->>'action'=? AND id LIKE ? ORDER BY id LIMIT ? OFFSET ?",
                         ("LIVE_TEST", RUN + "%", 10, 0)).fetchall()
    assert [r["id"] for r in rows] == [rid("a")]


def test_client_search_filter_with_literal_wildcards():
    from app import core, db, records
    email = "a%b_c!d\\e@x.test"
    with db.tx() as c:
        records.save(c, "note", {"id": rid("search"), "firstName": "Ada", "lastName": "Lim", "email": email})

    def found(term):
        clause, args = core.search_filter(lambda key: f"data::jsonb->>'{key}'", term)
        with db.tx() as c:
            return [r["id"] for r in c.execute(f"SELECT id FROM records WHERE kind='note' AND id LIKE ? AND {clause}",
                                               (RUN + "%", *args)).fetchall()]
    for term in ("ADA", "%b", "_c", "!d", "\\e"):
        assert found(term) == [rid("search")], term
    for term in ("a_b", "a%c", "!!", "\\\\"):
        assert found(term) == [], term


def test_unique_violation_maps_to_duplicate_key_and_rolls_back():
    from app import db
    from app.aws.data_api import DuplicateKey
    with db.tx() as c:
        c.execute("INSERT INTO client_identities(id,email,phone) VALUES(?,?,?)", (rid("c1"), rid("e") + "@x.test", rid("p1")))
    with pytest.raises(DuplicateKey):
        with db.tx() as c:
            c.execute("INSERT INTO client_identities(id,email,phone) VALUES(?,?,?)", (rid("c2"), rid("e") + "@x.test", rid("p2")))
    with db.tx() as c:
        assert c.execute("SELECT id FROM client_identities WHERE id=?", (rid("c2"),)).fetchone() is None


def test_exception_inside_tx_rolls_back():
    from app import db, records
    with pytest.raises(RuntimeError):
        with db.tx() as c:
            records.save(c, "note", {"id": rid("rb")})
            raise RuntimeError("abort")
    with db.tx() as c:
        assert c.execute("SELECT id FROM records WHERE kind='note' AND id=?", (rid("rb"),)).fetchone() is None
