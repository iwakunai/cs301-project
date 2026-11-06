"""Imports slice offline (Flow C): Core registers, scheduled Fetch pulls and verifies, Processor imports.

Real Data API adapter over tests/cloud_harness (SQLite). S3, SQS, the source HTTP API and
SigV4 are fakes or stubs: these are contract checks, not IAM, S3, API Gateway or Aurora acceptance.
"""
import base64
import hashlib
import importlib.util
import json
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from test_cloud_runtime import cloud  # noqa: F401  (fixture)

BACKEND = Path(__file__).resolve().parents[1]
FIXTURE = json.loads((BACKEND / "fixtures" / "demo-source.json").read_text())
SOURCE_HOST = "abcde12345.execute-api.ap-southeast-1.amazonaws.com"
SOURCE_URL = f"https://{SOURCE_HOST}"
SINGAPORE = timezone(timedelta(hours=8))

spec = importlib.util.spec_from_file_location("seed_cloud", BACKEND.parent / "scripts" / "seed-cloud.py")
seed_cloud = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seed_cloud)


# ---------- fakes ----------

class FakeObjects:
    """S3PrivateObjects subset: conditional create keeps the first version; reads check the digest."""

    def __init__(self, bucket):
        self.bucket, self.objects, self.fail_reads, self.puts = bucket, {}, None, 0

    def write_once(self, key, data):
        from app.aws.storage import ObjectIntegrityError
        digest = hashlib.sha256(data).hexdigest()
        if key in self.objects:
            if self.objects[key][1] != digest:
                raise ObjectIntegrityError("existing object differs")
        else:
            self.objects[key] = (f"v-{len(self.objects) + 1}", digest, data)
        version, digest, data = self.objects[key]
        return {"key": "imports/" + key, "versionId": version, "sha256": digest, "size": len(data), "mimeType": "application/json"}

    def current_version_if_present(self, key):
        if key not in self.objects:
            return None
        version, digest, data = self.objects[key]
        return {"versionId": version, "sha256": digest, "size": len(data)}

    def put_version(self, key, data):
        """ExportObjects.put_version: a new version of the same key (versioned bucket)."""
        self.puts += 1
        digest = hashlib.sha256(data).hexdigest()
        self.objects[key] = (f"v-put{self.puts}", digest, data)
        return {"key": "exports/" + key, "versionId": f"v-put{self.puts}", "sha256": digest, "size": len(data), "mimeType": "application/json"}

    def read_bytes(self, key, version_id, *, size, mime_type, sha256):
        from app.aws.storage import ObjectIntegrityError
        if self.fail_reads:
            raise self.fail_reads
        version, digest, data = self.objects[key]
        if version != version_id or digest != sha256 or len(data) != size:
            raise ObjectIntegrityError("version/digest differs")
        return data

    def __call__(self):
        return self


class FixtureStore:
    """ExportObjects subset: the stored export per day. By default every day holds `fixture`; pass `days`
    (day -> fixture) for a bucket where only those days have an export object."""

    def __init__(self, fixture=FIXTURE, days=None):
        self.data = json.dumps(fixture).encode()
        self.days = None if days is None else {day: json.dumps(item).encode() for day, item in days.items()}

    def _bytes(self, day):
        return self.data if self.days is None else self.days.get(day)

    def current_version_if_present(self, day):
        data = self._bytes(day)
        if data is None:
            return None
        digest = hashlib.sha256(data).hexdigest()
        return {"versionId": f"fx-{digest[:8]}", "size": len(data), "sha256": digest}

    def read_bytes(self, day, version_id, *, size, mime_type, sha256):
        return self._bytes(day)


def http_event(path, method="GET", iam=True, host=SOURCE_HOST):
    context = {"http": {"method": method, "path": path}, "domainName": host}
    if iam:
        context["authorizer"] = {"iam": {"accountId": "123456789012", "callerId": "AROAFETCH"}}
    return {"version": "2.0", "rawPath": path, "requestContext": context}


