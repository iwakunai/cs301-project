"""Local identity primitives and durable abuse controls. Not a cloud adapter."""
import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import struct
import time
import tempfile
import unicodedata
from cryptography.fernet import Fernet
from fastapi import HTTPException
from . import db

PASSWORD_ITERATIONS = 600_000
CHALLENGE_SECONDS = 180
IDLE_SECONDS = 900
SESSION_SECONDS = 3600
RECENT_SECONDS = 300
CHALLENGE_COOKIE = "crm_challenge"


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    value = unicodedata.normalize("NFC", password)
    hashed = hashlib.pbkdf2_hmac("sha256", value.encode(), bytes.fromhex(salt), PASSWORD_ITERATIONS).hex()
    return f"pbkdf2_sha256${PASSWORD_ITERATIONS}${salt}${hashed}"


def verify_password(password, stored):
    try:
        if stored.startswith("pbkdf2_sha256$"):
            _, count, salt, expected = stored.split("$")
            count = int(count)
            if not 310_000 <= count <= 2_000_000:
                return False
            value = unicodedata.normalize("NFC", password)
        else:
            salt, expected = stored.split(":")
            count, value = 310_000, password  # legacy hashes did not normalize
        actual = hashlib.pbkdf2_hmac("sha256", value.encode(), bytes.fromhex(salt), count).hex()
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


# Precomputed, salted, current-cost dummy verifier; unknown users perform one KDF.
DUMMY_HASH = password_hash(secrets.token_urlsafe(32))


def validate_password(password, email=""):
    value = unicodedata.normalize("NFC", password)
    if not 15 <= len(value) <= 128:
        raise HTTPException(422, detail={"code": "PASSWORD_POLICY", "message": "Use a passphrase of 15 to 128 characters."})
    folded = value.casefold()
    # Deliberately small offline starter corpus. Not comprehensive breach screening.
    blocked = {"passwordpassword", "password123456789", "123456789012345", "qwertyuiopasdfgh", "letmeinletmein123", "scroogebank12345", "localonly!301"}
    if folded in blocked or (email and folded in {email.casefold(), email.split("@")[0].casefold()}):
        raise HTTPException(422, detail={"code": "PASSWORD_POLICY", "message": "Choose a less common passphrase unrelated to your staff email."})
    return value


def local_cipher():
    default = Path(os.getenv("SQLITE_PATH", str(db.ROOT / ".local" / "crm.db"))).parent / "auth.key"
    path = Path(os.getenv("AUTH_KEY_FILE", str(default)))
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        # Publish a complete key atomically: another process must never read an
        # empty/part-written key, and must never overwrite an existing key.
        fd, temporary = tempfile.mkstemp(prefix=".auth-key-", dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(Fernet.generate_key())
                handle.flush()
                os.fsync(handle.fileno())
            try:
                os.link(temporary, path)
            except FileExistsError:
                pass
        finally:
            Path(temporary).unlink(missing_ok=True)
    return Fernet(path.read_bytes())


def seal(secret, user_id):
    return "enc:" + local_cipher().encrypt(json.dumps([user_id, secret]).encode()).decode()


def unseal(secret, user_id):
    if not secret.startswith("enc:"):
        return secret  # explicitly published local fixture / pre-upgrade seed only
    owner, value = json.loads(local_cipher().decrypt(secret[4:].encode()))
    if owner != user_id:
        raise ValueError("Authenticator binding invalid")
    return value


def totp(secret, step=None):
    step = int(time.time()) // 30 if step is None else step
    raw = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = raw[-1] & 15
    return f"{(struct.unpack('>I', raw[offset:offset+4])[0] & 0x7fffffff) % 1000000:06d}"


def lock_state(c, key):
    c.execute("INSERT INTO auth_state(id,state,updated_at) VALUES(?,?,?) ON CONFLICT(id) DO NOTHING", (key, "{}", int(time.time())))
    row = c.execute("SELECT state FROM auth_state WHERE id=?" + (" FOR UPDATE" if c.postgres else ""), (key,)).fetchone()
    return json.loads(row["state"])


def save_state(c, key, state):
    c.execute("UPDATE auth_state SET state=?,updated_at=? WHERE id=?", (json.dumps(state), int(time.time()), key))


def account_key(email):
    return "account:" + digest(email.strip().lower())


def quota(state, name, limit, window, now):
    if now >= state.get(name + "_start", 0) + window:
        state[name + "_start"], state[name] = now, 0
    if state.get(name, 0) >= limit:
        return max(1, state[name + "_start"] + window - now)
    state[name] = state.get(name, 0) + 1
    return 0


def throttle(seconds, code="LOGIN_THROTTLED"):
    return HTTPException(429, detail={"code": code, "message": "Too many attempts. Wait before trying again.", "retryAt": (int(time.time()) + seconds) * 1000}, headers={"Retry-After": str(max(1, seconds))})


def password_failure(state, now):
    count = state["password_failures"] = state.get("password_failures", 0) + 1
    if count >= 5:
        state["password_locked"] = now + min(900, 60 * 2 ** min(count - 5, 4))


def otp_failure(state, now):
    if now >= state.get("otp_start", 0) + 900:
        state["otp_start"], state["otp_failures"] = now, 0
    state["otp_failures"] = state.get("otp_failures", 0) + 1
    if state["otp_failures"] >= 10:
        state["otp_locked"] = now + 900


def auth_ingress(request):
    """Transport peer only: never trust caller-provided forwarded headers.

    Two durable IP buckets enforce a 10-request burst and 30/minute ceiling;
    a service bucket bounds total verification work. Runs before body parsing.
    """
    now = int(time.time())
    peer = request.client.host if request.client else "unknown"
    error = None
    with db.tx() as c:
        buckets=[("service",300,60),("peer:"+digest(peer),30,60),("burst:"+digest(peer),10,10)]
        if request.url.path.endswith(("/forgot-password", "/password-recovery")):
            buckets.append(("recovery-peer:"+digest(peer),10,3600))
        for key, limit, window in buckets:
            state = lock_state(c, key)
            wait = quota(state, "requests", limit, window, now)
            save_state(c, key, state)
            if wait:
                error = throttle(wait)
                break
    if error:
        raise error


def cleanup(c, now=None):
    """Bounded cleanup on the existing local lifecycle sweep, not a new timer."""
    now = int(time.time()) if now is None else now
    for table, column, before in [("auth_challenges", "expires_at", now - 3600), ("auth_mfa_setup", "expires_at", now),
                                  ("sessions", "expires_at", now), ("auth_state", "updated_at", now - 90 * 86400)]:
        primary = "session_digest" if table == "auth_mfa_setup" else "digest" if table in {"sessions", "auth_challenges"} else "id"
        lock = " FOR UPDATE SKIP LOCKED" if c.postgres else ""
        rows = c.execute(f"SELECT {primary} FROM {table} WHERE {column}<? LIMIT 100" + lock, (before,)).fetchall()
        for row in rows:
            c.execute(f"DELETE FROM {table} WHERE {primary}=?", (row[primary],))
