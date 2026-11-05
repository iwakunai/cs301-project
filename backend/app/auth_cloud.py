"""Cloud (APP_ENV=aws) staff context: Cognito bearer token -> SQL staff -> cloud session.

Cognito owns password, TOTP and recovery. CRM SQL stays the authority for role,
active status and ownership, so a valid token alone never authorizes a request.
`cloud_sessions` keeps the existing session contract (idle 15 min, absolute 1 h)
keyed by the token's origin_jti, which survives refreshes of one sign-in.

Only POST /auth/activity moves last_activity: background polling and token
refreshes must not keep an idle session alive.
"""
import logging
import re
import secrets
import threading
import time

from . import auth_security as security, db, records
from .capabilities import session_policy
from .errors import fail

IDLE_SECONDS = security.IDLE_SECONDS
ABSOLUTE_SECONDS = security.SESSION_SECONDS
RECENT_SECONDS = security.RECENT_SECONDS

# Password, MFA and recovery belong to Cognito managed login on cloud.
_MANAGED = re.compile(r"^/api/v1/(auth/(login(/.*)?|reauthenticate|change-password|mfa/.*|recovery-codes"
                      r"|forgot-password|reset-password)|users/[^/]+/password-recovery)$")

_verifier, _verifier_lock = None, threading.Lock()
log = logging.getLogger("crm.auth")


def managed_by_identity_provider(path):
    return bool(_MANAGED.match(path))


def verifier():
    global _verifier
    with _verifier_lock:
        if _verifier is None:
            from .aws.identity import CognitoAccessTokenValidator
            _verifier = CognitoAccessTokenValidator.from_env()
        return _verifier


def set_verifier(value):
    """Tests only."""
    global _verifier
    with _verifier_lock:
        _verifier = value


def identity(request):
    from .aws.identity import InvalidAccessToken
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme != "Bearer" or not token:
        fail(401, "SESSION_EXPIRED", "Sign in to continue.")
    try:
        return verifier().verify(token.strip())
    except InvalidAccessToken:
        fail(401, "SESSION_EXPIRED", "Sign in to continue.")


def _expired(row, now):
    return (row["revoked_at"] is not None or row["last_activity"] + IDLE_SECONDS <= now
            or row["auth_time"] + ABSOLUTE_SECONDS <= now)


def current_user_cloud(request):
    from .auth import actor_context
    found, now, created = identity(request), int(time.time()), False
    with db.tx() as c:
        mapping = c.execute("SELECT user_id,security_changed_at FROM staff_identities WHERE sub=?", (found.subject,)).fetchone()
        if not mapping:
            fail(403, "STAFF_NOT_PROVISIONED", "This sign-in is not linked to a staff account.")
        actor = records.load(c, "user", mapping["user_id"])
        from . import assessment
        provider = getattr(found, "provider", "staff")
        if assessment.provider_for(actor) != provider:
            fail(403, "STAFF_NOT_PROVISIONED", "This sign-in is not linked to a staff account.")
        if provider == "assessment" and (not assessment.active() or not assessment.eligible(actor)):
            fail(403, "ASSESSMENT_UNAVAILABLE", "Assessment access is not available for this account.")
        if actor["status"] != "ACTIVE":
            fail(403, "STAFF_DISABLED", "Your staff account is no longer active.")
        # Also reject pre-change tokens that had never opened a CRM session.
        if found.auth_time <= mapping["security_changed_at"]:
            fail(401, "SESSION_EXPIRED", "Sign in again after the account security change.")
        if found.auth_time + ABSOLUTE_SECONDS <= now:
            fail(401, "SESSION_EXPIRED", "Sign in to continue.")
        row = c.execute("SELECT * FROM cloud_sessions WHERE id=?", (found.origin_jti,)).fetchone()
        if not row:
            # created_at is the sign-in time from the token, not this first API call.
            inserted = c.execute(
                "INSERT INTO cloud_sessions(id,user_id,sub,public_id,created_at,last_activity,auth_time) "
                "VALUES(?,?,?,?,?,?,?) ON CONFLICT(id) DO NOTHING",
                (found.origin_jti, actor["id"], found.subject, secrets.token_urlsafe(18),
                 found.auth_time, now, found.auth_time))
            created = bool(inserted.rowcount)
            row = c.execute("SELECT * FROM cloud_sessions WHERE id=?", (found.origin_jti,)).fetchone()
        if row["user_id"] != actor["id"] or row["sub"] != found.subject or _expired(row, now):
            fail(401, "SESSION_EXPIRED", "Sign in to continue.")
    request.state.cloud_identity, request.state.cloud_session = found, dict(row)
    request.state.session_expires = min(row["auth_time"] + ABSOLUTE_SECONDS, row["last_activity"] + IDLE_SECONDS)
    actor_context(request, actor)
    if created:
        # Fallback login audit until the auth-worker consumes Cognito sign-in events.
        from . import audit
        audit.capture(actor, "LOGIN_COMPLETE", "USER", actor["id"])
    return actor


def session_dto(row, user):
    absolute = row["auth_time"] + ABSOLUTE_SECONDS
    expiry = min(absolute, row["last_activity"] + IDLE_SECONDS)
    return {"user": user, "expiresAt": expiry * 1000, "idleExpiresAt": expiry * 1000,
            "absoluteExpiresAt": absolute * 1000, "serverTime": int(time.time()) * 1000,
            "authenticatedAt": row["auth_time"] * 1000, **session_policy(user)}


def session(request, actor):
    return session_dto(request.state.cloud_session, actor)