class SourceViaManifest:
    """Fetch's source client wired straight to the Manifest handler (what API Gateway does after SigV4)."""
    base_url = SOURCE_URL

    def __init__(self, tamper=False, status=None, transport_error=False, store_factory=FixtureStore):
        self.tamper, self.status, self.transport_error, self.calls = tamper, status, transport_error, []
        self.store_factory = store_factory

    def get(self, url):
        from app.aws.source_api import SourceTransportError
        from app.lambda_handlers import manifest
        self.calls.append(url)
        if self.transport_error:
            raise SourceTransportError("Source could not be reached.")
        if self.status:
            raise SourceTransportError("status", self.status)
        manifest._cache.clear()
        answer = manifest.handle(http_event(url[len(SOURCE_URL):]), store_factory=self.store_factory)
        if answer["statusCode"] != 200:
            raise SourceTransportError("status", answer["statusCode"])
        body = answer["body"].encode()
        if self.tamper and "/objects/" in url:
            body = body.replace(b"25000.00", b"95000.00")
        return body


@pytest.fixture
def slice_env(cloud, monkeypatch):
    monkeypatch.setenv("ENABLED_JOB_KINDS", "AUDIT,IMPORT")
    with_demo_accounts()
    raw, quarantine = FakeObjects("raw"), FakeObjects("quarantine")
    return cloud, raw, quarantine


def with_demo_accounts():
    from app import db, records
    with db.tx() as c:
        seed_cloud.demo_data(c, records, "usr-agent-a")


def pull(raw, quarantine, client=None, now=None):
    from app.lambda_handlers import fetch
    return fetch.pull(now=now, client=client or SourceViaManifest(), raw=raw, quarantine=quarantine, sleep=lambda s: None)


def runs(cloud):
    return {r["id"]: r for r in (json.loads(x["data"]) for x in cloud.sql("SELECT data FROM records WHERE kind='import'"))}


def import_jobs(cloud):
    return cloud.sql("SELECT id,status,payload,attempts FROM jobs WHERE kind='IMPORT' ORDER BY created_at")


def start(cloud, day, who="admin"):
    return cloud.http.post("/api/v1/import-runs", json={"date": day}, headers=cloud.headers(who))


# ---------- Core: staff request only registers ----------

def test_cloud_start_import_registers_pending_run_without_queueing(slice_env):
    cloud, _, _ = slice_env
    response = start(cloud, "2026-11-01")
    assert response.status_code == 202, response.text
    body = response.json()
    assert body["status"] == "PENDING" and "scheduled source pull" in body["message"] and "jobId" not in body
    run = runs(cloud)[body["runId"]]
    assert run["status"] == "PENDING" and run["exportDate"] == "2026-11-01"
    assert run["trigger"] == "STAFF_REQUEST" and run["requestedBy"] == "usr-admin"
    assert import_jobs(cloud) == []   # nothing for the processor until Fetch verifies bytes
    assert start(cloud, "2026-11-01", who="agentA").status_code == 403


# ---------- Manifest Lambda ----------

def test_manifest_serves_the_same_bytes_as_the_local_source():
    from app import source_export
    from app.lambda_handlers import manifest
    manifest._cache.clear()
    meta = manifest.handle(http_event("/exports/2026-11-01"), store_factory=FixtureStore)
    assert meta["statusCode"] == 200
    m = json.loads(meta["body"])
    assert m["downloadUrl"] == f"{SOURCE_URL}/objects/2026-11-01/2026-11-01" and m["provider"] == "SYNTHETIC_S3_SOURCE"
    body = manifest.handle(http_event("/objects/2026-11-01/2026-11-01"), store_factory=FixtureStore)["body"].encode()
    assert body == source_export.export_bytes(FIXTURE, "2026-11-01")
    assert len(body) == m["sizeBytes"] and hashlib.sha256(body).hexdigest() == m["sha256"]


@pytest.mark.parametrize("event,status", [
    (http_event("/exports/2026-11-01", iam=False), 403),
    (http_event("/exports/2026-11-01", method="POST"), 405),
    (http_event("/exports/2999-01-01"), 404),
    (http_event("/exports/2026-13-40"), 404),
    (http_event("/objects/2026-11-01/2026-10-31"), 404),
    (http_event("/other"), 404),
    (http_event("/exports/2026-11-01", host="evil.example.com"), 400),
])
def test_manifest_refuses_unsigned_foreign_or_unknown_requests(event, status):
    from app.lambda_handlers import manifest
    assert manifest.handle(event, store_factory=FixtureStore)["statusCode"] == status


