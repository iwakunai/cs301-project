"""APP_ENV=aws request path offline: Cognito context, cloud sessions, Data API shim, publisher, audit writer.

Uses the real DataAPI/Transaction adapter over tests/cloud_harness.FakeRdsData (SQLite).
These are contract checks; they are not Cognito, IAM, Aurora, SQS or S3 acceptance.
"""
import json
import time
import uuid

import pytest
from fastapi.testclient import TestClient

from cloud_harness import CLUSTER, SECRET, FakeRdsData, migrate

ORIGIN = "https://crm.example.test"
CLIENT_BODY = {"firstName": "Ada", "lastName": "Lim", "dateOfBirth": "1980-05-01", "gender": "Female",
               "email": "ada.lim@example.test", "phone": "+6591234567", "address": "1 Synthetic Road",
               "city": "Singapore", "state": "Singapore", "country": "Singapore", "postalCode": "123456"}
STAFF = {"root": ("usr-root", "ROOT"), "admin": ("usr-admin", "ADMIN"),
         "agentA": ("usr-agent-a", "AGENT"), "agentB": ("usr-agent-b", "AGENT"), "agentC": ("usr-agent-c", "AGENT")}


def cloud_env():
    return {"APP_ENV": "aws", "AWS_ADAPTERS_ENABLED": "1", "AURORA_CLUSTER_ARN": CLUSTER, "AURORA_SECRET_ARN": SECRET,
            "AURORA_DATABASE": "crm", "COGNITO_USER_POOL_ID": "ap-southeast-1_DemoPool", "COGNITO_CLIENT_ID": "democlient",
            "AUTH_ALLOWED_ORIGINS": ORIGIN, "ENABLED_JOB_KINDS": "AUDIT"}


class FakeVerifier:
    def __init__(self):
        self.tokens = {}

    def issue(self, sub, *, auth_time=None, origin_jti=None, scopes=()):
        from app.aws.identity import VerifiedIdentity
        now = int(time.time())
        token = uuid.uuid4().hex
        self.tokens[token] = VerifiedIdentity(sub, "democlient", now, now + 900, auth_time if auth_time is not None else now,
                                              origin_jti or str(uuid.uuid4()), str(uuid.uuid4()), frozenset(scopes))
        return token

    def verify(self, token):
        from app.aws.identity import InvalidAccessToken
        if token not in self.tokens:
            raise InvalidAccessToken("Invalid access token.")
        return self.tokens[token]


class FakeAdmin:
    def __init__(self):
        self.created, self.disabled, self.enabled_subs, self.fail_disable = [], [], set(), False

    def create(self, email, name, *, reuse_unmapped=None):
        sub = str(uuid.uuid4())
        self.created.append((email, name, sub))
        self.enabled_subs.add(sub)
        return sub

    def disable(self, sub):
        from app.aws.cognito_admin import StaffIdentityError
        if self.fail_disable:
            raise StaffIdentityError("Staff identity could not be disabled.", "InternalErrorException")
        self.disabled.append(sub)
        self.enabled_subs.discard(sub)

    def is_enabled(self, sub):
        return sub in self.enabled_subs


class Cloud:
    def __init__(self, client, rds, verifier, admin, subs):
        self.http, self.rds, self.verifier, self.admin, self.subs = client, rds, verifier, admin, subs

    def headers(self, who, **kwargs):
        return {"Authorization": "Bearer " + self.verifier.issue(self.subs[who], **kwargs), "Origin": ORIGIN}

    def sql(self, query, args=()):
        from app import db
        with db.tx() as c:
            return [dict(r) for r in c.execute(query, args).fetchall()]


