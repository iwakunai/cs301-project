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