@pytest.mark.parametrize("event", [{"mode": "DAILY_IMPORT"}, {"Records": []}, {"version": "1.0", "requestContext": {}}, []])
def test_manifest_accepts_only_http_api_events(event):
    from app.lambda_handlers import manifest
    with pytest.raises(ValueError):
        manifest.handle(event, store_factory=FixtureStore)


def test_manifest_rejects_a_malformed_fixture():
    from app.lambda_handlers import manifest
    manifest._cache.clear()
    with pytest.raises(ValueError):
        manifest.handle(http_event("/exports/2026-11-01"), store_factory=lambda: FixtureStore({"transactions": [], "x": 1}))
    manifest._cache.clear()


def test_manifest_serves_each_days_object_and_an_empty_export_for_a_day_without_one():
    from app import source_export
    from app.lambda_handlers import manifest
    stored = {"transactions": FIXTURE["transactions"][:1], "balances": []}
    store = FixtureStore(days={"2026-11-01": stored})
    manifest._cache.clear()
    with_file = json.loads(manifest.handle(http_event("/exports/2026-11-01"), store_factory=lambda: store)["body"])
    assert with_file["sourceObject"] == "exports/2026-11-01"
    assert with_file["sourceObjectVersionId"] == store.current_version_if_present("2026-11-01")["versionId"]
    body = manifest.handle(http_event("/objects/2026-11-01/2026-11-01"), store_factory=lambda: store)["body"].encode()
    assert body == source_export.export_bytes(stored, "2026-11-01")
    without = json.loads(manifest.handle(http_event("/exports/2026-11-02"), store_factory=lambda: store)["body"])
    assert without["sourceObject"] is None and without["sourceObjectVersionId"] is None
    empty = manifest.handle(http_event("/objects/2026-11-02/2026-11-02"), store_factory=lambda: store)["body"].encode()
    assert empty == source_export.export_bytes(source_export.EMPTY_FIXTURE, "2026-11-02") and without["sizeBytes"] == len(empty)
    manifest._cache.clear()


def row(ref, account="ACC-DEMO-0204", client="CL-2026-0204", amount="100.00"):
    return {"id": "TXN-" + ref, "accountId": account, "clientId": client, "type": "CREDIT", "amountDecimal": amount,
            "currency": "SGD", "amountFormatted": f"+{amount} SGD", "description": "Synthetic test row",
            "bookingDate": "2026-10-30", "valueDate": "2026-10-30", "status": "POSTED", "referenceId": ref,
            "snapshotTimestamp": "2026-10-30T00:00:00Z"}


def import_day(slice_env, store, day):
    """Staff-request a run for `day`, run the scheduled pull against `store`, and process what it queued."""
    from app.lambda_handlers import processor
    cloud, raw, quarantine = slice_env
    run_id = start(cloud, day).json()["runId"]
    pull(raw, quarantine, client=SourceViaManifest(store_factory=lambda: store))
    for job in import_jobs(cloud):
        if job["status"] == "PENDING":
            processor.process_one(job["id"], store_factory=raw)
    return runs(cloud)[run_id]


def test_a_day_without_an_export_file_completes_with_no_records(slice_env):
    cloud = slice_env[0]
    run = import_day(slice_env, FixtureStore(days={}), "2026-10-31")
    assert run["status"] == "COMPLETED" and run["totalRecordsProcessed"] == 0
    assert (run["newCount"], run["unchangedCount"], run["rejectedCount"], run["newRecordRefs"]) == (0, 0, 0, [])
    assert run["sourceObject"] is None
    assert cloud.sql("SELECT id FROM records WHERE kind='transaction'") == []


