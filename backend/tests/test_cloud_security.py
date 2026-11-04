"""Cloud security HTTP contracts over the offline Data API harness; no AWS calls."""
import json
import time
import uuid

import pytest

from app.aws.account_security import AccountSecurityError
from test_cloud_runtime import cloud  # noqa: F401 - shared isolated cloud fixture

SCOPE = ("openid", "aws.cognito.signin.user.admin")
PASSWORD = {"currentPassword": "Synthetic-Previous!42", "newPassword": "Synthetic-Replacement!43"}


class FakeSecurity:
    def __init__(self):
        self.calls, self.failure, self.after_change = [], None, None

    def change_password(self, token, previous, proposed):
        self.calls.append(("password", token, previous, proposed))
        if self.failure:
            raise self.failure
        if self.after_change:
            self.after_change()

    def associate(self, token):
        self.calls.append(("associate", token))
        if self.failure:
            raise self.failure
        return "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"

    def verify(self, token, code):
        self.calls.append(("verify", token, code))
        if self.failure:
            raise self.failure


@pytest.fixture
def account(cloud, monkeypatch):
    from app import cloud_security
    fake = FakeSecurity()
    monkeypatch.setattr(cloud_security, "_provider", fake)
    return fake


def headers(cloud, who="agentA", **options):
    return cloud.headers(who, scopes=SCOPE, **options)


def start(cloud, h):
    response = cloud.http.post("/api/v1/auth/cloud/mfa/setup", headers=h)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("who", ["root", "admin", "agentA"])
def test_password_change_uses_only_own_token_and_revokes_crm_sessions(cloud, account, who):
    h, other = headers(cloud, who), headers(cloud, who)
    cloud.http.get("/api/v1/auth/session", headers=other)
    response = cloud.http.post("/api/v1/auth/cloud/change-password", json=PASSWORD, headers=h)
    assert response.status_code == 200, response.text
    assert account.calls == [("password", h["Authorization"][7:], PASSWORD["currentPassword"], PASSWORD["newPassword"])]
    for session in (h, other):
        assert cloud.http.get("/api/v1/auth/session", headers=session).status_code == 401
    assert cloud.sql("SELECT COUNT(*) AS n FROM credentials")[0]["n"] == 0
    events = [json.loads(row["data"]) for row in cloud.sql("SELECT data FROM audit_events")]
    assert any(event["action"] == "PASSWORD_CHANGE" and event["outcome"] == "SUCCESS" for event in events)
    retained = json.dumps(events)
    assert all(value not in retained for value in (*PASSWORD.values(), h["Authorization"][7:]))


@pytest.mark.parametrize("h_options,expected", [({}, "SECURITY_SCOPE_REQUIRED"), ({"auth_time": int(time.time())-301, "scopes": SCOPE}, "REAUTH_REQUIRED")])
def test_sensitive_changes_require_verified_scope_and_recent_sign_in(cloud, account, h_options, expected):
    response = cloud.http.post("/api/v1/auth/cloud/change-password", json=PASSWORD, headers=cloud.headers("agentA", **h_options))
    assert response.status_code == 403 and response.json()["detail"]["code"] == expected
    assert account.calls == []


def test_sensitive_changes_require_authentication_and_reject_extra_identity(cloud, account):
    response = cloud.http.post("/api/v1/auth/cloud/change-password", json=PASSWORD)
    assert response.status_code == 401
    response = cloud.http.post("/api/v1/auth/cloud/change-password", json={**PASSWORD, "userId": "usr-root"}, headers=headers(cloud))
    assert response.status_code == 422 and account.calls == []


def test_wrong_password_does_not_revoke_or_change_other_state(cloud, account):
    h = headers(cloud)
    account.failure = AccountSecurityError(403, "SECURITY_NOT_AUTHORIZED", "The current password was not accepted.")
    response = cloud.http.post("/api/v1/auth/cloud/change-password", json=PASSWORD, headers=h)
    assert response.status_code == 403
    assert cloud.http.get("/api/v1/auth/session", headers=h).status_code == 200


def test_pre_change_token_without_a_crm_session_cannot_enter_after_password_change(cloud, account):
    unseen = headers(cloud, auth_time=int(time.time())-60)
    assert cloud.http.post("/api/v1/auth/cloud/change-password", json=PASSWORD, headers=headers(cloud)).status_code == 200
    assert cloud.http.get("/api/v1/auth/session", headers=unseen).status_code == 401


def test_commit_loss_after_provider_success_is_unknown_and_never_retried(cloud, account):
    h = headers(cloud)
    account.after_change = lambda: setattr(cloud.rds, "fail_commit", True)
    response = cloud.http.post("/api/v1/auth/cloud/change-password", json=PASSWORD, headers=h)
    cloud.rds.fail_commit = False
    assert response.status_code == 503 and response.json()["detail"]["code"] == "OUTCOME_UNKNOWN"
    assert len(account.calls) == 1


def test_session_list_is_private_and_revoke_blocks_refreshed_token(cloud, account):
    origin, other_origin = str(uuid.uuid4()), str(uuid.uuid4())
    a, other = headers(cloud, origin_jti=origin), headers(cloud, origin_jti=other_origin)
    b = headers(cloud, "agentB")
    for h in (a, other, b):
        assert cloud.http.get("/api/v1/auth/session", headers=h).status_code == 200
    sessions = cloud.http.get("/api/v1/auth/sessions", headers=a).json()["sessions"]
    assert len(sessions) == 2 and sum(item["current"] for item in sessions) == 1
    assert origin not in json.dumps(sessions) and other_origin not in json.dumps(sessions)
    target = next(item["id"] for item in sessions if not item["current"])
    assert cloud.http.delete("/api/v1/auth/sessions/"+target, headers=a).status_code == 200
    refreshed = headers(cloud, origin_jti=other_origin)
    assert cloud.http.get("/api/v1/auth/session", headers=refreshed).status_code == 401
    assert cloud.http.get("/api/v1/auth/session", headers=a).status_code == 200
    assert cloud.http.get("/api/v1/auth/session", headers=b).status_code == 200
    assert account.calls == []