@pytest.fixture
def cloud(tmp_path, monkeypatch):
    from app import auth_cloud, db, db_dataapi, records, runtime
    from app.aws.data_api import DataAPI
    from app.main import app
    path = tmp_path / "cloud.db"
    migrate(path)
    for name in runtime.LOCAL_ONLY:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(runtime, "FIXTURES", tmp_path / "no-fixtures")  # the image ships none
    for name, value in {**cloud_env(), "AUTH_ALLOWED_ORIGINS": ORIGIN}.items():
        monkeypatch.setenv(name, value)
    rds = FakeRdsData(path)
    monkeypatch.setattr(db_dataapi, "_api", DataAPI(CLUSTER, SECRET, "crm", client=rds))
    verifier, admin = FakeVerifier(), FakeAdmin()
    auth_cloud.set_verifier(verifier)
    auth_cloud.set_staff_admin(admin)
    subs = {}
    with db.tx() as c:
        for who, (user_id, role) in STAFF.items():
            records.save(c, "user", {"id": user_id, "name": who, "email": f"{who.lower()}@example.test", "role": role,
                                     "status": "ACTIVE", "version": 1, "createdAt": records.now(), "updatedAt": records.now()})
            subs[who] = str(uuid.uuid4())
            admin.enabled_subs.add(subs[who])
            c.execute("INSERT INTO staff_identities(sub,user_id,created_at) VALUES(?,?,?)", (subs[who], user_id, 0))
    yield Cloud(TestClient(app), rds, verifier, admin, subs)
    auth_cloud.set_verifier(None)
    auth_cloud.set_staff_admin(None)


def create_client(cloud, who="agentA", **changes):
    response = cloud.http.post("/api/v1/clients", json={**CLIENT_BODY, **changes}, headers=cloud.headers(who))
    assert response.status_code == 201, response.text
    return response.json()


def test_health_reports_cloud_database(cloud):
    body = cloud.http.get("/health").json()
    assert body["environment"] == "aws" and body["database"] == "aurora-data-api" and body["awsReady"] is True
    assert body["enabledJobKinds"] == ["AUDIT"]
    # Went through the Data API adapter with translated named parameters, never the local driver.
    created = create_client(cloud)
    assert created["id"] and cloud.rds.statements and not any("?" in sql for sql in cloud.rds.statements)
    assert any(":p0" in sql for sql in cloud.rds.statements)


def test_bearer_token_required_and_mapping_is_the_authority(cloud):
    assert cloud.http.get("/api/v1/auth/session").status_code == 401
    assert cloud.http.get("/api/v1/auth/session", headers={"Authorization": "Bearer unknown"}).status_code == 401
    stranger = {"Authorization": "Bearer " + cloud.verifier.issue(str(uuid.uuid4()))}
    response = cloud.http.get("/api/v1/auth/session", headers=stranger)
    assert response.status_code == 403 and response.json()["detail"]["code"] == "STAFF_NOT_PROVISIONED"


def test_session_contract_and_single_login_audit_per_sign_in(cloud):
    origin, signed_in = str(uuid.uuid4()), int(time.time()) - 120
    for _ in range(2):  # a refreshed token keeps origin_jti: same session, one LOGIN_COMPLETE
        headers = cloud.headers("agentA", auth_time=signed_in, origin_jti=origin)
        body = cloud.http.get("/api/v1/auth/session", headers=headers).json()
    assert body["user"]["id"] == "usr-agent-a"
    assert body["absoluteExpiresAt"] == (signed_in + 3600) * 1000
    assert body["authenticatedAt"] == signed_in * 1000
    rows = cloud.sql("SELECT created_at,auth_time FROM cloud_sessions WHERE id=?", (origin,))
    assert rows == [{"created_at": signed_in, "auth_time": signed_in}]
    logins = [e for e in cloud.sql("SELECT data FROM audit_events") if json.loads(e["data"])["action"] == "LOGIN_COMPLETE"]
    assert len(logins) == 1