def test_reexporting_a_day_reports_only_new_records_and_how_many_were_kept(slice_env):
    cloud = slice_env[0]
    first = [row("SYN-T-1"), row("SYN-T-2", "ACC-DEMO-0205", "CL-2026-0205")]
    run1 = import_day(slice_env, FixtureStore(days={"2026-10-30": {"transactions": first, "balances": []}}), "2026-10-30")
    assert (run1["status"], run1["newCount"], run1["unchangedCount"], run1["acceptedCount"]) == ("COMPLETED", 2, 0, 2)
    assert run1["newRecordRefs"] == ["SYN-T-1", "SYN-T-2"] and run1["sourceObject"] == "exports/2026-10-30"
    # The same day exported again with one more record: one new, the two earlier ones kept the same.
    second = first + [row("SYN-T-3", amount="250.00")]
    run2 = import_day(slice_env, FixtureStore(days={"2026-10-30": {"transactions": second, "balances": []}}), "2026-10-30")
    assert (run2["status"], run2["newCount"], run2["unchangedCount"], run2["acceptedCount"]) == ("COMPLETED", 1, 2, 3)
    assert run2["newRecordRefs"] == ["SYN-T-3"] and run2["totalRecordsProcessed"] == 3
    # Exporting it a third time unchanged adds nothing.
    run3 = import_day(slice_env, FixtureStore(days={"2026-10-30": {"transactions": second, "balances": []}}), "2026-10-30")
    assert (run3["newCount"], run3["unchangedCount"], run3["newRecordRefs"]) == (0, 3, [])
    assert len(cloud.sql("SELECT id FROM records WHERE kind='transaction'")) == 3


def test_changed_repeats_and_unknown_accounts_are_rejected_not_counted_as_new_or_unchanged(slice_env):
    day_rows = [row("SYN-T-1"), row("SYN-T-1", amount="999.00"),               # changed repeat of a row in the same file
                row("SYN-T-9", "ACC-NOPE", "CL-2026-9999"),                    # unknown account and client
                row("SYN-T-8", "ACC-DEMO-0204", "CL-2026-0205")]               # real account, another client's id
    run = import_day(slice_env, FixtureStore(days={"2026-10-30": {"transactions": day_rows, "balances": []}}), "2026-10-30")
    assert (run["status"], run["totalRecordsProcessed"], run["newCount"], run["unchangedCount"], run["rejectedCount"]) == ("PARTIAL", 4, 1, 0, 3)
    assert [d["recordRef"] for d in run["rejectionDetails"]] == ["2", "3", "4"]


# ---------- end to end: register -> fetch -> publish -> process ----------

def test_scheduled_pull_then_processor_imports_owned_transactions_once(slice_env):
    from app.lambda_handlers import processor, publisher
    cloud, raw, quarantine = slice_env
    staff_run = start(cloud, "2026-11-01").json()["runId"]

    summary = pull(raw, quarantine)
    assert summary["registered"] == 1 and summary["queued"] == 2 and summary["failed"] == 0
    all_runs = runs(cloud)
    daily = next(r for r in all_runs.values() if r.get("trigger") == "SCHEDULED_DAILY_PULL")
    assert daily["exportDate"] == (datetime.now(SINGAPORE).date() - timedelta(days=1)).isoformat()
    assert {r["status"] for r in all_runs.values()} == {"RUNNING"}
    assert set(raw.objects) == {staff_run, daily["id"]} and quarantine.objects == {}
    queued = import_jobs(cloud)
    payload = json.loads(queued[0]["payload"])
    assert payload["raw"]["sha256"] == payload["manifest"]["sha256"] and payload["raw"]["versionId"].startswith("v-")
    assert json.loads(next(j for j in queued if json.loads(j["payload"])["runId"] == staff_run)["payload"])["actorId"] == "usr-admin"

    # A second pull the same day registers nothing new and leaves queued runs alone.
    assert pull(raw, quarantine) == {"registered": 0, "queued": 0, "failed": 0, "retrying": 0, "skipped": 0, "deferred": 0}

    class Sender:
        sent = []

        def send(self, kind, job_id):
            self.sent.append((kind, job_id))
    publisher.publish(Sender(), now=int(time.time()))
    assert {j for k, j in Sender.sent if k == "IMPORT"} == {j["id"] for j in queued}

    for job in queued:
        assert processor.process_one(job["id"], store_factory=raw) == "completed"
        assert processor.process_one(job["id"], store_factory=raw) == "duplicate"   # SQS redelivery
    finished = runs(cloud)
    assert {r["status"] for r in finished.values()} == {"COMPLETED"}
    assert finished[staff_run]["acceptedCount"] == 2 and finished[staff_run]["sourceSha256"] == payload["manifest"]["sha256"]
    # Two runs carried the same source references: transactions exist once.
    assert len(cloud.sql("SELECT id FROM records WHERE kind='transaction'")) == 2

    owner = cloud.http.get("/api/v1/accounts/ACC-DEMO-0204/transactions", headers=cloud.headers("agentA"))
    assert owner.status_code == 200 and [t["referenceId"] for t in owner.json()["items"]] == ["SYNTHETIC-DEMO-0204"]
    account = cloud.http.get("/api/v1/accounts/ACC-DEMO-0204", headers=cloud.headers("agentA")).json()
    assert account["balanceDecimal"] == "25000.00" and account["isStaleSnapshot"] is False
    assert cloud.http.get("/api/v1/accounts/ACC-DEMO-0204/transactions", headers=cloud.headers("admin")).status_code == 403
    assert cloud.http.get("/api/v1/accounts/ACC-DEMO-0204/transactions", headers=cloud.headers("agentB")).status_code in {403, 404}

    events = [json.loads(r["data"]) for r in cloud.sql("SELECT data FROM audit_events")]
    assert {"IMPORT_FETCH_QUEUED", "IMPORT_COMPLETED"} <= {e["action"] for e in events}
    # The audit writer keys B10 objects by event ID through S3PrivateObjects, which accepts only canonical UUIDs.
    for e in events:
        assert str(uuid.UUID(e["id"])) == e["id"], e["action"]
    # Fetch events use the entity type the Admin audit viewer's "Import run" filter selects.
    assert {e["entityType"] for e in events if e["action"].startswith("IMPORT_FETCH_")} == {"IMPORT"}


