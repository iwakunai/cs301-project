"""Assessment identity/role boundaries against offline SQL and Cognito doubles."""
from dataclasses import replace
import importlib.util
from pathlib import Path
import uuid

import pytest

from test_cloud_runtime import cloud  # noqa: F401

spec = importlib.util.spec_from_file_location("assessment_provision", Path(__file__).parents[2] / "scripts/provision-assessment.py")
operator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(operator)


def identities():
    return {email: str(uuid.uuid4()) for email in ("admin@crm.com", "agent1@crm.com")}


def linked(cloud, monkeypatch):
    from app import db
    monkeypatch.setenv("ASSESSMENT_ACCESS_ENABLED", "1")
    subs = identities()
    with db.tx() as c:
        operator.provision(c, subs, apply=True)
    return subs


def headers(cloud, sub, provider="assessment", **options):
    value = cloud.verifier.issue(sub, **options)
    cloud.verifier.tokens[value] = replace(cloud.verifier.tokens[value], provider=provider)
    return {"Authorization": "Bearer " + value, "Origin": "https://crm.example.test"}


def test_preview_is_read_only_and_apply_is_idempotent(cloud):
    from app import db
    subs = identities()
    before = cloud.sql("SELECT COUNT(*) AS n FROM records WHERE kind='user'")[0]["n"]
    with db.tx() as c:
        assert all(r["action"] == "would-create" for r in operator.provision(c, subs))
    assert cloud.sql("SELECT COUNT(*) AS n FROM records WHERE kind='user'")[0]["n"] == before
    with db.tx() as c:
        result = operator.provision(c, subs, apply=True)
    with db.tx() as c:
        again = operator.provision(c, subs, apply=True)
    assert [r["id"] for r in result] == [r["id"] for r in again]
    assert all(r["action"] == "unchanged" for r in again)
    assert cloud.sql("SELECT COUNT(*) AS n FROM records WHERE kind='user'")[0]["n"] == before + 2


@pytest.mark.parametrize("email,role", [("admin@crm.com", "ADMIN"), ("agent1@crm.com", "AGENT")])
def test_only_mapped_assessment_accounts_get_their_own_roles(cloud, monkeypatch, email, role):
    subs = linked(cloud, monkeypatch)
    response = cloud.http.get("/api/v1/auth/session", headers=headers(cloud, subs[email]))
    assert response.status_code == 200
    assert response.json()["user"]["role"] == role
    assert response.json()["user"]["identityProvider"] == "assessment"


def test_assessment_subject_cannot_authenticate_as_staff_or_impersonate_staff_subject(cloud, monkeypatch):
    subs = linked(cloud, monkeypatch)
    assert cloud.http.get("/api/v1/auth/session", headers=headers(cloud, subs["admin@crm.com"], "staff")).status_code == 403
    assert cloud.http.get("/api/v1/auth/session", headers=headers(cloud, cloud.subs["root"])).status_code == 403
    assert cloud.http.get("/api/v1/auth/session", headers=headers(cloud, str(uuid.uuid4()))).status_code == 403


def test_staging_and_deactivation_also_block_already_open_sessions(cloud, monkeypatch):
    from app import db, records
    subs = linked(cloud, monkeypatch)
    h = headers(cloud, subs["agent1@crm.com"])
    response = cloud.http.get("/api/v1/auth/session", headers=h)
    user = response.json()["user"]
    monkeypatch.setenv("ASSESSMENT_ACCESS_ENABLED", "0")
    assert cloud.http.get("/api/v1/auth/session", headers=h).status_code == 403
    monkeypatch.setenv("ASSESSMENT_ACCESS_ENABLED", "1")
    with db.tx() as c:
        user["status"] = "DISABLED"
        records.save(c, "user", user, expected=user["version"])
    assert cloud.http.get("/api/v1/auth/session", headers=h).status_code == 403


