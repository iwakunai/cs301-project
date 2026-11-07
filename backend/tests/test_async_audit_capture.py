"""Asynchronous audit capture of saved revisions (cloud): Core hands references to Capture after the response.

Offline contract checks over the Data API double and a fake Lambda invoker. They are not Lambda, IAM or
capture-failure queue acceptance.
"""
import json
import uuid

import pytest

from test_cloud_runtime import cloud, create_client  # noqa: F401  (fixture)

KEY = "k" * 40
EDGE = {"CloudFront-Viewer-Address": "198.51.100.7:50000", "X-CRM-Edge-Key": KEY}


class FakeInvoker:
    """Stands in for AuditCaptureDispatch. `mode` is queue (record only), unknown, raise or sync (run Capture now)."""

    def __init__(self, mode="queue"):
        self.mode, self.calls = mode, []

    def submit(self, *, event_id, source_kind, source_id):
        payload = {"schemaVersion": 1, "eventId": event_id, "sourceKind": source_kind, "sourceId": source_id}
        self.calls.append(payload)
        if self.mode == "raise":
            raise RuntimeError("invoke failed")
        if self.mode == "unknown":
            return {"eventId": event_id, "status": "UNKNOWN"}
        if self.mode == "sync":
            from app.lambda_handlers import capture
            capture.handler(payload, None)
        return {"eventId": event_id, "status": "ACCEPTED"}


@pytest.fixture
def invoker(cloud, monkeypatch):
    from app import audit
    monkeypatch.setenv("EDGE_ORIGIN_KEY", KEY)
    fake = FakeInvoker()
    audit.set_dispatcher(fake)
    yield fake
    audit.set_dispatcher(None)


def events(cloud, **match):
    found = [json.loads(r["data"]) for r in cloud.sql("SELECT data FROM audit_events")]
    return [e for e in found if all(e.get(k) == v for k, v in match.items())]


def create(cloud):
    response = cloud.http.post("/api/v1/clients", json=__import__("test_cloud_runtime").CLIENT_BODY,
                               headers={**cloud.headers("agentA"), **EDGE})
    assert response.status_code == 201, response.text
    return response


def test_successful_revision_is_captured_after_the_response_by_capture(cloud, invoker):
    from app.lambda_handlers import capture
    response = create(cloud)
    revisions = [r["id"] for r in cloud.sql("SELECT id FROM revision_context")]
    assert revisions
    # Core sent only references, one per revision, and wrote no event for the business action itself.
    assert [c["sourceId"] for c in invoker.calls] == revisions
    assert all(set(c) == {"schemaVersion", "eventId", "sourceKind", "sourceId"} and c["sourceKind"] == "REVISION" and c["eventId"] == c["sourceId"]
               for c in invoker.calls)
    assert events(cloud, action="POST_CLIENTS") == []
    stamped = cloud.sql("SELECT action,request_id,ip_address,ip_source FROM revision_context")
    assert {tuple(r.values()) for r in stamped} == {("POST_CLIENTS", response.headers["X-Request-ID"], "198.51.100.7", "EDGE")}
    # Business work is already committed and visible.
    assert cloud.http.get(f"/api/v1/clients/{response.json()['id']}", headers=cloud.headers("agentA")).status_code == 200

    for payload in invoker.calls:
        assert capture.handler(payload, None) == {"result": "CAPTURED"}
    captured = events(cloud, action="POST_CLIENTS")
    assert sorted(e["id"] for e in captured) == sorted(revisions)
    assert all(e["outcome"] == "SUCCESS" and e["actorUserId"] == "usr-agent-a" and e["requestId"] == response.headers["X-Request-ID"]
               and (e["ipAddress"], e["ipSource"]) == ("198.51.100.7", "EDGE") and e["sourceRevisionId"] == e["id"] for e in captured)
    # Each event is queued for the protected sink like an in-process one.
    assert {"AUDIT"} <= {r["kind"] for r in cloud.sql("SELECT j.kind FROM outbox o JOIN jobs j ON j.id=o.job_id WHERE o.status='PENDING'")}