def test_tampered_export_is_quarantined_and_never_imported(slice_env):
    cloud, raw, quarantine = slice_env
    run_id = start(cloud, "2026-11-01").json()["runId"]
    summary = pull(raw, quarantine, client=SourceViaManifest(tamper=True))
    assert summary["failed"] == 2 and summary["queued"] == 0
    run = runs(cloud)[run_id]
    assert run["status"] == "FAILED" and run["failureCode"] == "SOURCE_INTEGRITY" and run["quarantined"] is True
    assert run_id in quarantine.objects and b"95000.00" in quarantine.objects[run_id][2]
    assert raw.objects == {} and import_jobs(cloud) == []
    assert cloud.sql("SELECT id FROM records WHERE kind='transaction'") == []


def test_missing_export_fails_the_run(slice_env):
    cloud, raw, quarantine = slice_env
    run_id = start(cloud, "2026-11-01").json()["runId"]
    pull(raw, quarantine, client=SourceViaManifest(status=404))
    run = runs(cloud)[run_id]
    assert run["status"] == "FAILED" and run["failureCode"] == "NO_EXPORT"


def test_unreachable_source_leaves_runs_pending_until_the_attempt_bound(slice_env):
    from app.lambda_handlers import fetch
    cloud, raw, quarantine = slice_env
    run_id = start(cloud, "2026-11-01").json()["runId"]
    down = SourceViaManifest(transport_error=True)
    for attempt in range(1, fetch.MAX_FETCH_ATTEMPTS):
        assert pull(raw, quarantine, client=down)["retrying"] >= 1
        run = runs(cloud)[run_id]
        assert run["status"] == "PENDING" and run["fetchAttempts"] == attempt
    assert len(down.calls) == fetch.TRIES_PER_PULL * 2 * (fetch.MAX_FETCH_ATTEMPTS - 1)  # two runs, quick retries
    pull(raw, quarantine, client=down)
    assert runs(cloud)[run_id]["status"] == "FAILED" and runs(cloud)[run_id]["failureCode"] == "SOURCE_UNAVAILABLE"


def test_pull_defers_runs_beyond_the_batch_or_time_budget(slice_env):
    from app.lambda_handlers import fetch
    cloud, raw, quarantine = slice_env
    for day in range(1, fetch.BATCH + 3):
        start(cloud, f"2026-10-{day:02d}")
    summary = pull(raw, quarantine)
    assert summary["queued"] == fetch.BATCH and summary["deferred"] == 3   # 7 staff runs + 1 daily
    summary = fetch.pull(client=SourceViaManifest(), raw=raw, quarantine=quarantine, time_left=lambda: 1000, sleep=lambda s: None)
    assert summary["queued"] == 0 and summary["deferred"] == 3


