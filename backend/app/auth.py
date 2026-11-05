"""Local staff identity. Restricted MFA challenges never authorize CRM requests."""
import base64
from contextlib import contextmanager
import hmac
import json
import re
import secrets
import time
from urllib.parse import quote
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from . import auth_security as security, db, records, runtime
from .auth_security import password_hash, verify_password
from .errors import fail
from .capabilities import session_policy

router = APIRouter(prefix="/api/v1/auth", tags=["Local authentication"])
COOKIE = "crm_session"
LOCAL_PASSWORD = "LocalOnly!301"
LOCAL_TOTP = "JBSWY3DPEHPK3PXP"


def totp(secret=LOCAL_TOTP, step=None):
    return security.totp(secret, step)


def error(status, code, message):
    return HTTPException(status, detail={"code": code, "message": message})


def lock(c):
    return " FOR UPDATE" if c.postgres else ""


@contextmanager
def account(c, email):
    """Shared order: account state -> credential -> user -> token/session."""
    email = email.strip().lower()
    key = security.account_key(email)
    state = security.lock_state(c, key)
    cred = c.execute("SELECT * FROM credentials WHERE email=?" + lock(c), (email,)).fetchone()
    user = None
    if cred:
        c.execute("SELECT id FROM records WHERE kind='user' AND id=?" + lock(c), (cred["user_id"],)).fetchone()
        user = records.load(c, "user", cred["user_id"])
    try:
        yield state, cred, user
    finally:
        security.save_state(c, key, state)


def user_email(c, user_id):
    if runtime.is_cloud():
        # No credentials table on cloud: Cognito holds the sign-in identity.
        row = c.execute("SELECT data FROM records WHERE kind='user' AND id=?", (user_id,)).fetchone()
        return json.loads(row["data"]).get("email", "") if row else ""
    row = c.execute("SELECT email FROM credentials WHERE user_id=?", (user_id,)).fetchone()
    return row["email"] if row else ""


def actor_context(request, actor):
    request.state.actor = actor
    if records.request_context.get() is not None:
        records.request_context.get()["actor"] = actor
    records.actor_id.set(actor["id"])


def cookie(response, name, value, request, max_age, httponly=True):
    response.set_cookie(name, value, httponly=httponly, samesite="strict", secure=request.url.scheme == "https", max_age=max_age, path="/")


def revoke(c, user_id, keep_digest=None):
    c.execute("DELETE FROM sessions WHERE user_id=?" + (" AND digest<>?" if keep_digest else ""), (user_id, keep_digest) if keep_digest else (user_id,))
    c.execute("DELETE FROM auth_challenges WHERE user_id=?", (user_id,))
    c.execute("DELETE FROM auth_mfa_setup WHERE user_id=?", (user_id,))
    c.execute("UPDATE password_resets SET used_at=? WHERE user_id=? AND used_at IS NULL", (int(time.time()),user_id))


def session_dto(row, user):
    expiry = min(row["expires_at"], (row["last_activity"] or row["expires_at"]-3600) + security.IDLE_SECONDS)
    return {"user": user, "expiresAt": expiry*1000, "idleExpiresAt": expiry*1000,
            "absoluteExpiresAt": row["expires_at"]*1000, "serverTime": int(time.time())*1000,
            "authenticatedAt": row["mfa_at"]*1000, **session_policy(user)}


def session_row(c, request):
    return c.execute("SELECT * FROM sessions WHERE digest=?"+lock(c), (security.digest(request.cookies.get(COOKIE, "")),)).fetchone()


def require_session(c, request, user):
    row, now = session_row(c, request), int(time.time())
    if not row or row["user_id"] != user["id"] or row["expires_at"] <= now or (row["last_activity"] or row["expires_at"]-3600)+security.IDLE_SECONDS <= now:
        fail(401, "SESSION_EXPIRED", "Sign in to continue.")
    return row