def test_idle_timeout_is_moved_only_by_explicit_activity(cloud):
    origin = str(uuid.uuid4())
    headers = cloud.headers("agentA", origin_jti=origin)
    assert cloud.http.get("/api/v1/auth/session", headers=headers).status_code == 200
    stale = int(time.time()) - 800
    cloud.sql("UPDATE cloud_sessions SET last_activity=? WHERE id=?", (stale, origin))
    assert cloud.http.get("/api/v1/clients", headers=headers).status_code == 200
    assert cloud.sql("SELECT last_activity FROM cloud_sessions WHERE id=?", (origin,))[0]["last_activity"] == stale
    assert cloud.http.post("/api/v1/auth/activity", headers=headers).status_code == 400  # foreground header required
    assert cloud.http.post("/api/v1/auth/activity", headers={**headers, "X-User-Activity": "1"}).status_code == 200
    assert cloud.sql("SELECT last_activity FROM cloud_sessions WHERE id=?", (origin,))[0]["last_activity"] > stale
    cloud.sql("UPDATE cloud_sessions SET last_activity=? WHERE id=?", (int(time.time()) - 901, origin))
    response = cloud.http.get("/api/v1/auth/session", headers=headers)
    assert response.status_code == 401 and response.json()["detail"]["code"] == "SESSION_EXPIRED"


def test_absolute_limit_and_logout(cloud):
    old = cloud.headers("agentA", auth_time=int(time.time()) - 3601)
    assert cloud.http.get("/api/v1/auth/session", headers=old).status_code == 401
    headers = cloud.headers("agentA")
    assert cloud.http.post("/api/v1/auth/logout", headers=headers).json() == {"acknowledged": True}
    assert cloud.http.get("/api/v1/auth/session", headers=headers).status_code == 401


@pytest.mark.parametrize("method,path", [
    ("POST", "/api/v1/auth/login/start"), ("POST", "/api/v1/auth/login"), ("GET", "/api/v1/auth/login/challenge"),
    ("POST", "/api/v1/auth/change-password"), ("POST", "/api/v1/auth/mfa/setup"), ("POST", "/api/v1/auth/recovery-codes"),
    ("POST", "/api/v1/auth/forgot-password"), ("POST", "/api/v1/auth/reset-password"),
    ("POST", "/api/v1/auth/reauthenticate"), ("POST", "/api/v1/users/usr-agent-a/password-recovery"),
])
def test_identity_provider_routes_are_not_served_on_cloud(cloud, method, path):
    response = cloud.http.request(method, path, headers={"Origin": ORIGIN}, json={})
    assert response.status_code == 404 and response.json()["detail"]["code"] == "MANAGED_BY_IDENTITY_PROVIDER"


def test_origin_allowlist_still_applies(cloud):
    headers = {**cloud.headers("agentA"), "Origin": "http://localhost:3000"}
    response = cloud.http.post("/api/v1/clients", json=CLIENT_BODY, headers=headers)
    assert response.status_code == 403 and response.json()["detail"]["code"] == "ORIGIN_DENIED"


def test_g2_g3_g7_client_lifecycle_ownership_conflict_and_audit_rows(cloud):
    created = create_client(cloud)
    edit = cloud.http.patch(f"/api/v1/clients/{created['id']}", json={"expectedVersion": 1, "city": "Jurong"},
                            headers=cloud.headers("agentA"))
    assert edit.status_code == 200 and edit.json()["version"] == 2
    stale = cloud.http.patch(f"/api/v1/clients/{created['id']}", json={"expectedVersion": 1, "city": "Bedok"},
                             headers=cloud.headers("agentA"))
    assert stale.status_code == 409 and stale.json()["detail"]["code"] == "VERSION_CONFLICT"
    verified = cloud.http.post(f"/api/v1/clients/{created['id']}/verify", json={"expectedVersion": 2, "reason": "Passport sighted"},
                               headers=cloud.headers("agentA"))
    assert verified.json()["status"] == "ACTIVE"
    account = cloud.http.post(f"/api/v1/clients/{created['id']}/accounts", headers=cloud.headers("agentA"),
                              json={"accountType": "CHECKING", "currency": "SGD", "branch": "Main", "initialDepositDecimal": "0"})
    assert account.status_code == 201
    for method in ("get", "patch"):
        denied = getattr(cloud.http, method)(f"/api/v1/clients/{created['id']}", headers=cloud.headers("agentB"),
                                             **({"json": {"expectedVersion": 3, "city": "Tampines"}} if method == "patch" else {}))
        assert denied.status_code == 403 and denied.json()["detail"]["code"] == "FORBIDDEN_OWNERSHIP"
    events = [json.loads(r["data"]) for r in cloud.sql("SELECT data FROM audit_events")]
    assert {"DENIED", "CONFLICT", "SUCCESS"} <= {e["outcome"] for e in events}
    assert all(e["ipAddress"] == "NOT_CAPTURED" for e in events)
    pending = cloud.sql("SELECT j.kind FROM outbox o JOIN jobs j ON j.id=o.job_id WHERE o.status='PENDING'")
    assert {"AUDIT", "NOTIFICATION"} <= {r["kind"] for r in pending}