# ---------- Processor failure paths ----------

def queued_job(slice_env):
    cloud, raw, quarantine = slice_env
    start(cloud, "2026-11-01")
    pull(raw, quarantine)
    return import_jobs(cloud)[0]["id"]


def test_processor_integrity_failure_is_terminal_and_acknowledged(slice_env):
    from app.aws.storage import ObjectIntegrityError
    from app.lambda_handlers import processor
    cloud, raw, _ = slice_env
    job_id = queued_job(slice_env)
    raw.fail_reads = ObjectIntegrityError("digest differs")
    assert processor.process_one(job_id, store_factory=raw) == "failed"
    job = cloud.sql("SELECT status FROM jobs WHERE id=?", (job_id,))[0]
    run_id = json.loads(cloud.sql("SELECT payload FROM jobs WHERE id=?", (job_id,))[0]["payload"])["runId"]
    assert job["status"] == "FAILED" and runs(cloud)[run_id]["status"] == "FAILED"
    assert processor.process_one(job_id, store_factory=raw) == "duplicate"


def test_processor_transient_failure_retries_then_fails_at_the_bound(slice_env):
    from app.lambda_handlers import processor
    cloud, raw, _ = slice_env
    job_id = queued_job(slice_env)
    raw.fail_reads = RuntimeError("S3 unavailable")
    for attempt in range(1, processor.MAX_ATTEMPTS):
        with pytest.raises(RuntimeError):
            processor.process_one(job_id, store_factory=raw)
        assert cloud.sql("SELECT status,attempts FROM jobs WHERE id=?", (job_id,))[0] == {"status": "PENDING", "attempts": attempt}
    assert processor.process_one(job_id, store_factory=raw) == "failed"
    assert cloud.sql("SELECT status FROM jobs WHERE id=?", (job_id,))[0]["status"] == "FAILED"


def test_processor_lease_blocks_a_concurrent_delivery(slice_env):
    from app.lambda_handlers import processor
    cloud, raw, _ = slice_env
    job_id = queued_job(slice_env)
    now = int(time.time())
    processor._claim(job_id, now)
    with pytest.raises(processor.ClaimHeld):
        processor.process_one(job_id, store_factory=raw, now=now + 10)
    # After the lease ends, a redelivery takes over and completes.
    assert processor.process_one(job_id, store_factory=raw, now=now + processor.LEASE_SECONDS + 1) == "completed"


def test_processor_accepts_only_its_queue(cloud, monkeypatch):
    from app.lambda_handlers import processor
    monkeypatch.setenv("AWS_QUEUE_URL_INGESTION", "https://sqs.ap-southeast-1.amazonaws.com/123456789012/crm-prod-ingestion")
    with pytest.raises(ValueError):
        processor.handler({"mode": "DAILY_IMPORT"}, None)
    foreign = {"Records": [{"messageId": "m1", "eventSource": "aws:sqs",
                            "body": json.dumps({"schemaVersion": 1, "kind": "IMPORT", "jobId": "j1"}),
                            "eventSourceARN": "arn:aws:sqs:ap-southeast-1:123456789012:other-q"}]}
    assert processor.handler(foreign, None) == {"batchItemFailures": [{"itemIdentifier": "m1"}]}
    wrong_kind = {"Records": [{**foreign["Records"][0], "eventSourceARN": "arn:aws:sqs:ap-southeast-1:123456789012:crm-prod-ingestion",
                               "body": json.dumps({"schemaVersion": 1, "kind": "AUDIT", "jobId": "j1"})}]}
    assert processor.handler(wrong_kind, None) == {"batchItemFailures": [{"itemIdentifier": "m1"}]}


def test_processor_refuses_non_import_jobs(slice_env):
    from app.lambda_handlers import processor
    cloud, raw, _ = slice_env
    start(cloud, "2026-11-01")
    other = cloud.sql("SELECT id FROM jobs WHERE kind<>'IMPORT'")[0]["id"]
    for job_id in ("missing", other):
        with pytest.raises(ValueError):
            processor.process_one(job_id, store_factory=raw)


# ---------- runtime, storage and SigV4 adapters ----------