def current_user(request: Request):
    if runtime.is_cloud():
        from . import auth_cloud
        return auth_cloud.current_user_cloud(request)
    with db.tx() as c:
        row = session_row(c, request)
        if not row:
            fail(401, "SESSION_EXPIRED", "Sign in to continue.")
        actor = records.load(c, "user", row["user_id"])
        row = require_session(c, request, actor)
        if actor["status"] != "ACTIVE":
            fail(403, "STAFF_DISABLED", "Your staff account is no longer active.")
        if request.method not in {"GET", "HEAD", "OPTIONS"} and not hmac.compare_digest(request.headers.get("X-CSRF-Token", ""), row["csrf"]):
            fail(403, "CSRF_REQUIRED", "Refresh your session and retry.")
        request.state.session_expires = session_dto(row, actor)["expiresAt"]//1000
    actor_context(request, actor)
    return actor


def new_session(c, request, response, user):
    now = int(time.time())
    c.execute("DELETE FROM sessions WHERE digest=?", (security.digest(request.cookies.get(COOKIE, "")),))
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
    c.execute("INSERT INTO sessions(digest,user_id,csrf,expires_at,public_id,created_at,last_activity,mfa_at) VALUES(?,?,?,?,?,?,?,?)",
              (security.digest(token), user["id"], csrf, now+3600, secrets.token_urlsafe(18), now, now, now))
    cookie(response, COOKIE, token, request, 3600)
    cookie(response, "csrf_token", csrf, request, 3600, False)
    response.delete_cookie(security.CHALLENGE_COOKIE, path="/")
    return session_dto(c.execute("SELECT * FROM sessions WHERE digest=?", (security.digest(token),)).fetchone(), user)


def password_check(state, cred, user, password, now):
    if state.get("password_locked", 0) > now:
        return security.throttle(state["password_locked"]-now)
    good = verify_password(password, cred["password_hash"] if cred else security.DUMMY_HASH)
    if not good or not user or user["status"] != "ACTIVE":
        security.password_failure(state, now)
        return error(401, "INVALID_LOGIN", "Email or password is incorrect, or sign-in is unavailable.")
    return None


def otp_check(c, state, cred, code, method="TOTP", secret=None):
    now = int(time.time())
    if state.get("otp_locked", 0) > now:
        return security.throttle(state["otp_locked"]-now)
    if method == "RECOVERY_CODE":
        normalized = code.replace("-", "").replace(" ", "").lower()
        value = security.digest(cred["user_id"]+":"+normalized)
        recovery = c.execute("SELECT * FROM auth_recovery_codes WHERE digest=? AND user_id=?"+lock(c), (value, cred["user_id"])).fetchone()
        if recovery and not recovery["used_at"]:
            c.execute("UPDATE auth_recovery_codes SET used_at=? WHERE digest=?", (now, value))
            return None
    elif re.fullmatch(r"[0-9]{6}", code):
        key = secret or security.unseal(cred["totp_secret"], cred["user_id"])
        step = now//30
        steps = [s for s in (step-1, step, step+1) if hmac.compare_digest(totp(key, s), code)]
        if steps and (secret is not None or max(steps)>cred["last_totp_step"]):
            if secret is None:
                c.execute("UPDATE credentials SET last_totp_step=? WHERE user_id=?", (max(steps), cred["user_id"]))
            else:
                state["accepted_setup_step"] = max(steps)
            return None
    security.otp_failure(state, now)
    if state.get("otp_failures",0)>=10 and now-state.get("otp_alert_at",0)>=900:
        notify(c,{"id":cred["user_id"]},"MFA_FAILURE_LIMIT")
        state["otp_alert_at"]=now
    return error(401, "INVALID_CODE", "That code wasn't accepted. Check your authenticator and try its current code.")


def recovery_codes(c, user_id):
    c.execute("DELETE FROM auth_recovery_codes WHERE user_id=?", (user_id,))
    codes = []
    for _ in range(10):
        raw = secrets.token_hex(16)  # 128-bit random codes, never stored plaintext
        codes.append("-".join(raw[i:i+8] for i in range(0, 32, 8)))
        c.execute("INSERT INTO auth_recovery_codes(digest,user_id) VALUES(?,?)", (security.digest(user_id+":"+raw), user_id))
    return codes