def test_replayed_invoke_is_a_no_op(cloud, invoker):
    from app.lambda_handlers import capture
    create(cloud)
    first = invoker.calls[0]
    assert capture.handler(first, None) == {"result": "CAPTURED"}
    before = cloud.sql("SELECT COUNT(*) AS n FROM audit_events")[0]["n"]
    assert capture.handler(first, None) == {"result": "EXISTS"}
    assert cloud.sql("SELECT COUNT(*) AS n FROM audit_events")[0]["n"] == before
    assert cloud.sql("SELECT COUNT(*) AS n FROM jobs WHERE kind='AUDIT'")[0]["n"] == before


def test_capture_does_not_overwrite_an_event_written_in_process(cloud, invoker):
    from app.lambda_handlers import capture
    create(cloud)
    rid = invoker.calls[0]["sourceId"]
    from app import audit
    audit.capture_revisions([rid], "POST_CLIENTS")      # the in-process fallback got there first
    assert capture.handler(invoker.calls[0], None) == {"result": "EXISTS"}
    assert len(events(cloud, id=rid)) == 1


@pytest.mark.parametrize("mode", ["unknown", "raise"])
def test_unaccepted_invoke_falls_back_to_in_process_capture(cloud, invoker, mode):
    invoker.mode = mode
    response = create(cloud)                            # the business operation still succeeds
    revisions = [r["id"] for r in cloud.sql("SELECT id FROM revision_context")]
    captured = events(cloud, action="POST_CLIENTS")
    assert sorted(e["id"] for e in captured) == sorted(revisions)
    assert all(e["requestId"] == response.headers["X-Request-ID"] and e["ipAddress"] == "198.51.100.7" for e in captured)


def test_context_save_failure_falls_back_in_process(cloud, invoker, monkeypatch):
    from app import audit

    def broken(*args, **kwargs):
        raise RuntimeError("Data API unavailable")
    monkeypatch.setattr(audit, "stamp_revisions", broken)
    create(cloud)
    assert invoker.calls == []
    assert events(cloud, action="POST_CLIENTS")


def test_reads_denials_and_conflicts_stay_in_process(cloud, invoker):
    created = create(cloud).json()
    invoker.calls.clear()
    cid = created["id"]
    assert cloud.http.get(f"/api/v1/clients/{cid}", headers=cloud.headers("agentA")).status_code == 200
    assert cloud.http.get(f"/api/v1/clients/{cid}", headers=cloud.headers("agentB")).status_code == 403
    stale = cloud.http.patch(f"/api/v1/clients/{cid}", json={"expectedVersion": 99, "city": "Bedok"}, headers=cloud.headers("agentA"))
    assert stale.status_code == 409
    assert invoker.calls == []
    assert {e["outcome"] for e in events(cloud, entityType="CLIENT")} >= {"SUCCESS", "DENIED", "CONFLICT"}


def test_without_a_capture_function_revisions_are_captured_in_process(cloud, monkeypatch):
    monkeypatch.delenv("AUDIT_CAPTURE_FUNCTION_ARN", raising=False)
    create_client(cloud)
    assert events(cloud, action="POST_CLIENTS")
    assert all(r["action"] is None for r in cloud.sql("SELECT action FROM revision_context"))


def test_arn_from_environment_builds_the_dispatcher(cloud, monkeypatch):
    from app import audit
    arn = "arn:aws:lambda:ap-southeast-1:123456789012:function:crm-prod-capture"
    monkeypatch.setenv("AUDIT_CAPTURE_FUNCTION_ARN", arn)
    audit.set_dispatcher(None)
    try:
        assert audit._capture_dispatcher().function_arn == arn
    finally:
        audit.set_dispatcher(None)