def test_source_role_needs_no_database_and_refuses_one(monkeypatch, tmp_path):
    from app import runtime
    monkeypatch.setattr(runtime, "FIXTURES", tmp_path)
    for name in runtime.LOCAL_ONLY + runtime.COMMON_REQUIRED:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("APP_ENV", "aws")
    monkeypatch.setenv("AWS_ADAPTERS_ENABLED", "1")
    assert runtime.assert_runtime("source") == "aws"
    with pytest.raises(runtime.UnsafeRuntime, match="required"):
        runtime.assert_runtime("worker")
    monkeypatch.setenv("AURORA_CLUSTER_ARN", "arn:aws:rds:ap-southeast-1:123456789012:cluster:crm")
    with pytest.raises(runtime.UnsafeRuntime, match="must not reach the source function"):
        runtime.assert_runtime("source")


KMS = "arn:aws:kms:ap-southeast-1:123456789012:key/1234abcd-12ab-34cd-56ef-1234567890ab"


class HeadOnly:
    def __init__(self, **head):
        self.head = head

    def head_object(self, **params):
        assert params["ChecksumMode"] == "ENABLED" and "VersionId" not in params
        return self.head


def test_current_version_binds_version_size_and_stored_digest():
    from app.aws.storage import ObjectIntegrityError, S3PrivateObjects
    data = b'{"balances":[],"transactions":[]}'
    digest = hashlib.sha256(data).digest()
    head = {"VersionId": "fx-1", "ContentLength": len(data), "ContentType": "application/json",
            "ChecksumSHA256": base64.b64encode(digest).decode(), "ServerSideEncryption": "aws:kms", "SSEKMSKeyId": KMS}
    store = S3PrivateObjects("crm-source", "fixtures/", KMS, client=HeadOnly(**head))
    assert store.current_version("5f0c6a2e-8d3b-4c1a-9e7f-2b6d4a8c0e11") == {
        "versionId": "fx-1", "sha256": digest.hex(), "size": len(data), "mimeType": "application/json"}
    for bad in ({"ChecksumSHA256": ""}, {"VersionId": None}, {"SSEKMSKeyId": "other"}, {"ChecksumSHA256": "AAAA"}):
        store = S3PrivateObjects("crm-source", "fixtures/", KMS, client=HeadOnly(**{**head, **bad}))
        with pytest.raises((ObjectIntegrityError, ValueError)):
            store.current_version("5f0c6a2e-8d3b-4c1a-9e7f-2b6d4a8c0e11")


class FakeHttp:
    def __init__(self, status=200, chunks=(b"{}",)):
        self.status, self.chunks, self.requests = status, chunks, []

    @contextmanager
    def stream(self, method, url, headers):
        self.requests.append((method, url, headers))

        class Response:
            status_code = self.status

            def iter_bytes(inner):
                yield from self.chunks
        yield Response()


def signed_client(http):
    from botocore.credentials import Credentials
    from app.aws.source_api import SignedSourceClient
    return SignedSourceClient(SOURCE_URL, credentials=Credentials("AKIDEXAMPLE", "secret", "token"), http=http)


def test_signed_source_client_signs_and_stays_on_the_source_api():
    from app.aws.common import CloudConfigurationError
    from app.aws.source_api import SignedSourceClient
    http = FakeHttp()
    client = signed_client(http)
    assert client.get(f"{SOURCE_URL}/exports/2026-11-01") == b"{}"
    method, url, headers = http.requests[0]
    assert method == "GET" and headers["Authorization"].startswith("AWS4-HMAC-SHA256 Credential=AKIDEXAMPLE/")
    assert "/ap-southeast-1/execute-api/aws4_request" in headers["Authorization"] and headers["X-Amz-Security-Token"] == "token"
    with pytest.raises(ValueError):
        client.get("https://example.com/exports/2026-11-01")
    for bad in ("http://abcde12345.execute-api.ap-southeast-1.amazonaws.com", f"{SOURCE_URL}/stage",
                "https://abcde12345.execute-api.us-east-1.amazonaws.com"):
        with pytest.raises(CloudConfigurationError):
            SignedSourceClient(bad, credentials=object(), http=FakeHttp())