def strong_success(state):
    for key in ("password_failures", "password_locked", "otp_failures", "otp_locked", "reset_bad", "reset_locked"):
        state.pop(key, None)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Start(Strict):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class Login(Start):
    totp: str = Field(pattern=r"^[0-9]{6}$")


class Verify(Strict):
    code: str = Field(max_length=128)
    method: Literal["TOTP", "RECOVERY_CODE"] = "TOTP"


def challenge_dto(c, row):
    email = user_email(c, row["user_id"])
    local, _, domain = email.partition("@")
    methods = ["TOTP"]
    if c.execute("SELECT digest FROM auth_recovery_codes WHERE user_id=? AND used_at IS NULL LIMIT 1", (row["user_id"],)).fetchone():
        methods.append("RECOVERY_CODE")
    return {"nextStep": row["purpose"], "expiresAt": row["expires_at"]*1000, "serverTime": int(time.time())*1000,
            "maskedEmail": local[:1]+"***@"+domain, "methods": methods}


def pending(c, request):
    row = c.execute("SELECT * FROM auth_challenges WHERE digest=?"+lock(c), (security.digest(request.cookies.get(security.CHALLENGE_COOKIE, "")),)).fetchone()
    return row if row and not row["consumed_at"] and row["expires_at"]>int(time.time()) and row["attempts"]<5 else None


@router.post("/login/start")
def start(data: Start, request: Request, response: Response):
    now, failure, result = int(time.time()), None, None
    with db.tx() as c:
        with account(c, data.email) as (state, cred, user):
            failure = password_check(state, cred, user, data.password, now)
            if not failure:
                wait = security.quota(state, "issued", 5, 900, now)
                failure = security.throttle(wait) if wait else None
            if not failure:
                c.execute("DELETE FROM auth_challenges WHERE digest=?", (security.digest(request.cookies.get(security.CHALLENGE_COOKIE, "")),))
                value = secrets.token_urlsafe(32)
                purpose = "TOTP" if cred["mfa_enrolled"] else "SETUP"
                c.execute("INSERT INTO auth_challenges(digest,user_id,security_version,purpose,expires_at) VALUES(?,?,?,?,?)", (security.digest(value), user["id"], cred["security_version"], purpose, now+180))
                # Rehash on verified password without changing the security version.
                if not cred["password_hash"].startswith(f"pbkdf2_sha256${security.PASSWORD_ITERATIONS}$"):
                    c.execute("UPDATE credentials SET password_hash=? WHERE user_id=?", (password_hash(data.password), user["id"]))
                result = challenge_dto(c, c.execute("SELECT * FROM auth_challenges WHERE digest=?", (security.digest(value),)).fetchone())
                cookie(response, security.CHALLENGE_COOKIE, value, request, 180)
                actor_context(request, user)
    if failure:
        raise failure
    return result


@router.get("/login/challenge")
def challenge(request: Request):
    with db.tx() as c:
        row = pending(c, request)
        if not row:
            fail(401, "CHALLENGE_EXPIRED", "This sign-in expired. Enter your email and password again.")
        cred = c.execute("SELECT security_version FROM credentials WHERE user_id=?", (row["user_id"],)).fetchone()
        if not cred or row["security_version"] != cred["security_version"] or records.load(c, "user", row["user_id"])["status"] != "ACTIVE":
            fail(401, "CHALLENGE_EXPIRED", "Start sign-in again.")
        return challenge_dto(c, row)


@router.post("/login/cancel")
def cancel(request: Request, response: Response):
    with db.tx() as c:
        c.execute("DELETE FROM auth_challenges WHERE digest=?", (security.digest(request.cookies.get(security.CHALLENGE_COOKIE, "")),))
    response.delete_cookie(security.CHALLENGE_COOKIE, path="/")
    return {"acknowledged": True}