def test_revoke_cannot_target_another_staff_member_and_needs_recent_auth(cloud, account):
    a, b = headers(cloud), headers(cloud, "agentB")
    b_id = cloud.http.get("/api/v1/auth/sessions", headers=b).json()["sessions"][0]["id"]
    assert cloud.http.delete("/api/v1/auth/sessions/"+b_id, headers=a).status_code == 200
    assert cloud.http.get("/api/v1/auth/session", headers=b).status_code == 200
    old = headers(cloud, auth_time=int(time.time())-301)
    assert cloud.http.post("/api/v1/auth/sessions/revoke-others", headers=old).status_code == 403


def test_revoke_others_keeps_current_and_returns_no_other_users(cloud, account):
    a, other = headers(cloud), headers(cloud)
    cloud.http.get("/api/v1/auth/session", headers=other)
    assert cloud.http.post("/api/v1/auth/sessions/revoke-others", headers=a).status_code == 200
    assert cloud.http.get("/api/v1/auth/session", headers=a).status_code == 200
    assert cloud.http.get("/api/v1/auth/session", headers=other).status_code == 401


def test_mfa_setup_persists_no_private_key_and_binds_user_session_and_setup(cloud, account):
    h = headers(cloud)
    setup = start(cloud, h)
    stored = cloud.sql("SELECT * FROM cloud_mfa_setups")
    assert setup["secret"] not in json.dumps(stored)
    assert stored[0]["setup_id"] == setup["setupId"]
    for stranger in (headers(cloud, "agentB"), headers(cloud)):
        response = cloud.http.post("/api/v1/auth/cloud/mfa/confirm", json={"setupId": setup["setupId"], "code": "123456"}, headers=stranger)
        assert response.status_code == 409
    response = cloud.http.post("/api/v1/auth/cloud/mfa/confirm", json={"setupId": setup["setupId"], "code": "123456"}, headers=h)
    assert response.status_code == 200
    assert cloud.sql("SELECT * FROM cloud_mfa_setups") == []
    assert cloud.http.get("/api/v1/auth/session", headers=h).status_code == 401
    assert [call[0] for call in account.calls] == ["associate", "verify"]


def test_mfa_wrong_codes_are_bounded_and_attempts_commit(cloud, account):
    h = headers(cloud)
    setup = start(cloud, h)
    account.failure = AccountSecurityError(422, "INVALID_CODE", "Wrong code.")
    for _ in range(5):
        response = cloud.http.post("/api/v1/auth/cloud/mfa/confirm", json={"setupId": setup["setupId"], "code": "123456"}, headers=h)
        assert response.status_code == 422
    response = cloud.http.post("/api/v1/auth/cloud/mfa/confirm", json={"setupId": setup["setupId"], "code": "123456"}, headers=h)
    assert response.status_code == 409
    assert cloud.sql("SELECT attempts FROM cloud_mfa_setups")[0]["attempts"] == 5


def test_replaced_expired_and_discarded_setup_cannot_be_verified(cloud, account):
    h = headers(cloud)
    first, second = start(cloud, h), start(cloud, h)
    assert cloud.http.post("/api/v1/auth/cloud/mfa/confirm", json={"setupId": first["setupId"], "code": "123456"}, headers=h).status_code == 409
    assert cloud.http.delete("/api/v1/auth/cloud/mfa/setup/"+second["setupId"], headers=h).status_code == 200
    assert cloud.http.post("/api/v1/auth/cloud/mfa/confirm", json={"setupId": second["setupId"], "code": "123456"}, headers=h).status_code == 409
    third = start(cloud, h)
    cloud.sql("UPDATE cloud_mfa_setups SET expires_at=0")
    assert cloud.http.post("/api/v1/auth/cloud/mfa/confirm", json={"setupId": third["setupId"], "code": "123456"}, headers=h).status_code == 409
    assert not any(call[0] == "verify" for call in account.calls)


def test_uncertain_mfa_result_is_not_replayed(cloud, account):
    h = headers(cloud)
    setup = start(cloud, h)
    account.failure = AccountSecurityError(503, "SECURITY_OUTCOME_UNKNOWN", "Check the account before retrying.")
    payload = {"setupId": setup["setupId"], "code": "123456"}
    assert cloud.http.post("/api/v1/auth/cloud/mfa/confirm", json=payload, headers=h).status_code == 503
    assert cloud.http.post("/api/v1/auth/cloud/mfa/confirm", json=payload, headers=h).status_code == 401
    assert sum(call[0] == "verify" for call in account.calls) == 1


def test_uncertain_password_write_revokes_sessions_without_retry(cloud, account):
    h = headers(cloud)
    account.failure = AccountSecurityError(503, "SECURITY_OUTCOME_UNKNOWN", "Check before retrying.")
    assert cloud.http.post("/api/v1/auth/cloud/change-password", json=PASSWORD, headers=h).status_code == 503
    assert cloud.http.get("/api/v1/auth/session", headers=h).status_code == 401
    assert len(account.calls) == 1


def test_origin_denial_happens_before_security_provider(cloud, account):
    response = cloud.http.post("/api/v1/auth/cloud/change-password", json=PASSWORD, headers={**headers(cloud), "Origin": "https://other.example.test"})
    assert response.status_code == 403 and account.calls == []
