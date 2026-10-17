"""Authentication state-machine acceptance against synthetic, isolated stores.

SQLite runs by default. Set TEST_AUTH_DATABASE_URL to an explicitly authorized
local PostgreSQL database to execute every case in a fresh UUID schema. Nothing
uses the existing application's tables. These checks do not establish Cognito,
TLS infrastructure, load, or production deployment acceptance.
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import json
import os
from threading import Barrier
from uuid import uuid4
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import pytest
from fastapi.testclient import TestClient


PREFIX = "/api/v1/auth"
AGENT = "weiming.tan@staff.scroogebank.internal"
OTHER_AGENT = "sarah.jenkins@staff.scroogebank.internal"
USER_ID = "usr-agent-01"


@pytest.fixture(params=["sqlite", "postgresql"])
def auth_api(request, tmp_path, monkeypatch):
    postgres_url = os.getenv("TEST_AUTH_DATABASE_URL", "")
    if request.param == "postgresql" and not postgres_url:
        pytest.skip("TEST_AUTH_DATABASE_URL not configured; PostgreSQL acceptance unexecuted")
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "auth-acceptance.db"))
    monkeypatch.setenv("OBJECT_ROOT", str(tmp_path / "objects"))
    monkeypatch.setenv("AUTH_KEY_FILE", str(tmp_path / "auth.key"))
    monkeypatch.delenv("SEED_PROFILE", raising=False)
    from app import auth, db
    from app.main import app

    # Deliberately controllable server time; no sleeps or browser-clock claims.
    clock = {"now": 1_900_000_010}
    monkeypatch.setattr(auth.time, "time", lambda: clock["now"])
    schema = "auth_acceptance_" + uuid4().hex
    admin = None
    if request.param == "postgresql":
        import psycopg
        from psycopg import sql
        admin = psycopg.connect(postgres_url, autocommit=True)
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        # Override any caller options. All pooled connections use only this new
        # schema; DROP below can never target public or a user-provided name.
        parts = urlsplit(postgres_url)
        assert parts.scheme in {"postgres", "postgresql"}
        query = dict(parse_qsl(parts.query))
        query["options"] = f"-csearch_path={schema}"
        monkeypatch.setenv("DATABASE_URL", urlunsplit(parts._replace(query=urlencode(query))))
    db.close_pool()
    try:
        with TestClient(app) as client:
            yield client, clock
    finally:
        db.close_pool()
        if admin:
            from psycopg import sql
            assert schema.startswith("auth_acceptance_") and len(schema) == 48
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
            admin.close()


def start(client, *, email=AGENT, password=None):
    from app.auth import LOCAL_PASSWORD
    return client.post(PREFIX + "/login/start", json={"email": email, "password": password or LOCAL_PASSWORD})


def verify(client, code=None):
    from app.auth import totp
    return client.post(PREFIX + "/login/verify", json={"code": totp() if code is None else code})


def signin(client, *, email=AGENT):
    response = start(client, email=email)
    assert response.status_code == 200, response.text
    response = verify(client)
    assert response.status_code == 200, response.text
    return {"X-CSRF-Token": client.cookies.get("csrf_token")}


@contextmanager
def another_browser(client, host="198.51.100.42"):
    # No second lifespan: tests share the same isolated store without re-seeding.
    with TestClient(client.app, client=(host, 43210)) as other:
        yield other


def count_sessions():
    from app import db
    with db.tx() as conn:
        return conn.execute("SELECT COUNT(*) AS n FROM sessions").fetchone()["n"]


def wrong_code():
    from app.auth import totp
    # Avoid a one-in-a-million accidental match with any accepted skew step.
    from app import auth
    step = int(auth.time.time()) // 30
    valid = {totp(step=s) for s in (step - 1, step, step + 1)}
    return next(f"{n:06d}" for n in range(10) if f"{n:06d}" not in valid)


def test_password_only_creates_pending_state_and_no_crm_access(auth_api):
    client, clock = auth_api
    response = start(client)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["nextStep"] == "TOTP"
    assert body["expiresAt"] == (clock["now"] + 180) * 1000
    assert "user" not in body
    assert not client.cookies.get("crm_session")
    assert count_sessions() == 0
    assert client.get("/api/v1/clients").status_code == 401
    pending = client.get(PREFIX + "/login/challenge")
    assert pending.status_code == 200
    assert pending.json()["expiresAt"] == body["expiresAt"]
    clock["now"] += 30
    assert client.get(PREFIX + "/login/challenge").json()["expiresAt"] == body["expiresAt"]


def test_unknown_wrong_and_disabled_accounts_have_same_public_failure(auth_api):
    client, _ = auth_api
    from app import db, records
    wrong = start(client, password="wrong password").json()
    unknown = start(client, email="unknown@synthetic.example", password="wrong password").json()
    with db.tx() as conn:
        user = records.load(conn, "user", USER_ID)
        user["status"] = "INACTIVE"
        records.save(conn, "user", user, expected=user["version"])
    disabled = start(client).json()
    assert wrong == unknown == disabled
    assert count_sessions() == 0


def test_missing_and_forged_challenges_never_create_sessions(auth_api):
    client, _ = auth_api
    assert verify(client).status_code in {400, 401}
    client.cookies.set("crm_challenge", "forged")
    assert verify(client).status_code in {400, 401}
    assert count_sessions() == 0


def test_cancel_is_idempotent_and_previous_challenge_cannot_complete(auth_api):
    client, _ = auth_api
    assert start(client).status_code == 200
    saved = dict(client.cookies)
    assert client.post(PREFIX + "/login/cancel").status_code == 200
    assert client.post(PREFIX + "/login/cancel").status_code == 200
    client.cookies.update(saved)
    assert verify(client).status_code in {400, 401}
    assert count_sessions() == 0


def test_exact_challenge_deadline_expires_without_sliding_extension(auth_api):
    client, clock = auth_api
    assert start(client).status_code == 200
    clock["now"] += 180
    assert verify(client).status_code in {400, 401}
    assert count_sessions() == 0


def test_five_wrong_codes_destroy_challenge_and_correct_sixth_is_denied(auth_api):
    client, _ = auth_api
    assert start(client).status_code == 200
    for _ in range(5):
        assert verify(client, wrong_code()).status_code in {400, 401, 429}
    assert verify(client).status_code in {400, 401, 429}
    assert count_sessions() == 0


def test_success_consumes_challenge_and_totp_across_legacy_route(auth_api):
    client, _ = auth_api
    from app.auth import LOCAL_PASSWORD, totp
    assert start(client).status_code == 200
    pending = dict(client.cookies)
    assert verify(client).status_code == 200
    assert count_sessions() == 1
    client.cookies.update(pending)
    assert verify(client).status_code in {400, 401, 409}
    with another_browser(client) as other:
        replay = other.post(PREFIX + "/login", json={"email": AGENT, "password": LOCAL_PASSWORD, "totp": totp()})
        assert replay.status_code in {400, 401, 409}
    assert count_sessions() == 1


def test_two_concurrent_valid_codes_issue_exactly_one_session(auth_api):
    client, _ = auth_api
    from app.auth import totp
    assert start(client).status_code == 200
    cookies = dict(client.cookies)
    code = totp()
    def attempt(_):
        with another_browser(client) as browser:
            browser.cookies.update(cookies)
            return verify(browser, code).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(attempt, range(2)))
    assert statuses.count(200) == 1, statuses
    assert all(status in {200, 400, 401, 409} for status in statuses)
    assert count_sessions() == 1


def test_password_budget_survives_ip_rotation_and_legacy_route(auth_api):
    client, _ = auth_api
    from app.auth import totp
    for index in range(5):
        with another_browser(client, f"198.51.100.{index + 1}") as other:
            if index % 2:
                response = other.post(PREFIX + "/login", json={"email": AGENT, "password": "wrong", "totp": totp()})
            else:
                response = start(other, password="wrong")
            assert response.status_code in {401, 429}
    with another_browser(client, "203.0.113.10") as other:
        response = start(other)
        assert response.status_code == 429, response.text
        assert int(response.headers["Retry-After"]) > 0
    assert count_sessions() == 0


def test_throttled_probes_do_not_extend_account_cooldown(auth_api):
    client, clock = auth_api
    for _ in range(5):
        start(client, password="wrong")
    first = start(client)
    assert first.status_code == 429
    retry = int(first.headers["Retry-After"])
    clock["now"] += max(1, retry // 2)
    second = start(client)
    assert second.status_code == 429
    assert int(second.headers["Retry-After"]) < retry
    clock["now"] += retry
    assert start(client).status_code == 200


def test_credentials_changed_between_factors_revoke_pending_login(auth_api):
    client, _ = auth_api
    from app import db
    assert start(client).status_code == 200
    with db.tx() as conn:
        conn.execute("UPDATE credentials SET security_version=security_version+1 WHERE user_id=?", (USER_ID,))
    assert verify(client).status_code in {400, 401}
    assert count_sessions() == 0


def test_disabled_staff_cannot_finish_existing_challenge(auth_api):
    client, _ = auth_api
    from app import db, records
    assert start(client).status_code == 200
    with db.tx() as conn:
        user = records.load(conn, "user", USER_ID)
        user["status"] = "INACTIVE"
        records.save(conn, "user", user, expected=user["version"])
    assert verify(client).status_code in {400, 401, 403}
    assert count_sessions() == 0


def test_session_polling_does_not_prevent_fifteen_minute_idle_expiry(auth_api):
    client, clock = auth_api
    signin(client)
    clock["now"] += 899
    assert client.get(PREFIX + "/session").status_code == 200
    clock["now"] += 1
    assert client.get(PREFIX + "/session").status_code == 401


def test_absolute_expiry_applies_despite_foreground_activity(auth_api):
    client, clock = auth_api
    csrf = signin(client)
    for _ in range(5):
        clock["now"] += 600
        assert client.post(PREFIX + "/activity", headers={**csrf, "X-User-Activity": "1"}).status_code == 200
    clock["now"] += 600
    assert client.get(PREFIX + "/session").status_code == 401


def test_cross_origin_start_and_verify_are_denied_and_auth_is_no_store(auth_api):
    client, _ = auth_api
    from app.auth import LOCAL_PASSWORD
    response = client.post(PREFIX + "/login/start", headers={"Origin": "https://attacker.example"}, json={"email": AGENT, "password": LOCAL_PASSWORD})
    assert response.status_code == 403
    assert start(client).status_code == 200
    response = client.post(PREFIX + "/login/verify", headers={"Origin": "https://attacker.example"}, json={"code": wrong_code()})
    assert response.status_code == 403
    good = verify(client)
    assert good.status_code == 200
    assert good.headers["Cache-Control"] == "no-store"
    session_cookie = next(value for value in good.headers.get_list("set-cookie") if value.startswith("crm_session="))
    assert "HttpOnly" in session_cookie and "SameSite=strict" in session_cookie and "Path=/" in session_cookie
    with TestClient(client.app, base_url="https://testserver", client=("203.0.113.240", 44444)) as secure_browser:
        pending = start(secure_browser, email=OTHER_AGENT)
        assert pending.status_code == 200
        challenge_cookie = next(value for value in pending.headers.get_list("set-cookie") if value.startswith("crm_challenge="))
        assert "Secure" in challenge_cookie and "HttpOnly" in challenge_cookie and "Domain=" not in challenge_cookie
        completed = verify(secure_browser)
        assert completed.status_code == 200
        cookie = next(value for value in completed.headers.get_list("set-cookie") if value.startswith("crm_session="))
        assert "Secure" in cookie and "HttpOnly" in cookie and "SameSite=strict" in cookie and "Domain=" not in cookie


def test_audit_failure_does_not_reverse_successful_mfa(auth_api, monkeypatch):
    client, _ = auth_api
    from app import audit
    assert start(client).status_code == 200
    def unavailable(*args, **kwargs):
        raise RuntimeError("synthetic independent capture outage")
    monkeypatch.setattr(audit, "capture", unavailable)
    assert verify(client).status_code == 200
    assert client.get(PREFIX + "/session").status_code == 200
    assert count_sessions() == 1


def test_secrets_never_appear_in_auth_audit_or_error_payload(auth_api):
    client, _ = auth_api
    from app import db
    from app.auth import LOCAL_PASSWORD, LOCAL_TOTP, totp
    secret_password = "auth-test-never-log-this-password"
    response = start(client, password=secret_password)
    assert secret_password not in response.text
    assert start(client).status_code == 200
    pending = tuple(client.cookies.values())
    assert verify(client).status_code == 200
    session_token = client.cookies.get("crm_session")
    with db.tx() as conn:
        audit_data = "\n".join(row["data"] for row in conn.execute("SELECT data FROM audit_events").fetchall())
    assert audit_data, "Authentication outcome must still be captured"
    actions = {json.loads(line)["action"] for line in audit_data.splitlines()}
    assert {"LOGIN_START", "LOGIN_VERIFY"} <= actions
    assert response.headers["X-Request-ID"] in audit_data
    for secret in (secret_password, LOCAL_PASSWORD, LOCAL_TOTP, totp(), session_token, *pending):
        assert secret not in audit_data


def test_legacy_hashes_remain_usable_and_new_hashes_are_versioned(auth_api):
    client, _ = auth_api
    from app import auth, db
    salt = "00" * 16
    digest = hashlib.pbkdf2_hmac("sha256", auth.LOCAL_PASSWORD.encode(), bytes.fromhex(salt), 310000).hex()
    with db.tx() as conn:
        conn.execute("UPDATE credentials SET password_hash=? WHERE user_id=?", (salt + ":" + digest, USER_ID))
    signin(client)
    new = auth.password_hash("a long lowercase passphrase")
    assert new != salt + ":" + digest
    assert "600000" in new
    assert auth.verify_password("a long lowercase passphrase", new)
    assert not auth.verify_password("wrong", new)


@pytest.mark.parametrize("password", ["a" * 14, "a" * 129, "password123456789", "123456789012345"])
def test_password_policy_rejects_short_long_and_known_common_values(password):
    from app.auth_security import validate_password
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as error:
        validate_password(password)
    assert error.value.status_code == 422


def test_password_policy_accepts_long_lowercase_passphrases_and_unicode():
    from app.auth_security import password_hash, validate_password, verify_password
    passphrase = "correct river maple lantern"
    assert validate_password(passphrase) == passphrase
    assert len(validate_password("a" * 128)) == 128
    composed = "un caf\u00e9 avec une longue phrase"
    decomposed = "un cafe\u0301 avec une longue phrase"
    stored = password_hash(composed)
    assert verify_password(decomposed, stored)


def test_malformed_auth_requests_are_ingress_limited_before_validation(auth_api):
    client, _ = auth_api
    statuses = [client.post(PREFIX + "/login/start", json={"password": "never echoed"}).status_code for _ in range(11)]
    assert 422 in statuses
    assert statuses[-1] == 429, statuses
    assert count_sessions() == 0


def test_otp_budget_survives_cancel_restart_and_ip_rotation(auth_api):
    client, clock = auth_api
    for batch in range(2):
        with another_browser(client, f"198.51.100.{batch + 1}") as browser:
            assert start(browser).status_code == 200
            for _ in range(5):
                assert verify(browser, wrong_code()).status_code in {400, 401, 429}
        # Do not test IP burst protection here; target account-wide OTP budget.
        clock["now"] += 11
    with another_browser(client, "203.0.113.15") as browser:
        response = start(browser)
        if response.status_code == 200:
            response = verify(browser)
        assert response.status_code == 429, response.text
        assert int(response.headers["Retry-After"]) > 0
    assert count_sessions() == 0
    from app import db
    with db.tx() as conn:
        alerts = [json.loads(row["payload"]) for row in conn.execute("SELECT payload FROM jobs WHERE kind='STAFF_SECURITY_NOTICE'").fetchall()]
    assert alerts == [{"userId": USER_ID, "action": "MFA_FAILURE_LIMIT"}]


def recovery_token():
    from app import db
    with db.tx() as conn:
        rows = conn.execute("SELECT payload FROM jobs WHERE kind='STAFF_RECOVERY'").fetchall()
        active = {row["id"] for row in conn.execute("SELECT id FROM password_resets WHERE used_at IS NULL").fetchall()}
    return next(payload["token"] for row in rows if (payload := json.loads(row["payload"])).get("resetId") in active)


def test_public_password_help_is_generic_and_exposes_no_delivery_capability(auth_api):
    client, _ = auth_api
    existing = client.post(PREFIX + "/forgot-password", json={"email": AGENT})
    absent = client.post(PREFIX + "/forgot-password", json={"email": "unknown@synthetic.example"})
    assert existing.status_code == absent.status_code == 200
    assert existing.json() == absent.json()
    assert recovery_token() not in existing.text
    assert "token" not in existing.json()
    assert count_sessions() == 0


def test_password_reset_preserves_mfa_revokes_sessions_and_pending_signin(auth_api):
    client, clock = auth_api
    from app import auth
    signin(client)
    clock["now"] += 31
    assert start(client).status_code == 200
    pending = dict(client.cookies)
    assert client.post(PREFIX + "/forgot-password", json={"email": AGENT}).status_code == 200
    token = recovery_token()
    new_password = "river lantern maple mountain"
    response = client.post(PREFIX + "/reset-password", json={"token": token, "password": new_password, "totp": auth.totp()})
    assert response.status_code == 200, response.text
    assert count_sessions() == 0
    assert client.get(PREFIX + "/session").status_code == 401
    client.cookies.update(pending)
    assert verify(client).status_code in {400, 401}
    # Password reset cannot silently remove mandatory MFA or authenticate.
    clock["now"] += 31
    response = start(client, password=new_password)
    assert response.status_code == 200, response.text
    assert response.json()["nextStep"] == "TOTP"
    assert count_sessions() == 0
    response = client.post(PREFIX + "/reset-password", json={"token": token, "password": new_password, "totp": auth.totp()})
    assert response.status_code in {400, 401}


def test_reissued_password_reset_does_not_reset_account_otp_budget(auth_api):
    client, clock = auth_api
    from app import auth
    for batch in range(2):
        with another_browser(client, f"198.51.100.{batch + 30}") as browser:
            assert browser.post(PREFIX + "/forgot-password", json={"email": AGENT}).status_code == 200
            token = recovery_token()
            for _ in range(5):
                response = browser.post(PREFIX + "/reset-password", json={"token": token, "password": "river lantern maple mountain", "totp": wrong_code()})
                assert response.status_code in {400, 401, 429}
        clock["now"] += 11
    with another_browser(client, "203.0.113.75") as browser:
        response = browser.post(PREFIX + "/reset-password", json={"token": recovery_token(), "password": "river lantern maple mountain", "totp": auth.totp()})
        assert response.status_code == 429, response.text
        assert int(response.headers["Retry-After"]) > 0
    assert count_sessions() == 0


def test_successful_login_code_cannot_authorize_password_reset(auth_api):
    client, _ = auth_api
    from app.auth import totp
    signin(client)
    assert client.post(PREFIX + "/forgot-password", json={"email": AGENT}).status_code == 200
    response = client.post(PREFIX + "/reset-password", json={"token": recovery_token(), "password": "river lantern maple mountain", "totp": totp()})
    assert response.status_code in {400, 401, 409}
    assert count_sessions() == 1


def test_security_changes_require_csrf_and_recent_verification(auth_api):
    client, clock = auth_api
    from app.auth import LOCAL_PASSWORD, totp
    csrf = signin(client)
    assert client.post(PREFIX + "/recovery-codes").status_code == 403
    clock["now"] += 300
    for path, body in [("/recovery-codes", None), ("/mfa/setup", None), ("/change-password", {"password": "river lantern maple mountain"})]:
        response = client.post(PREFIX + path, json=body, headers=csrf)
        assert response.status_code in {401, 403}, (path, response.text)
        assert "REAUTH" in response.text or "RECENT_AUTH" in response.text
    response = client.post(PREFIX + "/reauthenticate", headers=csrf, json={"password": LOCAL_PASSWORD, "code": totp()})
    assert response.status_code == 200, response.text
    csrf = {"X-CSRF-Token": client.cookies.get("csrf_token")}
    assert client.post(PREFIX + "/recovery-codes", headers=csrf).status_code == 200


def test_recovery_codes_are_one_use_and_only_digests_are_stored(auth_api):
    client, clock = auth_api
    from app import db
    csrf = signin(client)
    response = client.post(PREFIX + "/recovery-codes", headers=csrf)
    assert response.status_code == 200, response.text
    codes = response.json()["recoveryCodes"]
    assert len(codes) >= 8 and len(codes) == len(set(codes))
    with db.tx() as conn:
        rows = conn.execute("SELECT digest FROM auth_recovery_codes WHERE user_id=?", (USER_ID,)).fetchall()
        audit_data = "\n".join(row["data"] for row in conn.execute("SELECT data FROM audit_events").fetchall())
    for code in codes:
        assert code not in audit_data
        assert all(code != row["digest"] for row in rows)
    clock["now"] += 11
    with another_browser(client) as browser:
        assert start(browser).status_code == 200
        response = browser.post(PREFIX + "/login/verify", json={"code": codes[0], "method": "RECOVERY_CODE"})
        assert response.status_code == 200, response.text
    with another_browser(client, "203.0.113.29") as browser:
        assert start(browser).status_code == 200
        response = browser.post(PREFIX + "/login/verify", json={"code": codes[0], "method": "RECOVERY_CODE"})
        assert response.status_code in {400, 401}
    assert count_sessions() == 2


def test_regenerating_recovery_codes_invalidates_all_previous_codes(auth_api):
    client, _ = auth_api
    csrf = signin(client)
    old = client.post(PREFIX + "/recovery-codes", headers=csrf).json()["recoveryCodes"]
    replacement = client.post(PREFIX + "/recovery-codes", headers=csrf)
    assert replacement.status_code == 200
    assert not set(old) & set(replacement.json()["recoveryCodes"])
    with another_browser(client) as browser:
        assert start(browser).status_code == 200
        response = browser.post(PREFIX + "/login/verify", json={"code": old[0], "method": "RECOVERY_CODE"})
        assert response.status_code in {400, 401}
    assert count_sessions() == 1


def test_session_inventory_is_scoped_and_revocation_is_authoritative(auth_api):
    client, clock = auth_api
    csrf = signin(client)
    with another_browser(client) as other:
        clock["now"] += 31
        signin(other)
        response = client.get(PREFIX + "/sessions")
        assert response.status_code == 200, response.text
        sessions = response.json()["sessions"]
        assert len(sessions) == 2
        own = next(row for row in sessions if row["current"])
        remote = next(row for row in sessions if not row["current"])
        assert "digest" not in response.text and "csrf" not in response.text
        assert client.delete(PREFIX + "/sessions/" + remote["id"], headers=csrf).status_code == 200
        assert other.get(PREFIX + "/session").status_code == 401
        assert client.get(PREFIX + "/session").status_code == 200
    with another_browser(client, "203.0.113.40") as third:
        signin(third, email=OTHER_AGENT)
        third_csrf = {"X-CSRF-Token": third.cookies.get("csrf_token")}
        # A guessed public session ID cannot revoke another staff member.
        assert third.delete(PREFIX + "/sessions/" + own["id"], headers=third_csrf).status_code in {200, 403, 404}
    assert client.get(PREFIX + "/session").status_code == 200


def test_new_staff_must_verify_unique_enrollment_before_access(auth_api):
    client, _ = auth_api
    from app import auth, db
    with db.tx() as conn:
        conn.execute("UPDATE credentials SET mfa_enrolled=0 WHERE user_id=?", (USER_ID,))
    response = start(client)
    assert response.status_code == 200
    assert response.json()["nextStep"] == "SETUP"
    response = client.post(PREFIX + "/login/setup")
    assert response.status_code == 200, response.text
    enrollment = response.json()
    assert enrollment["secret"] != auth.LOCAL_TOTP
    assert enrollment["otpauthUri"].startswith("otpauth://totp/")
    assert count_sessions() == 0
    assert client.get("/api/v1/clients").status_code == 401
    assert verify(client, auth.totp(secret=enrollment["secret"])).status_code == 200
    assert count_sessions() == 1
    with db.tx() as conn:
        credential = conn.execute("SELECT * FROM credentials WHERE user_id=?", (USER_ID,)).fetchone()
    assert credential["mfa_enrolled"] == 1
    assert credential["totp_secret"] != enrollment["secret"]
    assert credential["totp_secret"].startswith("enc:")


def test_password_change_revokes_all_sessions_and_challenges(auth_api):
    client, clock = auth_api
    csrf = signin(client)
    with another_browser(client) as other:
        clock["now"] += 31
        signin(other)
        with another_browser(client, "203.0.113.81") as pending:
            assert start(pending).status_code == 200
            response = client.post(PREFIX + "/change-password", headers=csrf, json={"password": "river lantern maple mountain"})
            assert response.status_code == 200, response.text
            assert client.get(PREFIX + "/session").status_code == 401
            assert other.get(PREFIX + "/session").status_code == 401
            assert verify(pending).status_code in {400, 401}
    assert count_sessions() == 0


def test_existing_v1_sqlite_volume_is_forward_migrated_without_reseeding(tmp_path, monkeypatch):
    import sqlite3
    from app import db
    monkeypatch.setenv("DATABASE_URL", "")
    legacy_path = tmp_path / "legacy-auth.db"
    monkeypatch.setenv("SQLITE_PATH", str(legacy_path))
    with sqlite3.connect(legacy_path) as conn:
        conn.execute("CREATE TABLE credentials (user_id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL, totp_secret TEXT NOT NULL, last_totp_step BIGINT NOT NULL DEFAULT -1)")
        conn.execute("CREATE TABLE sessions (digest TEXT PRIMARY KEY, user_id TEXT NOT NULL, csrf TEXT NOT NULL, expires_at BIGINT NOT NULL)")
        conn.execute("INSERT INTO credentials VALUES ('legacy-user','legacy@synthetic.example','legacy-hash','legacy-secret',123)")
        conn.execute("INSERT INTO sessions VALUES ('legacy-digest','legacy-user','legacy-csrf',2000000000)")
    db.initialize()
    db.initialize()  # A second process/startup must safely observe the migration.
    with db.tx() as conn:
        user = conn.execute("SELECT * FROM credentials WHERE user_id='legacy-user'").fetchone()
        session = conn.execute("SELECT * FROM sessions WHERE digest='legacy-digest'").fetchone()
        assert user["password_hash"] == "legacy-hash"
        assert user["totp_secret"] == "legacy-secret"
        assert user["last_totp_step"] == 123
        assert user["security_version"] == 1 and user["mfa_enrolled"] == 1
        assert session["expires_at"] == 2000000000
        assert session["mfa_at"] == 0, "Old sessions must not gain recent strong verification"
        assert session["public_id"], "Existing sessions need a safe revocation handle"
        assert conn.execute("SELECT version FROM schema_version WHERE version=2").fetchone()


@pytest.mark.parametrize("offset", [-2, -1, 0, 1, 2])
def test_totp_accepts_only_configured_adjacent_steps(auth_api, offset):
    client, clock = auth_api
    from app.auth import totp
    assert start(client).status_code == 200
    response = verify(client, totp(step=clock["now"] // 30 + offset))
    if abs(offset) <= 1:
        assert response.status_code == 200, response.text
    else:
        assert response.status_code in {400, 401}
        assert count_sessions() == 0


def test_authenticator_code_retains_leading_zeroes(auth_api):
    client, clock = auth_api
    from app.auth import totp
    step = clock["now"] // 30
    while not totp(step=step).startswith("0"):
        step += 1
    clock["now"] = step * 30 + 1
    assert start(client).status_code == 200
    response = verify(client, totp(step=step))
    assert response.status_code == 200, response.text


def test_concurrent_first_account_failures_do_not_lose_counter_updates(auth_api):
    client, _ = auth_api
    barrier = Barrier(5)
    def attempt(index):
        with another_browser(client, f"198.51.100.{index + 90}") as browser:
            barrier.wait(timeout=10)
            return start(browser, password="wrong").status_code
    with ThreadPoolExecutor(max_workers=5) as pool:
        statuses = list(pool.map(attempt, range(5)))
    assert statuses == [401] * 5, statuses
    with another_browser(client, "203.0.113.95") as browser:
        response = start(browser)
        assert response.status_code == 429, response.text
        assert int(response.headers["Retry-After"]) > 0


def test_concurrent_login_and_password_reset_share_one_replay_boundary(auth_api):
    client, _ = auth_api
    from app.auth import totp
    assert start(client).status_code == 200
    cookies = dict(client.cookies)
    assert client.post(PREFIX + "/forgot-password", json={"email": AGENT}).status_code == 200
    token, code, barrier = recovery_token(), totp(), Barrier(2)
    def attempt(kind):
        with another_browser(client, "203.0.113.100" if kind == "reset" else "203.0.113.101") as browser:
            browser.cookies.update(cookies)
            barrier.wait(timeout=10)
            if kind == "login":
                return verify(browser, code).status_code
            return browser.post(PREFIX + "/reset-password", json={"token": token, "password": "river lantern maple mountain", "totp": code}).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(attempt, ["login", "reset"]))
    assert statuses.count(200) == 1, statuses
    assert all(status in {200, 400, 401, 409} for status in statuses), statuses
    assert count_sessions() == (1 if statuses[0] == 200 else 0)


def test_authentication_abuse_store_failure_fails_closed(auth_api, monkeypatch):
    client, _ = auth_api
    from app import auth_security
    def unavailable(*args, **kwargs):
        raise RuntimeError("synthetic abuse store unavailable")
    monkeypatch.setattr(auth_security, "auth_ingress", unavailable)
    assert start(client).status_code == 500
    assert not client.cookies.get("crm_session")
    assert count_sessions() == 0


def test_oversized_and_streamed_auth_inputs_are_bounded(auth_api):
    client, _ = auth_api
    data = json.dumps({"email": AGENT, "password": "synthetic-large-value-" * 300}).encode()
    direct = client.post(PREFIX + "/login/start", content=data, headers={"Content-Type": "application/json"})
    assert direct.status_code == 413
    streamed = client.post(PREFIX + "/login/start", content=iter([data[:3000], data[3000:]]), headers={"Content-Type": "application/json"})
    assert streamed.status_code == 413
    assert count_sessions() == 0


def test_concurrent_staff_departure_revokes_any_racing_authentication(auth_api):
    client, _ = auth_api
    from app import db, records
    from app.auth import totp
    assert start(client).status_code == 200
    cookies, code = dict(client.cookies), totp()
    with another_browser(client, "203.0.113.150") as admin:
        csrf = signin(admin, email="marcus.lee@staff.scroogebank.internal")
        with db.tx() as conn:
            version = records.load(conn, "user", USER_ID)["version"]
        barrier = Barrier(2)
        def complete_login():
            with another_browser(client, "203.0.113.151") as browser:
                browser.cookies.update(cookies)
                barrier.wait(timeout=10)
                result = verify(browser, code)
                return result.status_code
        def depart():
            barrier.wait(timeout=10)
            return admin.post(f"/api/v1/users/{USER_ID}/disable", headers=csrf, json={"expectedVersion": version, "reason": "Synthetic concurrency acceptance", "reassignToUserId": "usr-agent-02"}).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            login_result, departure = pool.submit(complete_login), pool.submit(depart)
            assert departure.result() == 200
            assert login_result.result() in {200, 400, 401, 403}
    with db.tx() as conn:
        assert conn.execute("SELECT COUNT(*) AS n FROM sessions WHERE user_id=?", (USER_ID,)).fetchone()["n"] == 0
        assert conn.execute("SELECT COUNT(*) AS n FROM auth_challenges WHERE user_id=?", (USER_ID,)).fetchone()["n"] == 0


def test_first_enrollment_invalidates_other_pending_enrollment_capabilities(auth_api):
    client, _ = auth_api
    from app import auth, auth_security, db
    with db.tx() as conn:
        conn.execute("UPDATE credentials SET mfa_enrolled=0 WHERE user_id=?", (USER_ID,))
    assert start(client).status_code == 200
    first = client.post(PREFIX + "/login/setup").json()
    with another_browser(client, "203.0.113.180") as other:
        assert start(other).status_code == 200
        second = other.post(PREFIX + "/login/setup").json()
        assert first["secret"] != second["secret"]
        assert verify(client, auth.totp(secret=first["secret"])).status_code == 200
        response = verify(other, auth.totp(secret=second["secret"]))
        assert response.status_code in {400, 401, 403}, response.text
    with db.tx() as conn:
        credential = conn.execute("SELECT totp_secret FROM credentials WHERE user_id=?", (USER_ID,)).fetchone()
    assert auth_security.unseal(credential["totp_secret"], USER_ID) == first["secret"]
    assert count_sessions() == 1


def test_staff_security_mutations_require_recent_authentication(auth_api):
    client, clock = auth_api
    csrf = signin(client, email="marcus.lee@staff.scroogebank.internal")
    clock["now"] += 300
    requests = [
        ("POST", "/api/v1/users", {"name": "Synthetic Agent", "email": "new@synthetic.example", "role": "AGENT"}),
        ("PATCH", f"/api/v1/users/{USER_ID}", {"name": "Synthetic Rename", "expectedVersion": 1}),
        ("POST", f"/api/v1/users/{USER_ID}/disable", {"expectedVersion": 1, "reason": "Synthetic recent-auth check", "reassignToUserId": "usr-agent-02"}),
        ("POST", f"/api/v1/users/{USER_ID}/password-recovery", None),
    ]
    for method, path, body in requests:
        response = client.request(method, path, json=body, headers=csrf)
        assert response.status_code == 403, (path, response.text)
        assert response.json()["detail"]["code"] == "REAUTH_REQUIRED"
    assert client.get("/api/v1/users").status_code == 200


def test_factor_replacement_invalidates_old_reset_and_does_not_burn_next_code(auth_api):
    client, clock = auth_api
    from app import auth, db
    csrf = signin(client)
    assert client.post(PREFIX + "/forgot-password", json={"email": AGENT}).status_code == 200
    old_reset = recovery_token()
    setup = client.post(PREFIX + "/mfa/setup", headers=csrf).json()
    response = client.post(PREFIX + "/mfa/confirm", headers=csrf, json={"code": auth.totp(setup["secret"])})
    assert response.status_code == 200, response.text
    with db.tx() as conn:
        row = conn.execute("SELECT last_totp_step FROM credentials WHERE user_id=?", (USER_ID,)).fetchone()
        assert row["last_totp_step"] == clock["now"] // 30
    clock["now"] += 31
    code = auth.totp(setup["secret"])
    rejected = client.post(PREFIX + "/reset-password", json={"token": old_reset, "password": "river lantern maple mountain", "totp": code})
    assert rejected.status_code == 400, rejected.text
    with another_browser(client, "203.0.113.201") as other:
        assert start(other).status_code == 200
        assert verify(other, code).status_code == 200