def setup_dto(secret, email, expires):
    return {"secret": secret, "otpauthUri": "otpauth://totp/"+quote("Scrooge Bank:"+email, safe="")+"?secret="+secret+"&issuer=Scrooge%20Bank&algorithm=SHA1&digits=6&period=30", "expiresAt": expires*1000}


@router.post("/login/setup")
def initial_setup(request: Request):
    with db.tx() as c:
        hint = pending(c, request)
        if not hint:
            fail(401, "CHALLENGE_EXPIRED", "Start sign-in again.")
        email = user_email(c, hint["user_id"])
    with db.tx() as c:
        with account(c, email) as (_, cred, user):
            row = pending(c, request)
            if not row or row["purpose"] != "SETUP" or row["security_version"] != cred["security_version"] or user["status"] != "ACTIVE":
                fail(401, "CHALLENGE_EXPIRED", "Start sign-in again.")
            secret = security.unseal(row["setup_secret"], user["id"]) if row["setup_secret"] else base64.b32encode(secrets.token_bytes(20)).decode()
            c.execute("UPDATE auth_challenges SET setup_secret=? WHERE digest=?", (security.seal(secret, user["id"]), row["digest"]))
            return setup_dto(secret, email, row["expires_at"])


@router.post("/login/verify")
def verify(data: Verify, request: Request, response: Response):
    with db.tx() as c:
        hint = c.execute("SELECT user_id FROM auth_challenges WHERE digest=?", (security.digest(request.cookies.get(security.CHALLENGE_COOKIE, "")),)).fetchone()
        email = user_email(c, hint["user_id"]) if hint else ""
    failure, result = None, None
    with db.tx() as c:
        with account(c, email) as (state, cred, user):
            row = pending(c, request)
            if not row or not user or user["status"] != "ACTIVE" or row["security_version"] != cred["security_version"]:
                failure = error(401, "CHALLENGE_EXPIRED", "This sign-in expired. Enter your email and password again.")
            elif row["purpose"] == "SETUP" and (not row["setup_secret"] or data.method != "TOTP"):
                failure = error(401, "INVALID_CODE", "Set up your authenticator first.")
            else:
                secret = security.unseal(row["setup_secret"], user["id"]) if row["purpose"] == "SETUP" else None
                failure = otp_check(c, state, cred, data.code, data.method, secret)
                if failure and failure.status_code != 429:
                    c.execute("UPDATE auth_challenges SET attempts=attempts+1 WHERE digest=?", (row["digest"],))
                    if row["attempts"]+1 >= 5:
                        failure = error(401, "CHALLENGE_EXHAUSTED", "Too many incorrect codes. Start sign-in again.")
                if not failure:
                    codes = None
                    if secret:
                        c.execute("UPDATE credentials SET totp_secret=?,mfa_enrolled=1,last_totp_step=?,security_version=security_version+1 WHERE user_id=?", (security.seal(secret, user["id"]), state.pop("accepted_setup_step"), user["id"]))
                        codes = recovery_codes(c, user["id"])
                        c.execute("DELETE FROM auth_challenges WHERE user_id=? AND digest<>?", (user["id"],row["digest"]))
                        c.execute("UPDATE password_resets SET used_at=? WHERE user_id=? AND used_at IS NULL", (int(time.time()),user["id"]))
                    c.execute("UPDATE auth_challenges SET consumed_at=?,setup_secret=NULL WHERE digest=?", (int(time.time()), row["digest"]))
                    strong_success(state)
                    result = new_session(c, request, response, user)
                    if codes:
                        result["recoveryCodes"] = codes
                    actor_context(request, user)
    if failure:
        raise failure
    return result