def test_agent_admin_and_root_boundaries_remain_authoritative(cloud, monkeypatch):
    subs = linked(cloud, monkeypatch)
    agent = headers(cloud, subs["agent1@crm.com"])
    admin = headers(cloud, subs["admin@crm.com"])
    assert cloud.http.get("/api/v1/users", headers=agent).status_code == 403
    assert cloud.http.post("/api/v1/users", headers=admin, json={"name":"Another Admin", "email":"another@example.test", "role":"ADMIN"}).status_code == 403
    assert cloud.http.get("/api/v1/users", headers=admin).status_code == 200
    setup = cloud.http.post("/api/v1/auth/cloud/mfa/setup", headers=headers(cloud, subs["admin@crm.com"], scopes=["aws.cognito.signin.user.admin"]))
    assert setup.status_code == 409


def test_operator_conflict_never_escalates(cloud, monkeypatch):
    from app import db, records
    subs = linked(cloud, monkeypatch)
    with db.tx() as c:
        user = next(u for u in records.list_records(c, "user") if u.get("email") == "agent1@crm.com")
        user["role"] = "ROOT"
        records.save(c, "user", user, expected=user["version"])
    with pytest.raises(ValueError, match="conflicts"):
        with db.tx() as c:
            operator.provision(c, subs, apply=True)
    with pytest.raises(ValueError):
        with db.tx() as c:
            operator.provision(c, {"other@example.test":str(uuid.uuid4())}, apply=True)


def test_second_account_conflict_rolls_back_a_new_first_account(cloud):
    from app import db, records
    with db.tx() as c:
        records.save(c, "user", {"id":"existing-test-agent", "email":"agent1@crm.com", "name":"Existing",
                     "role":"AGENT", "status":"ACTIVE", "version":1})
    with pytest.raises(ValueError):
        with db.tx() as c:
            operator.provision(c, identities(), apply=True)
    with db.tx() as c:
        assert not any(u.get("email") == "admin@crm.com" for u in records.list_records(c, "user"))


@pytest.mark.parametrize("change", [{"Enabled":False}, {"UserStatus":"UNCONFIRMED"},
                                   {"email":"other@example.test"}, {"email_verified":"false"}, {"sub":"invalid"}])
def test_operator_identity_lookup_rejects_unusable_or_different_accounts(change):
    from app.aws.cognito_admin import CognitoStaffAdmin, StaffIdentityError
    values={"email":"admin@crm.com", "email_verified":"true", "sub":str(uuid.uuid4())}
    values.update({k:v for k,v in change.items() if k in values})
    response={"Enabled":True,"UserStatus":"FORCE_CHANGE_PASSWORD",**{k:v for k,v in change.items() if k not in values},
              "UserAttributes":[{"Name":k,"Value":v} for k,v in values.items()]}
    class ReadOnlyCognito:
        def admin_get_user(self, **kwargs):
            assert kwargs == {"UserPoolId":"ap-southeast-1_Assessment","Username":"admin@crm.com"}
            return response
    with pytest.raises(StaffIdentityError):
        CognitoStaffAdmin("ap-southeast-1_Assessment",client=ReadOnlyCognito()).assessment_identity("admin@crm.com")


def test_operator_identity_lookup_accepts_confirmed_and_first_password_accounts_without_email():
    from app.aws.cognito_admin import CognitoStaffAdmin
    sub=str(uuid.uuid4())
    class ReadOnlyCognito:
        state="FORCE_CHANGE_PASSWORD"
        def admin_get_user(self, **kwargs):
            return {"Enabled":True,"UserStatus":self.state,"UserAttributes":[
                {"Name":"email","Value":"admin@crm.com"},{"Name":"email_verified","Value":"true"},{"Name":"sub","Value":sub}]}
    sdk=ReadOnlyCognito()
    admin=CognitoStaffAdmin("ap-southeast-1_Assessment",client=sdk)
    assert admin.assessment_identity("admin@crm.com") == sub
    sdk.state="CONFIRMED"
    assert admin.assessment_identity("admin@crm.com") == sub
    with pytest.raises(ValueError):
        admin.assessment_identity("unapproved@example.test")