def test_g4_admin_profile_view_without_financial_facts(cloud):
    created = create_client(cloud)
    view = cloud.http.get(f"/api/v1/clients/{created['id']}", headers=cloud.headers("admin"))
    assert view.status_code == 200 and "assignedAgentId" not in view.json()
    assert cloud.http.get(f"/api/v1/clients/{created['id']}/accounts", headers=cloud.headers("admin")).status_code == 403


def test_g5_provisioning_uses_cognito_then_sql_mapping(cloud):
    stale = cloud.headers("root", auth_time=int(time.time()) - 600)
    body = {"name": "New Admin", "email": "new.admin@example.test", "role": "ADMIN"}
    response = cloud.http.post("/api/v1/users", json=body, headers=stale)
    assert response.status_code == 403 and response.json()["detail"]["code"] == "REAUTH_REQUIRED"
    created = cloud.http.post("/api/v1/users", json=body, headers=cloud.headers("root"))
    assert created.status_code == 201, created.text
    email, _, sub = cloud.admin.created[-1]
    assert email == body["email"]
    assert cloud.sql("SELECT user_id FROM staff_identities WHERE sub=?", (sub,)) == [{"user_id": created.json()["id"]}]
    assert cloud.sql("SELECT COUNT(*) AS n FROM credentials")[0]["n"] == 0  # no local credential on cloud
    duplicate = cloud.http.post("/api/v1/users", json=body, headers=cloud.headers("root"))
    assert duplicate.status_code == 409 and len(cloud.admin.created) == 1
    wrong_tier = cloud.http.post("/api/v1/users", json={**body, "email": "x@example.test", "role": "AGENT"}, headers=cloud.headers("root"))
    assert wrong_tier.status_code == 403


@pytest.mark.parametrize("cognito_fails", [False, True])
def test_g6_departure_blocks_next_call_revokes_sessions_and_disables_identity(cloud, cognito_fails):
    create_client(cloud, "agentC", email="c.client@example.test", phone="+6598765432")
    agent = cloud.headers("agentC")
    assert cloud.http.get("/api/v1/clients", headers=agent).status_code == 200
    cloud.admin.fail_disable = cognito_fails
    response = cloud.http.post("/api/v1/users/usr-agent-c/disable", headers=cloud.headers("admin"),
                               json={"reason": "Left the bank", "expectedVersion": 1, "reassignToUserId": "usr-agent-a"})
    assert response.status_code == 200 and response.json()["reassignedCount"] == 1
    after = cloud.http.get("/api/v1/clients", headers=agent)
    assert after.status_code == 403 and after.json()["detail"]["code"] == "STAFF_DISABLED"
    assert all(r["revoked_at"] for r in cloud.sql("SELECT revoked_at FROM cloud_sessions WHERE user_id='usr-agent-c'"))
    owned = cloud.http.get("/api/v1/clients", headers=cloud.headers("agentA")).json()["items"]
    assert any(c["email"] == "c.client@example.test" for c in owned)
    assert (cloud.subs["agentC"] in cloud.admin.disabled) is not cognito_fails
    if cognito_fails:  # scheduled LIFECYCLE_REPAIR retries the identity disable
        from app import auth_cloud
        cloud.admin.fail_disable = False
        assert auth_cloud.lifecycle_repair()["identitiesDisabled"] == 1
        assert cloud.subs["agentC"] in cloud.admin.disabled