@router.post("/login")
def login(data: Login, request: Request, response: Response):
    """Compatibility for local scripts: same account/IP/replay controls."""
    failure, result = None, None
    with db.tx() as c:
        with account(c, data.email) as (state, cred, user):
            failure = password_check(state, cred, user, data.password, int(time.time()))
            if not failure:
                failure = otp_check(c, state, cred, data.totp) if cred["mfa_enrolled"] else error(401, "MFA_SETUP_REQUIRED", "Complete authenticator setup in the staff sign-in screen.")
            if not failure:
                strong_success(state)
                if not cred["password_hash"].startswith(f"pbkdf2_sha256${security.PASSWORD_ITERATIONS}$"):
                    c.execute("UPDATE credentials SET password_hash=? WHERE user_id=?", (password_hash(data.password), user["id"]))
                result = new_session(c, request, response, user)
                actor_context(request, user)
    if failure:
        raise failure
    return result


@router.get("/session")
def session(request: Request, actor=Depends(current_user)):
    if runtime.is_cloud():
        from . import auth_cloud
        return auth_cloud.session(request, actor)
    with db.tx() as c:
        return session_dto(require_session(c, request, actor), actor)


@router.post("/activity")
def activity(request: Request, actor=Depends(current_user)):
    if request.headers.get("X-User-Activity") != "1":
        fail(400, "ACTIVITY_REQUIRED", "Use the foreground session control to continue.")
    if runtime.is_cloud():
        from . import auth_cloud
        return auth_cloud.activity(request, actor)
    with db.tx() as c:
        row = require_session(c, request, actor)
        c.execute("UPDATE sessions SET last_activity=? WHERE digest=?", (int(time.time()), row["digest"]))
        return session_dto(session_row(c, request), actor)


def recent(c, request, user):
    row = require_session(c, request, user)
    if user["status"] != "ACTIVE":
        fail(403, "STAFF_DISABLED", "Your staff account is no longer active.")
    if not row["mfa_at"] or row["mfa_at"]+security.RECENT_SECONDS <= int(time.time()):
        fail(403, "REAUTH_REQUIRED", "Verify your password and authenticator again to change security settings.")
    return row


def recent_user(request: Request, actor=Depends(current_user)):
    if runtime.is_cloud():
        from . import auth_cloud
        auth_cloud.require_recent(request)
        return actor
    with db.tx() as c:
        recent(c, request, actor)
    return actor


class Reauthenticate(Strict):
    password: str = Field(min_length=1, max_length=128)
    code: str = Field(max_length=128)


@router.post("/reauthenticate")
def reauthenticate(data: Reauthenticate, request: Request, response: Response, actor=Depends(current_user)):
    failure, result = None, None
    with db.tx() as c:
        with account(c, actor["email"]) as (state, cred, user):
            require_session(c, request, user)
            failure = password_check(state, cred, user, data.password, int(time.time()))
            if not failure:
                failure = otp_check(c, state, cred, data.code, "TOTP" if re.fullmatch(r"[0-9]{6}", data.code) else "RECOVERY_CODE")
            if not failure:
                strong_success(state)
                result = new_session(c, request, response, user)
    if failure:
        raise failure
    return result


@router.get("/sessions")
def sessions(request: Request, actor=Depends(current_user)):
    if runtime.is_cloud():
        from . import auth_cloud
        return auth_cloud.sessions(request, actor)
    now = int(time.time())
    with db.tx() as c:
        rows = c.execute("SELECT * FROM sessions WHERE user_id=? AND expires_at>? AND last_activity>? ORDER BY created_at DESC", (actor["id"], now, now-900)).fetchall()
        return {"sessions": [{"id": r["public_id"], "createdAt": r["created_at"]*1000, "expiresAt": r["expires_at"]*1000, "idleExpiresAt": min(r["expires_at"], r["last_activity"]+900)*1000, "current": hmac.compare_digest(r["digest"], security.digest(request.cookies[COOKIE]))} for r in rows if r["public_id"]]}


@router.delete("/sessions/{session_id}")
def revoke_session(session_id: str, request: Request, actor=Depends(current_user)):
    if runtime.is_cloud():
        from . import auth_cloud
        return auth_cloud.revoke_session(request, actor, session_id)
    with db.tx() as c:
        with account(c, actor["email"]) as (_, _, user):
            recent(c, request, user)
            c.execute("DELETE FROM sessions WHERE public_id=? AND user_id=?", (session_id, user["id"]))
    return {"acknowledged": True}


