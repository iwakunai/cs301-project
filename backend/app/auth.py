"""Local-only password+TOTP identity adapter. Never expose these fixtures on AWS."""
import base64
import hashlib
import hmac
import os
import secrets
import struct
import time
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from . import db, records
from .errors import fail
from .capabilities import session_policy

router = APIRouter(prefix="/api/v1/auth", tags=["Local authentication"])
COOKIE = "crm_session"
LOCAL_PASSWORD = "LocalOnly!301"
LOCAL_TOTP = "JBSWY3DPEHPK3PXP"


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 310000).hex()
    return salt + ":" + digest


def verify_password(password, stored):
    return hmac.compare_digest(password_hash(password, stored.split(":")[0]), stored)


def totp(secret=LOCAL_TOTP, step=None):
    step = int(time.time()) // 30 if step is None else step
    digest = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 15
    return f"{(struct.unpack('>I', digest[offset:offset+4])[0] & 0x7fffffff) % 1000000:06d}"


def current_user(request: Request):
    token = request.cookies.get(COOKIE, "")
    with db.tx() as c:
        session = c.execute("SELECT * FROM sessions WHERE digest=?", (hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
        if not session or session["expires_at"] <= int(time.time()):
            fail(401, "SESSION_EXPIRED", "Sign in to continue.")
        actor = records.load(c, "user", session["user_id"])
        if actor["status"] != "ACTIVE":
            fail(403, "STAFF_DISABLED", "Your staff account is no longer active.")
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            if not hmac.compare_digest(request.headers.get("X-CSRF-Token", ""), session["csrf"]):
                fail(403, "CSRF_REQUIRED", "Refresh your session and retry.")
    request.state.actor = actor
    if records.request_context.get() is not None:
        records.request_context.get()["actor"] = actor
    records.actor_id.set(actor["id"])
    request.state.session_expires = session["expires_at"]
    return actor


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)
    totp: str = Field(pattern=r"^\d{6}$")


@router.post("/login")
def login(data: Login, request: Request, response: Response):
    normalized_email=data.email.strip().lower()
    key = hashlib.sha256(((request.client.host if request.client else "unknown") + normalized_email).encode()).hexdigest()
    error = None
    with db.tx() as c:
        attempt = c.execute("SELECT * FROM login_attempts WHERE id=?", (key,)).fetchone()
        if attempt and attempt["locked_until"] > int(time.time()):
            error = (429, "LOGIN_THROTTLED", "Too many attempts. Wait a minute.")
        else:
            lock=" FOR UPDATE" if c.postgres else ""
            cred = c.execute("SELECT * FROM credentials WHERE email=?"+lock, (normalized_email,)).fetchone()
            password_ok = verify_password(data.password, cred["password_hash"] if cred else password_hash("dummy", "00"*16))
            step = int(time.time()) // 30
            valid_steps = [s for s in (step-1, step, step+1) if hmac.compare_digest(totp(cred["totp_secret"] if cred else LOCAL_TOTP, s), data.totp)]
            user = records.load(c, "user", cred["user_id"]) if cred else None
            if not user or not password_ok or not valid_steps or user["status"] != "ACTIVE" or max(valid_steps) <= cred["last_totp_step"]:
                count = (attempt["attempts"] if attempt else 0) + 1
                c.execute("INSERT INTO login_attempts(id,attempts,locked_until) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET attempts=excluded.attempts,locked_until=excluded.locked_until", (key, count if count < 5 else 0, int(time.time())+60 if count >= 5 else 0))
                error = (401, "INVALID_LOGIN", "Email, password or authenticator code is incorrect.")
            else:
                token, csrf, expiry = secrets.token_urlsafe(32), secrets.token_urlsafe(24), int(time.time()) + 3600
                c.execute("DELETE FROM login_attempts WHERE id=?", (key,))
                c.execute("UPDATE credentials SET last_totp_step=? WHERE user_id=?", (max(valid_steps), user["id"]))
                c.execute("INSERT INTO sessions(digest,user_id,csrf,expires_at) VALUES(?,?,?,?)", (hashlib.sha256(token.encode()).hexdigest(), user["id"], csrf, expiry))
    if error:
        fail(*error)
    request.state.actor = user
    if records.request_context.get() is not None:
        records.request_context.get()["actor"] = user
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict", secure=False, max_age=3600, path="/")
    response.set_cookie("csrf_token", csrf, httponly=False, samesite="strict", secure=False, max_age=3600, path="/")
    return {"user": user, "expiresAt": expiry*1000, **session_policy(user)}


@router.get("/session")
def session(request: Request, actor=Depends(current_user)):
    return {"user": actor, "expiresAt": request.state.session_expires*1000, **session_policy(actor)}


class ResetPassword(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=32, max_length=128)
    password: str = Field(min_length=12, max_length=128)
    totp: str = Field(pattern=r"^\d{6}$")


@router.post("/reset-password")
def reset_password(data: ResetPassword, request: Request):
    if not (any(ch.isupper() for ch in data.password) and any(ch.islower() for ch in data.password) and any(ch.isdigit() for ch in data.password)):
        fail(422, "PASSWORD_POLICY", "Use at least 12 characters with upper/lowercase letters and a number.")
    error=None
    with db.tx() as c:
        lock=" FOR UPDATE" if c.postgres else ""
        reset=c.execute("SELECT * FROM password_resets WHERE token_digest=?"+lock, (hashlib.sha256(data.token.encode()).hexdigest(),)).fetchone()
        if not reset or reset["used_at"] or reset["expires_at"]<=int(time.time()):
            fail(400, "INVALID_RECOVERY", "Recovery link or authenticator code is invalid or expired.")
        user=records.load(c, "user", reset["user_id"])
        cred=c.execute("SELECT * FROM credentials WHERE user_id=?"+lock, (user["id"],)).fetchone()
        attempt_key="reset:"+reset["token_digest"]
        attempt=c.execute("SELECT * FROM login_attempts WHERE id=?",(attempt_key,)).fetchone()
        step=int(time.time())//30
        steps=[s for s in (step-1,step,step+1) if hmac.compare_digest(totp(cred["totp_secret"],s),data.totp)]
        if attempt and attempt["locked_until"]>int(time.time()):
            error=(429,"RECOVERY_THROTTLED","Too many attempts. Wait a minute before retrying.")
        elif user["status"]!="ACTIVE" or not steps or max(steps)<=cred["last_totp_step"]:
            count=(attempt["attempts"] if attempt else 0)+1
            c.execute("INSERT INTO login_attempts(id,attempts,locked_until) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET attempts=excluded.attempts,locked_until=excluded.locked_until",(attempt_key,count if count<5 else 0,int(time.time())+60 if count>=5 else 0))
            error=(400,"INVALID_RECOVERY","Recovery link or authenticator code is invalid or expired.")
        else:
            c.execute("UPDATE password_resets SET used_at=? WHERE id=?", (int(time.time()),reset["id"]))
            c.execute("UPDATE credentials SET password_hash=?,last_totp_step=? WHERE user_id=?", (password_hash(data.password),max(steps),user["id"]))
            c.execute("DELETE FROM sessions WHERE user_id=?", (user["id"],))
            c.execute("DELETE FROM login_attempts WHERE id=?",(attempt_key,))
    if error:fail(*error)
    request.state.actor=user
    return {"notice":"Password updated. Previous sessions were revoked. Sign in with the new password and a fresh authenticator code."}


@router.post("/logout")
def logout(request: Request, response: Response, actor=Depends(current_user)):
    with db.tx() as c:
        c.execute("DELETE FROM sessions WHERE digest=?", (hashlib.sha256(request.cookies[COOKIE].encode()).hexdigest(),))
    response.delete_cookie(COOKIE, path="/")
    response.delete_cookie("csrf_token", path="/")
    return {"acknowledged": True}


if __name__ == "__main__":
    print(totp())