def test_signed_source_client_errors_carry_status_and_bound_size():
    from app.aws.source_api import MAX_RESPONSE_BYTES, SourceTransportError
    with pytest.raises(SourceTransportError) as missing:
        signed_client(FakeHttp(status=404)).get(f"{SOURCE_URL}/exports/2026-11-01")
    assert missing.value.status == 404
    with pytest.raises(SourceTransportError):
        signed_client(FakeHttp(chunks=[b"x" * (MAX_RESPONSE_BYTES + 1)])).get(f"{SOURCE_URL}/objects/a/a")


# ---------- operator fixture upload ----------

upload_spec = importlib.util.spec_from_file_location("upload_fixture", BACKEND.parent / "scripts" / "upload-source-fixture.py")
upload_fixture = importlib.util.module_from_spec(upload_spec)
upload_spec.loader.exec_module(upload_fixture)


def test_fixture_upload_is_write_once_and_matches_what_the_manifest_reads(tmp_path):
    from app import source_export
    data, fixture = upload_fixture.prepare(upload_fixture.DEFAULT)
    assert fixture == FIXTURE
    store = FakeObjects("source-s3")
    first = upload_fixture.upload("b", "k", data, store=store)
    assert upload_fixture.upload("b", "k", data, store=store)["versionId"] == first["versionId"]   # no-op
    assert set(store.objects) == {source_export.FIXTURE_ID}
    with pytest.raises(SystemExit, match="not overwritten"):
        upload_fixture.upload("b", "k", data + b" ", store=store)
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"transactions": [], "balances": [], "staff": []}))
    with pytest.raises(ValueError):
        upload_fixture.prepare(bad)


def test_day_export_upload_is_write_once_unless_replace_is_given():
    data, fixture = upload_fixture.prepare(BACKEND / "fixtures" / "exports" / "2026-11-01.json")
    store = FakeObjects("source-s3")
    first = upload_fixture.upload("b", "k", data, store=store, day="2026-11-01")
    assert upload_fixture.upload("b", "k", data, store=store, day="2026-11-01")["versionId"] == first["versionId"]   # no-op
    assert set(store.objects) == {"2026-11-01"}
    reexport, _ = upload_fixture.prepare(BACKEND / "fixtures" / "exports" / "2026-11-01.reexport.json")
    with pytest.raises(SystemExit, match="--replace"):
        upload_fixture.upload("b", "k", reexport, store=store, day="2026-11-01")
    replaced = upload_fixture.upload("b", "k", reexport, store=store, day="2026-11-01", replace=True)
    assert replaced["previousVersionId"] == first["versionId"] and replaced["versionId"] != first["versionId"]
    assert store.objects["2026-11-01"][2] == reexport


def test_export_objects_use_day_keys_and_report_a_missing_day_as_none():
    from botocore.exceptions import ClientError
    from app.aws.storage import ExportObjects
    data = b'{"balances":[],"transactions":[]}'
    digest = hashlib.sha256(data).digest()
    head = {"VersionId": "fx-1", "ContentLength": len(data), "ContentType": "application/json",
            "ChecksumSHA256": base64.b64encode(digest).decode(), "ServerSideEncryption": "aws:kms", "SSEKMSKeyId": KMS}

    class Client(HeadOnly):
        def head_object(self, **params):
            self.key = params["Key"]
            if params["Key"].endswith("2026-11-02"):
                raise ClientError({"Error": {"Code": "404"}, "ResponseMetadata": {"HTTPStatusCode": 404}}, "HeadObject")
            if params["Key"].endswith("2026-11-03"):
                raise ClientError({"Error": {"Code": "AccessDenied"}, "ResponseMetadata": {"HTTPStatusCode": 403}}, "HeadObject")
            return self.head
    client = Client(**head)
    store = ExportObjects("crm-source", "exports/", KMS, client=client)
    assert store.current_version_if_present("2026-11-01")["versionId"] == "fx-1" and client.key == "exports/2026-11-01"
    assert store.current_version_if_present("2026-11-02") is None
    with pytest.raises(ClientError):
        store.current_version_if_present("2026-11-03")   # only a missing object means "no export"
    with pytest.raises(ValueError):
        store.current_version_if_present("2026-13-45")   # not a calendar day, and not a registration UUID