@router.post("/sessions/revoke-others")
def revoke_others(request: Request, actor=Depends(current_user)):
    if runtime.is_cloud():
        from . import auth_cloud
        return auth_cloud.revoke_session(request, actor)
    with db.tx() as c:
        with account(c, actor["email"]) as (_, _, user):
            row = recent(c, request, user)
            c.execute("DELETE FROM sessions WHERE user_id=? AND digest<>?", (user["id"], row["digest"]))
    return {"notice": "Other sessions were signed out."}


class NewPassword(Strict):
    password: str = Field(min_length=1, max_length=128)


def notify(c, user, action):
    from . import jobs
    jobs.enqueue(c, "STAFF_SECURITY_NOTICE", None, {"userId": user["id"], "action": action})


@router.post("/change-password")
def change_password(data: NewPassword, request: Request, response: Response, actor=Depends(current_user)):
    value = security.validate_password(data.password, actor["email"])
    with db.tx() as c:
        with account(c, actor["email"]) as (_, cred, user):
            recent(c, request, user)
            if verify_password(value, cred["password_hash"]):
                fail(422, "PASSWORD_POLICY", "Choose a different passphrase.")
            c.execute("UPDATE credentials SET password_hash=?,security_version=security_version+1 WHERE user_id=?", (password_hash(value), user["id"]))
            revoke(c, user["id"])
            c.execute("UPDATE password_resets SET used_at=? WHERE user_id=? AND used_at IS NULL", (int(time.time()), user["id"]))
            notify(c, user, "PASSWORD_CHANGED")
    response.delete_cookie(COOKIE, path="/")
    response.delete_cookie("csrf_token", path="/")
    return {"notice": "Password updated. All sessions were signed out. Sign in again with your new passphrase."}


@router.post("/mfa/setup")
def mfa_setup(request: Request, actor=Depends(current_user)):
    with db.tx() as c:
        with account(c, actor["email"]) as (_, cred, user):
            row = recent(c, request, user)
            secret, expires = base64.b32encode(secrets.token_bytes(20)).decode(), int(time.time())+180
            c.execute("INSERT INTO auth_mfa_setup(session_digest,user_id,security_version,secret,expires_at) VALUES(?,?,?,?,?) ON CONFLICT(session_digest) DO UPDATE SET secret=excluded.secret,security_version=excluded.security_version,expires_at=excluded.expires_at,attempts=0", (row["digest"], user["id"], cred["security_version"], security.seal(secret, user["id"]), expires))
            return setup_dto(secret, user["email"], expires)


class Code(Strict):
    code: str = Field(max_length=128)


@router.post("/mfa/confirm")
def mfa_confirm(data: Code, request: Request, actor=Depends(current_user)):
    failure, result = None, None
    with db.tx() as c:
        with account(c, actor["email"]) as (state, cred, user):
            row = recent(c, request, user)
            setup = c.execute("SELECT * FROM auth_mfa_setup WHERE session_digest=?"+lock(c), (row["digest"],)).fetchone()
            if not setup or setup["expires_at"] <= int(time.time()) or setup["attempts"]>=5 or setup["security_version"] != cred["security_version"]:
                failure = error(400, "SETUP_EXPIRED", "Authenticator setup expired. Start setup again.")
            else:
                secret = security.unseal(setup["secret"], user["id"])
                failure = otp_check(c, state, cred, data.code, secret=secret)
                if failure and failure.status_code != 429:
                    c.execute("UPDATE auth_mfa_setup SET attempts=attempts+1 WHERE session_digest=?", (row["digest"],))
                if not failure:
                    c.execute("UPDATE credentials SET totp_secret=?,mfa_enrolled=1,last_totp_step=?,security_version=security_version+1 WHERE user_id=?", (security.seal(secret, user["id"]), state.pop("accepted_setup_step"), user["id"]))
                    codes = recovery_codes(c, user["id"])
                    revoke(c, user["id"], keep_digest=row["digest"])
                    notify(c, user, "AUTHENTICATOR_CHANGED")
                    result = {"recoveryCodes": codes, "notice": "Authenticator updated. Other sessions and previous recovery codes were revoked. Save these new codes now."}
    if failure:
        raise failure
    return result