@pytest.mark.parametrize("payload", [
    {}, [], "REVISION", None,
    {"schemaVersion": 2, "eventId": str(uuid.uuid4()), "sourceKind": "REVISION", "sourceId": str(uuid.uuid4())},
    {"schemaVersion": 1, "eventId": "not-a-uuid", "sourceKind": "REVISION", "sourceId": "not-a-uuid"},
    {"schemaVersion": 1, "eventId": str(uuid.uuid4()), "sourceKind": "REVISION", "sourceId": str(uuid.uuid4())},   # IDs differ
    {"schemaVersion": 1, "eventId": "A" * 8 + "-" + "A" * 4 + "-4" + "A" * 3 + "-8" + "A" * 3 + "-" + "A" * 12, "sourceKind": "REVISION",
     "sourceId": "A" * 8 + "-" + "A" * 4 + "-4" + "A" * 3 + "-8" + "A" * 3 + "-" + "A" * 12},                      # not canonical
])
def test_capture_refuses_malformed_events(cloud, payload):
    from app.lambda_handlers import capture
    with pytest.raises(ValueError):
        capture.handler(payload, None)


def test_capture_refuses_unbuilt_sources_and_extra_fields(cloud):
    from app.lambda_handlers import capture
    rid = str(uuid.uuid4())
    base = {"schemaVersion": 1, "eventId": rid, "sourceKind": "REVISION", "sourceId": rid}
    for bad in ({**base, "sourceKind": "AUTH_CHECKPOINT"}, {**base, "sourceKind": "JOB_OUTCOME"}, {**base, "body": {"x": 1}}):
        with pytest.raises(ValueError):
            capture.handler(bad, None)


def test_missing_revision_raises_so_the_invoke_is_retried(cloud):
    from app.lambda_handlers import capture
    rid = str(uuid.uuid4())
    with pytest.raises(LookupError):
        capture.handler({"schemaVersion": 1, "eventId": rid, "sourceKind": "REVISION", "sourceId": rid}, None)


def test_unsaved_event_raises_so_the_invoke_is_retried(cloud, invoker, monkeypatch):
    from app import db
    from app.lambda_handlers import capture
    create(cloud)
    real = db.tx

    class Broken:
        def __enter__(self):
            raise RuntimeError("Data API unavailable")

        def __exit__(self, *a):
            return False
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        return real() if calls["n"] <= 1 else Broken()      # the read succeeds, the event insert fails
    monkeypatch.setattr(db, "tx", flaky)
    with pytest.raises(RuntimeError):
        capture.handler(invoker.calls[0], None)


def test_revision_without_saved_context_is_captured_under_the_repair_action(cloud, invoker):
    """Revisions saved before migration 0007 have no stored action or address."""
    from app.lambda_handlers import capture
    create(cloud)
    cloud.sql("UPDATE revision_context SET action=NULL,request_id=NULL,ip_address=NULL,ip_source=NULL")
    capture.handler(invoker.calls[0], None)
    event = events(cloud, id=invoker.calls[0]["sourceId"])[0]
    assert event["action"] == "RETAINED_REVISION_REPAIRED" and "requestId" not in event
    assert (event["ipAddress"], event["ipSource"]) == ("NOT_CAPTURED", "NOT_CAPTURED")


def test_repair_leaves_fresh_revisions_to_their_invoke_but_catches_up_later(cloud, invoker):
    from app import audit
    from app.lambda_handlers import capture
    create(cloud)
    assert capture.handler({"mode": "REPAIR"}, None) == {"repaired": 0}              # just saved: its invoke may still arrive
    assert events(cloud, action="RETAINED_REVISION_REPAIRED") == []
    repaired = audit.reconcile()                                                      # no age limit: the lost-invoke safety net
    assert repaired == len(invoker.calls)
    assert all(e["ipAddress"] == "198.51.100.7" for e in events(cloud, action="RETAINED_REVISION_REPAIRED"))


def test_repair_catches_revisions_older_than_the_wait(cloud, invoker):
    from app.lambda_handlers import capture
    create(cloud)
    cloud.sql("UPDATE revisions SET created_at='2020-01-01T00:00:00+00:00'")
    assert capture.handler({"mode": "REPAIR"}, None) == {"repaired": len(invoker.calls)}


def test_sync_invoker_end_to_end_matches_in_process_content(cloud, invoker):
    invoker.mode = "sync"
    response = create(cloud)
    assert events(cloud, action="POST_CLIENTS")
    assert all(e["requestId"] == response.headers["X-Request-ID"] for e in events(cloud, action="POST_CLIENTS"))