def activity(request, actor):
    row, now = request.state.cloud_session, int(time.time())
    with db.tx() as c:
        c.execute("UPDATE cloud_sessions SET last_activity=? WHERE id=? AND revoked_at IS NULL", (now, row["id"]))
        fresh = c.execute("SELECT * FROM cloud_sessions WHERE id=?", (row["id"],)).fetchone()
    if not fresh or _expired(fresh, now):
        fail(401, "SESSION_EXPIRED", "Sign in to continue.")
    return session_dto(fresh, actor)


def logout(request, actor):
    with db.tx() as c:
        c.execute("UPDATE cloud_sessions SET revoked_at=? WHERE id=? AND revoked_at IS NULL",
                  (int(time.time()), request.state.cloud_session["id"]))
    return {"acknowledged": True}


def sessions(request, actor):
    now = int(time.time())
    with db.tx() as c:
        rows = c.execute("SELECT public_id,id,created_at,last_activity,auth_time FROM cloud_sessions "
                         "WHERE user_id=? AND revoked_at IS NULL AND last_activity>? AND auth_time>? "
                         "ORDER BY created_at DESC LIMIT 100", (actor["id"], now-IDLE_SECONDS, now-ABSOLUTE_SECONDS)).fetchall()
    return {"sessions": [{"id": r["public_id"], "createdAt": r["created_at"]*1000,
                           "expiresAt": (r["auth_time"]+ABSOLUTE_SECONDS)*1000,
                           "idleExpiresAt": min(r["auth_time"]+ABSOLUTE_SECONDS, r["last_activity"]+IDLE_SECONDS)*1000,
                           "current": r["id"] == request.state.cloud_session["id"]} for r in rows],
            "limit": 100}


def revoke_session(request, actor, public_id=None):
    require_recent(request)
    from .cloud_security import locked_session
    with locked_session(request, actor) as c:
        if public_id is None:
            c.execute("UPDATE cloud_sessions SET revoked_at=? WHERE user_id=? AND id<>? AND revoked_at IS NULL",
                      (int(time.time()), actor["id"], request.state.cloud_session["id"]))
        else:
            c.execute("UPDATE cloud_sessions SET revoked_at=? WHERE user_id=? AND public_id=? AND revoked_at IS NULL",
                      (int(time.time()), actor["id"], public_id))
    return {"acknowledged": True}


def require_recent(request):
    found = getattr(request.state, "cloud_identity", None)
    if not found or found.auth_time + RECENT_SECONDS <= int(time.time()):
        fail(403, "REAUTH_REQUIRED", "Sign in again to confirm this change.")


def revoke_user_sessions(c, user_id):
    """Inside the caller's transaction (departure)."""
    c.execute("UPDATE cloud_sessions SET revoked_at=? WHERE user_id=? AND revoked_at IS NULL",
              (int(time.time()), user_id))


def invalidate_account_sessions(c, user_id):
    revoke_user_sessions(c, user_id)
    c.execute("UPDATE staff_identities SET security_changed_at=? WHERE user_id=?", (int(time.time()), user_id))


def subject_for(c, user_id):
    row = c.execute("SELECT sub FROM staff_identities WHERE user_id=?", (user_id,)).fetchone()
    return row["sub"] if row else None


_admin, _assessment_admin, _admin_lock = None, None, threading.Lock()


def staff_admin(provider="staff"):
    global _admin, _assessment_admin
    with _admin_lock:
        if provider == "assessment":
            if _assessment_admin is None:
                import os
                from .aws.cognito_admin import CognitoStaffAdmin
                _assessment_admin = CognitoStaffAdmin(os.getenv("ASSESSMENT_USER_POOL_ID", ""))
            return _assessment_admin
        if provider != "staff":
            raise ValueError("Unknown staff identity provider.")
        if _admin is None:
            from .aws.cognito_admin import CognitoStaffAdmin
            _admin = CognitoStaffAdmin.from_env()
        return _admin


def set_staff_admin(value):
    """Tests only."""
    global _admin
    with _admin_lock:
        _admin = value


def lifecycle_repair(limit=50):
    """Bounded scheduled repair (Scheduler LIFECYCLE_REPAIR only, never HTTP)."""
    from .aws.cognito_admin import StaffIdentityError
    now = int(time.time())
    with db.tx() as c:
        pruned = c.execute("DELETE FROM cloud_sessions WHERE id IN (SELECT id FROM cloud_sessions "
                           "WHERE auth_time<? ORDER BY auth_time LIMIT 500)",
                           (now - ABSOLUTE_SECONDS - 86400,)).rowcount
        rows = c.execute("SELECT s.sub,s.user_id FROM staff_identities s JOIN records r ON r.kind='user' AND r.id=s.user_id "
                         "WHERE CAST(r.data AS jsonb)->>'status'='DISABLED' ORDER BY s.created_at LIMIT ?",
                         (limit,)).fetchall()
        from .assessment import provider_for
        targets = [(row["sub"], provider_for(records.load(c, "user", row["user_id"]))) for row in rows]
    disabled, failed = 0, 0
    for sub, provider in targets:
        try:
            admin = staff_admin() if provider == "staff" else staff_admin(provider)
            if admin.is_enabled(sub):
                admin.disable(sub)
                disabled += 1
        except StaffIdentityError as exc:
            failed += 1
            log.error("Lifecycle identity repair failed [%s]", exc.code)
    return {"prunedSessions": pruned, "identitiesDisabled": disabled, "identityFailures": failed}