def test_unknown_commit_outcome_is_503_and_not_retried(cloud):
    cloud.rds.fail_commit = True
    response = cloud.http.post("/api/v1/clients", json=CLIENT_BODY, headers=cloud.headers("agentA"))
    cloud.rds.fail_commit = False
    assert response.status_code == 503 and response.json()["detail"]["code"] == "OUTCOME_UNKNOWN"
    assert response.headers["Retry-After"] == "5"


def test_publisher_claims_with_lease_and_sends_audit_kind_only(cloud):
    from app.lambda_handlers import publisher
    create_client(cloud)

    class Sender:
        def __init__(self):
            self.sent = []

        def send(self, kind, job_id):
            self.sent.append((kind, job_id))

    now = int(time.time())
    first, second = Sender(), Sender()
    result = publisher.publish(first, now=now)
    assert result["published"] == len(first.sent) > 0 and {k for k, _ in first.sent} == {"AUDIT"}
    assert publisher.publish(second, now=now)["claimed"] == 0  # already published
    pending_kinds = {r["kind"] for r in cloud.sql("SELECT j.kind FROM outbox o JOIN jobs j ON j.id=o.job_id WHERE o.status='PENDING'")}
    assert "NOTIFICATION" in pending_kinds and "AUDIT" not in pending_kinds


def test_publisher_lease_prevents_double_send_after_failed_send(cloud):
    from app.lambda_handlers import publisher
    create_client(cloud)

    class Broken:
        def send(self, kind, job_id):
            raise RuntimeError("queue unavailable")

    class Sender:
        sent = []

        def send(self, kind, job_id):
            self.sent.append(job_id)

    now = int(time.time())
    assert publisher.publish(Broken(), now=now)["failed"] > 0
    assert publisher.publish(Sender(), now=now + 10)["claimed"] == 0   # inside the 120 s lease
    retried = publisher.publish(Sender(), now=now + publisher.LEASE_SECONDS + 1)
    assert retried["published"] > 0 and len(Sender.sent) == len(set(Sender.sent))


def test_publisher_requires_reviewed_job_kinds(cloud, monkeypatch):
    from app.lambda_handlers import publisher
    monkeypatch.setenv("ENABLED_JOB_KINDS", "AUDIT,UNIMPLEMENTED")
    with pytest.raises(ValueError):
        publisher.publish(object())


class FakeStore:
    bucket = "crm-audit"

    def __init__(self):
        self.objects = {}

    def __call__(self, timestamp):
        return self

    def write_once(self, key, data):
        import hashlib
        digest = hashlib.sha256(data).hexdigest()
        if key in self.objects and self.objects[key] != digest:
            raise ValueError("Audit sink digest conflict")
        self.objects[key] = digest
        return {"key": "audit/2026/11/" + key, "versionId": "v1", "sha256": digest}


def test_audit_writer_delivers_once_and_records_receipt(cloud):
    from app.lambda_handlers import audit_writer
    create_client(cloud)
    jobs = cloud.sql("SELECT id,payload FROM jobs WHERE kind='AUDIT'")
    store = FakeStore()
    for job in jobs:
        audit_writer.write_one(job["id"], store_factory=store)
        audit_writer.write_one(job["id"], store_factory=store)  # redelivery is idempotent
    receipts = cloud.sql("SELECT event_id,sha256 FROM audit_deliveries")
    assert len(receipts) == len(jobs) == len(store.objects)
    import hashlib
    for receipt in receipts:
        data = cloud.sql("SELECT data FROM audit_events WHERE id=?", (receipt["event_id"],))[0]["data"]
        assert receipt["sha256"] == hashlib.sha256(data.encode()).hexdigest()   # B10 object digest equals the SQL event
    assert {r["status"] for r in cloud.sql("SELECT status FROM jobs WHERE kind='AUDIT'")} == {"COMPLETED"}


