"""Crash/replay and source-validation checks using real durable transactions."""
import json
from datetime import datetime, timezone
from uuid import uuid4
from urllib.parse import quote
import os
import pytest
from app import audit,db,features,imports,jobs,records,seed,worker


@pytest.fixture
def store(tmp_path,monkeypatch):
    pg=os.getenv("TEST_DATABASE_URL")
    schema="delivery_test_"+uuid4().hex if pg else None
    if pg:
        import psycopg
        with psycopg.connect(pg,autocommit=True) as c:c.execute(f'CREATE SCHEMA "{schema}"')
        monkeypatch.setenv("DATABASE_URL",pg+("&" if "?" in pg else "?")+"options="+quote(f"-csearch_path={schema}"))
    else:monkeypatch.setenv("DATABASE_URL","")
    monkeypatch.setenv("SQLITE_PATH",str(tmp_path/"delivery.db"))
    monkeypatch.setenv("FIXTURE_DELAY_SECONDS","0")
    seed.initialize()
    yield
    if pg:
        with psycopg.connect(pg,autocommit=True) as c:c.execute(f'DROP SCHEMA "{schema}" CASCADE')


def test_business_job_and_intent_rollback_together(store):
    with pytest.raises(RuntimeError):
        with db.tx() as c:
            jobs.enqueue(c,"AI","client-id",{})
            raise RuntimeError("Transaction failed")
    with db.tx() as c:
        assert c.execute("SELECT COUNT(*) AS n FROM jobs").fetchone()["n"]==0
        assert c.execute("SELECT COUNT(*) AS n FROM outbox").fetchone()["n"]==0


def test_ai_commit_then_worker_crash_replays_stable_receipt(store,monkeypatch):
    with db.tx() as c:
        cl=records.list_records(c,"client")[0]
        source={"id":"crash-source","clientId":cl["id"],"version":1,"channel":"INTERNAL_NOTE","title":"Synthetic","rawContent":"Discuss renewal. user@example.test +6581234567","aiStatus":"AI_REQUESTED","sourceMetadata":{"timestamp":records.now()},"createdAt":records.now()}
        records.save(c,"source",source,client_id=cl["id"])
        queued=jobs.enqueue(c,"AI",cl["id"],{"sourceId":source["id"],"sourceVersion":1,"clientVersion":cl["version"],"ownerId":cl["assignedAgentId"]})
    first=worker.claim();result=worker.execute(first)
    # The process dies after commit before marking delivery complete.
    with db.tx() as c:c.execute("UPDATE jobs SET lease_until=0 WHERE id=?",(queued["jobId"],))
    recovered=worker.claim();assert recovered["attempts"]==2
    assert worker.execute(recovered)==result
    with db.tx() as c:
        assert len([p for p in records.list_records(c,"proposal",cl["id"]) if p["sourceId"]==source["id"]])==1


def test_audit_repair_recovers_original_source_once_without_raw_names(store):
    context={"actor":{"id":"usr-agent-01","name":"Agent fixture","role":"AGENT"},"revisions":[]}
    token=records.request_context.set(context)
    try:
        with db.tx() as c:
            cl=next(x for x in records.list_records(c,"client") if x["assignedAgentId"]=="usr-agent-01")
            cl["firstName"]="Filteredname";records.save(c,"client",cl,expected=cl["version"])
            revision=c.execute("SELECT * FROM revisions WHERE id=?",(context["revisions"][0],)).fetchone()
    finally:records.request_context.reset(token)
    assert audit.reconcile()==1
    assert audit.reconcile()==0
    with db.tx() as c:
        event=json.loads(c.execute("SELECT data FROM audit_events WHERE id=?",(revision["id"],)).fetchone()["data"])
        assert event["timestamp"]==revision["created_at"]
        assert "Filteredname" not in json.dumps(event)
        assert event["sourceRevisionId"]==revision["id"]


def source_fixture(c):
    fixture=json.loads((db.ROOT/"fixtures"/"source.json").read_text())
    # The source snapshot is UTC midnight, including before local/UTC dates align.
    day=datetime.now(timezone.utc).date().isoformat()
    document={"schemaVersion":1,"exportDate":day,**fixture}
    for balance in document["balances"]:balance["snapshotTimestamp"]=day+"T00:00:00+00:00"
    run={"id":"run-1","version":1,"status":"PENDING","startedAt":records.now()}
    records.save(c,"import",run)
    return {"payload":{"runId":run["id"],"date":day}}, {"version":day,"sha256":"synthetic"},document


def test_import_dedup_and_conflicting_reference_rejection(store):
    with db.tx() as c:
        job,manifest,doc=source_fixture(c)
        imports.process(c,job,manifest,json.dumps(doc).encode())
        n=c.execute("SELECT COUNT(*) AS n FROM records WHERE kind='transaction'").fetchone()["n"]
        imports.process(c,job,manifest,json.dumps(doc).encode())
        assert c.execute("SELECT COUNT(*) AS n FROM records WHERE kind='transaction'").fetchone()["n"]==n
        doc["transactions"][0]["amountDecimal"]="999.99"
        imports.process(c,job,manifest,json.dumps(doc).encode())
        assert records.load(c,"import","run-1")["rejectedCount"]==1


def test_import_rejects_mismatched_balance_and_invalid_status(store):
    with db.tx() as c:
        job,manifest,doc=source_fixture(c)
        doc["transactions"][0]["status"]="INVALID"
        imports.process(c,job,manifest,json.dumps(doc).encode())
        assert records.load(c,"import","run-1")["rejectedCount"]==1
    with pytest.raises(ValueError):
        with db.tx() as c:
            doc["balances"][0]["currency"]="GBP" if doc["balances"][0]["currency"]!="GBP" else "SGD"
            imports.process(c,job,manifest,json.dumps(doc).encode())


def test_expired_claim_cannot_execute_domain_stage(store):
    with db.tx() as c:
        job=jobs.enqueue(c,"AI",None,{})
    first=worker.claim()
    with db.tx() as c:
        c.execute("UPDATE jobs SET lease_until=0 WHERE id=?",(job["jobId"],))
    second=worker.claim()
    assert second["attempts"]==first["attempts"]+1
    with pytest.raises(ValueError):
        with db.tx() as c:worker.check_claim(c,first)