@pytest.mark.parametrize("apply", [False, True])
@pytest.mark.parametrize("account_matches", [False, True])
def test_operator_entrypoint_uses_real_client_factory_and_bound_foundation(cloud, monkeypatch, capsys, apply, account_matches):
    """Run the script with offline SDK/SQL doubles instead of bypassing its preflight."""
    import boto3
    import json
    from types import SimpleNamespace
    from cloud_harness import ACCOUNT
    from test_cloud_runtime import cloud_env
    config = {**cloud_env(), "ASSESSMENT_USER_POOL_ID": "ap-southeast-1_Assessment",
              "ASSESSMENT_CLIENT_ID": "assessmentclient", "ASSESSMENT_ACCESS_ENABLED": "0"}
    stack = {"account_id": ACCOUNT, "backend_env": {"core": config}}
    monkeypatch.setattr(operator.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout=json.dumps(stack)))
    subs = identities()
    calls = []
    class STS:
        def get_caller_identity(self):
            return {"Account": ACCOUNT if account_matches else "000000000000"}
    class Cognito:
        def admin_get_user(self, **kwargs):
            assert kwargs["UserPoolId"] == config["ASSESSMENT_USER_POOL_ID"]
            email = kwargs["Username"]
            return {"Enabled": True, "UserStatus": "FORCE_CHANGE_PASSWORD", "UserAttributes": [
                {"Name": "email", "Value": email}, {"Name": "email_verified", "Value": "true"},
                {"Name": "sub", "Value": subs[email]}]}
    def client(service, **kwargs):
        calls.append(service)
        assert kwargs["region_name"] == "ap-southeast-1"
        assert kwargs["config"].retries["total_max_attempts"] == 1
        return {"sts": STS(), "cognito-idp": Cognito()}[service]
    monkeypatch.setattr(boto3, "client", client)
    execute = cloud.rds.execute_statement
    def sql(**kwargs):
        if kwargs["sql"] == "SELECT pg_advisory_xact_lock(301202611)":
            # SQLite lacks PostgreSQL locks; this checks only the operator call path.
            return {"records": []}
        return execute(**kwargs)
    monkeypatch.setattr(cloud.rds, "execute_statement", sql)
    before = cloud.sql("SELECT COUNT(*) AS n FROM staff_identities")[0]["n"]
    args = ["--apply", "--confirm", "link-assessment-accounts"] if apply else []
    if not account_matches:
        assert operator.main(args) == 1
        captured = capsys.readouterr()
        assert "aws-account (ValueError)" in captured.err
        assert not captured.out
        assert calls == ["sts"]
        assert cloud.sql("SELECT COUNT(*) AS n FROM staff_identities")[0]["n"] == before
        return
    assert operator.run(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["applied"] is apply
    assert [(r["email"], r["role"], r["action"]) for r in result["accounts"]] == [
        ("admin@crm.com", "ADMIN", "created" if apply else "would-create"),
        ("agent1@crm.com", "AGENT", "created" if apply else "would-create")]
    assert calls == ["sts", "cognito-idp"]
    assert cloud.sql("SELECT COUNT(*) AS n FROM staff_identities")[0]["n"] == before + (2 if apply else 0)


@pytest.mark.parametrize("provider_code,expected", [
    ("AccessDeniedException", "AccessDeniedException"),
    ("UserNotFoundException", "UserNotFoundException"),
    ("InvalidClientTokenId", "InvalidClientTokenId"),
    ("private-marker-code", "UnexpectedError"),
])
def test_operator_failure_reports_only_stage_and_allowlisted_code(monkeypatch, capsys, provider_code, expected):
    from botocore.exceptions import ClientError
    def fail(argv):
        with operator.stage("aws-account"):
            raise ClientError({"Error": {"Code": provider_code, "Message": "private-marker-message"},
                               "ResponseMetadata": {"RequestId": "private-marker-request"}}, "GetCallerIdentity")
    monkeypatch.setattr(operator, "run", fail)
    assert operator.main([]) == 1
    captured = capsys.readouterr()
    assert f"aws-account ({expected})" in captured.err
    assert "private-marker" not in captured.err + captured.out
    assert "Traceback" not in captured.err


def test_cognito_failure_preserves_safe_code_without_provider_message(monkeypatch, capsys):
    from app.aws.cognito_admin import StaffIdentityError
    def fail(argv):
        with operator.stage("cognito-agent"):
            raise StaffIdentityError("private-marker-message", "AssessmentIdentityInvalid")
    monkeypatch.setattr(operator, "run", fail)
    assert operator.main([]) == 1
    assert "cognito-agent (AssessmentIdentityInvalid)" in capsys.readouterr().err