@router.post("/recovery-codes")
def generate_recovery(request: Request, actor=Depends(current_user)):
    with db.tx() as c:
        with account(c, actor["email"]) as (_, _, user):
            recent(c, request, user)
            codes = recovery_codes(c, user["id"])
            notify(c, user, "RECOVERY_CODES_REPLACED")
            return {"recoveryCodes": codes, "notice": "Save these single-use codes now. Previous recovery codes no longer work."}


class Forgot(Strict):
    email: str = Field(min_length=3, max_length=254)


@router.post("/forgot-password")
def forgot(data: Forgot, request: Request):
    from . import staff_recovery
    with db.tx() as c:
        with account(c, data.email) as (state, cred, user):
            wait = security.quota(state, "recovery_issued", 3, 3600, int(time.time()))
            if not wait and user and user["status"] == "ACTIVE" and cred["mfa_enrolled"]:
                staff_recovery.request(c, user, state=state, quota_checked=True)
    return {"notice": "If recovery is available for this account, a single-use link has been queued. Your authenticator is still required."}


class ResetPassword(NewPassword):
    token: str = Field(min_length=32, max_length=128)
    totp: str = Field(pattern=r"^[0-9]{6}$")


@router.post("/reset-password")
def reset_password(data: ResetPassword, request: Request):
    value = security.validate_password(data.password)
    with db.tx() as c:
        hint = c.execute("SELECT user_id FROM password_resets WHERE token_digest=?", (security.digest(data.token),)).fetchone()
        email = user_email(c, hint["user_id"]) if hint else ""
    failure = None
    with db.tx() as c:
        with account(c, email) as (state, cred, user):
            reset = c.execute("SELECT * FROM password_resets WHERE token_digest=?"+lock(c), (security.digest(data.token),)).fetchone()
            now = int(time.time())
            if not reset or reset["used_at"] or reset["expires_at"]<=now or not user or user["status"] != "ACTIVE":
                failure = error(400, "INVALID_RECOVERY", "Recovery link or authenticator code is invalid or expired.")
            elif state.get("reset_locked", 0)>now:
                failure = security.throttle(state["reset_locked"]-now, "RECOVERY_THROTTLED")
            else:
                failure = otp_check(c, state, cred, data.totp)
                if failure and failure.status_code != 429:
                    state["reset_bad"] = state.get("reset_bad", 0)+1
                    if state["reset_bad"]>=5:
                        state["reset_bad"], state["reset_locked"] = 0, now+60
                    failure = error(400, "INVALID_RECOVERY", "Recovery link or authenticator code is invalid or expired.")
                if not failure:
                    security.validate_password(value, user["email"])
                    c.execute("UPDATE password_resets SET used_at=? WHERE user_id=? AND used_at IS NULL", (now, user["id"]))
                    c.execute("UPDATE credentials SET password_hash=?,security_version=security_version+1 WHERE user_id=?", (password_hash(value), user["id"]))
                    revoke(c, user["id"])
                    strong_success(state)
                    notify(c, user, "PASSWORD_RECOVERED")
                    actor_context(request, user)
    if failure:
        raise failure
    return {"notice": "Password updated. Previous sessions were revoked. Sign in with the new password and a fresh authenticator code."}


@router.post("/logout")
def logout(request: Request, response: Response, actor=Depends(current_user)):
    if runtime.is_cloud():
        from . import auth_cloud
        return auth_cloud.logout(request, actor)
    with db.tx() as c:
        c.execute("DELETE FROM sessions WHERE digest=?", (security.digest(request.cookies[COOKIE]),))
    response.delete_cookie(COOKIE, path="/")
    response.delete_cookie("csrf_token", path="/")
    return {"acknowledged": True}


if __name__ == "__main__":
    print(totp())