def test_audit_writer_raises_for_missing_or_foreign_jobs(cloud):
    from app.lambda_handlers import audit_writer
    create_client(cloud)
    notification = cloud.sql("SELECT id FROM jobs WHERE kind='NOTIFICATION'")[0]["id"]
    for job_id in ("missing", notification):
        with pytest.raises(ValueError):
            audit_writer.write_one(job_id, store_factory=FakeStore())


def test_queue_arn_is_derived_from_the_configured_url():
    from app.lambda_handlers.audit_writer import queue_arn
    assert queue_arn("https://sqs.ap-southeast-1.amazonaws.com/123456789012/crm-dev-audit-q") == \
        "arn:aws:sqs:ap-southeast-1:123456789012:crm-dev-audit-q"
    for bad in ("", "https://sqs.us-east-1.amazonaws.com/123456789012/q", "http://sqs.ap-southeast-1.amazonaws.com/1/q"):
        with pytest.raises(ValueError):
            queue_arn(bad)


def audit_rows(cloud, who, **params):
    response = cloud.http.get("/api/v1/audit-events", params={"limit": 100, **params}, headers=cloud.headers(who))
    assert response.status_code == 200, response.text
    return response.json()


def test_audit_log_root_sees_everything_and_admin_never_sees_root(cloud):
    from app import audit
    cloud.http.get("/api/v1/users", headers=cloud.headers("root"))
    cloud.http.get("/api/v1/users", headers=cloud.headers("admin"))
    create_client(cloud)
    audit.capture({"id": "usr-admin", "name": "admin", "role": "ADMIN"}, "TEST_TARGET_ROOT", "USER", "usr-root")
    assert cloud.http.get("/api/v1/audit-events", headers=cloud.headers("agentA")).status_code == 403

    seen = audit_rows(cloud, "root")
    assert {"ROOT", "ADMIN", "AGENT"} <= {e["actorRole"] for e in seen["items"]}
    assert any(e["entityId"] == "usr-root" and e["actorRole"] == "ADMIN" for e in seen["items"])

    hidden = audit_rows(cloud, "admin")
    assert hidden["items"] and hidden["total"] == len(hidden["items"])
    assert not [e for e in hidden["items"] if "usr-root" in (e["actorUserId"], e["entityId"])]
    assert hidden["total"] < seen["total"]
    probe = audit_rows(cloud, "admin", actor="usr-root")
    assert probe["items"] == [] and probe["total"] == 0


def test_staff_list_shows_last_sign_in_from_login_audit(cloud):
    cloud.http.get("/api/v1/users", headers=cloud.headers("agentA"))  # first call of a new session = sign-in
    admin_view = {u["id"]: u for u in cloud.http.get("/api/v1/users", headers=cloud.headers("admin")).json()}
    events = [json.loads(r["data"]) for r in cloud.sql("SELECT data FROM audit_events")]
    mine = [e["timestamp"] for e in events if e["action"] == "LOGIN_COMPLETE" and e["actorUserId"] == "usr-agent-a"]
    assert mine and admin_view["usr-agent-a"]["lastLoginAt"] == max(mine)
    assert admin_view["usr-agent-b"].get("lastLoginAt") in (None, "Never")
    root_view = {u["id"]: u for u in cloud.http.get("/api/v1/users", headers=cloud.headers("root")).json()}
    assert root_view["usr-admin"]["lastLoginAt"] not in (None, "Never")
