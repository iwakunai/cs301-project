"""scripts/seed-cloud.py: root bootstrap and demo data without any fixture credential (offline harness)."""
import importlib.util
import uuid
from pathlib import Path

import pytest

from test_cloud_runtime import cloud  # noqa: F401  (fixture)

spec = importlib.util.spec_from_file_location("seed_cloud", Path(__file__).resolve().parents[2] / "scripts" / "seed-cloud.py")
seed_cloud = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seed_cloud)


def test_bootstrap_root_refuses_second_root_and_fixture_addresses(cloud):
    from app import db, records
    with db.tx() as c, pytest.raises(SystemExit, match="ROOT staff record already exists"):
        seed_cloud.bootstrap_root(c, records, str(uuid.uuid4()), "root2@example.test", "Second Root")
    with db.tx() as c, pytest.raises(SystemExit, match="deliverable"):
        seed_cloud.bootstrap_root(c, records, str(uuid.uuid4()), "jane.root@staff.scroogebank.internal", "Jane")
    with db.tx() as c:
        assert seed_cloud.bootstrap_root(c, records, cloud.subs["root"], "x@example.test", "Again") is None


def test_bootstrap_root_on_empty_database(cloud):
    from app import db, records
    cloud.sql("DELETE FROM staff_identities")
    cloud.sql("DELETE FROM records WHERE kind='user'")
    sub = str(uuid.uuid4())
    with db.tx() as c:
        user = seed_cloud.bootstrap_root(c, records, sub, "root@example.test", "Cloud Root")
    assert user["role"] == "ROOT" and cloud.sql("SELECT user_id FROM staff_identities WHERE sub=?", (sub,)) == [{"user_id": user["id"]}]


def test_demo_data_is_owned_by_agent_a_idempotent_and_credential_free(cloud):
    from app import db, records
    with db.tx() as c:
        first = seed_cloud.demo_data(c, records, "usr-agent-a")
    with db.tx() as c:
        again = seed_cloud.demo_data(c, records, "usr-agent-a")
    assert first == {"client": 4, "account": 2} and again == {"client": 0, "account": 0}
    owners = {r["owner_id"] for r in cloud.sql("SELECT owner_id FROM records WHERE kind='client'")}
    assert owners == {"usr-agent-a"}
    assert cloud.sql("SELECT COUNT(*) AS n FROM credentials")[0]["n"] == 0
    listed = cloud.http.get("/api/v1/clients", headers=cloud.headers("agentA")).json()
    assert listed["total"] == 4
    with db.tx() as c, pytest.raises(SystemExit, match="ACTIVE Agent"):
        seed_cloud.demo_data(c, records, "usr-admin")
