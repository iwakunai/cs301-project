"""Cloud-only self-service security. Local password/TOTP storage is never used."""
from contextlib import contextmanager
import re
import threading
import time
import uuid

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field

from . import auth, auth_cloud, db, records, runtime
from .aws.account_security import AccountSecurityError, CognitoAccountSecurity
from .errors import fail

router = APIRouter(prefix="/api/v1/auth/cloud", tags=["Cloud account security"])
_provider, _provider_lock = None, threading.Lock()
SCOPE = "aws.cognito.signin.user.admin"


def provider():
    global _provider
    with _provider_lock:
        if _provider is None:
            _provider = CognitoAccountSecurity()
        return _provider


def cloud_user(request: Request):
    if not runtime.is_cloud():
        fail(404, "NOT_FOUND", "This operation is available only in the cloud environment.")
    actor = auth.current_user(request)
    request.state.audit_entity_id = actor["id"]
    return actor


def sensitive_user(request: Request, actor=Depends(cloud_user)):
    auth_cloud.require_recent(request)
    if SCOPE not in request.state.cloud_identity.scopes:
        fail(403, "SECURITY_SCOPE_REQUIRED", "Sign out and sign in again. If this persists, the project operator must deploy the Cognito self-service scope.")
    return actor


def access_token(request):
    # cloud_user has already verified this exact bearer token and its SQL staff/session mapping.
    return request.headers["Authorization"].split(" ", 1)[1].strip()


@contextmanager
def locked_session(request, actor):
    """Serialize rare security changes per user, including the bounded provider call.

    Never hold these locks around a long-running worker. Provider timeout is 5s;
    a commit/response loss remains UNKNOWN and must not trigger an automatic retry.
    """
    with db.tx() as c:
        lock = " FOR UPDATE" if c.postgres else ""
        c.execute("SELECT id FROM records WHERE kind='user' AND id=?" + lock, (actor["id"],)).fetchone()
        if records.load(c, "user", actor["id"])["status"] != "ACTIVE":
            fail(403, "STAFF_DISABLED", "Your staff account is no longer active.")
        c.execute("SELECT user_id FROM staff_identities WHERE user_id=?" + lock, (actor["id"],)).fetchone()
        row = c.execute("SELECT * FROM cloud_sessions WHERE id=?" + lock, (request.state.cloud_session["id"],)).fetchone()
        if not row or row["user_id"] != actor["id"] or auth_cloud._expired(row, int(time.time())):
            fail(401, "SESSION_EXPIRED", "Sign in to continue.")
        yield c


def reject(error):
    fail(error.status, error.code, str(error))


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    currentPassword: str = Field(min_length=1, max_length=128)
    newPassword: str = Field(min_length=12, max_length=128)


class SetupConfirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    setupId: str = Field(pattern=r"^[a-f0-9]{32}$")
    code: str = Field(pattern=r"^[0-9]{6}$")


@router.post("/change-password")
def change_password(data: PasswordChange, request: Request, actor=Depends(sensitive_user)):
    if data.currentPassword == data.newPassword or re.search(r"\s", data.newPassword):
        fail(422, "PASSWORD_POLICY", "Choose a different password without whitespace.")
    failure = None
    with locked_session(request, actor) as c:
        try:
            provider().change_password(access_token(request), data.currentPassword, data.newPassword)
        except AccountSecurityError as error:
            failure = error
        if failure is None or failure.code == "SECURITY_OUTCOME_UNKNOWN":
            # A transport failure may follow a successful credential write: fail closed.
            auth_cloud.invalidate_account_sessions(c, actor["id"])
            c.execute("DELETE FROM cloud_mfa_setups WHERE user_id=?", (actor["id"],))
    if failure:
        reject(failure)
    return {"notice": "Password updated. Your CRM sessions were signed out. Sign in again with your new password."}


@router.post("/mfa/setup")
def start_setup(request: Request, actor=Depends(sensitive_user)):
    from .assessment import provider_for
    if provider_for(actor) == "assessment":
        fail(409, "ASSESSMENT_MFA_DISABLED", "Authenticator setup is not required for this assessment account.")
    setup_id, expires = uuid.uuid4().hex, int(time.time()) + 180
    try:
        with locked_session(request, actor) as c:
            secret = provider().associate(access_token(request))
            c.execute("INSERT INTO cloud_mfa_setups(user_id,session_id,setup_id,expires_at,attempts) VALUES(?,?,?,?,0) "
                      "ON CONFLICT(user_id) DO UPDATE SET session_id=excluded.session_id,setup_id=excluded.setup_id,expires_at=excluded.expires_at,attempts=0",
                      (actor["id"], request.state.cloud_session["id"], setup_id, expires))
    except AccountSecurityError as error:
        reject(error)
    return {**auth.setup_dto(secret, actor["email"], expires), "setupId": setup_id}


@router.post("/mfa/confirm")
def confirm_setup(data: SetupConfirmation, request: Request, actor=Depends(sensitive_user)):
    failure = None
    with locked_session(request, actor) as c:
        row = c.execute("SELECT * FROM cloud_mfa_setups WHERE user_id=?", (actor["id"],)).fetchone()
        if not row or row["session_id"] != request.state.cloud_session["id"] or row["setup_id"] != data.setupId or row["expires_at"] <= int(time.time()) or row["attempts"] >= 5:
            fail(409, "SETUP_EXPIRED", "This setup expired, was replaced, or used too many attempts. Start a new setup.")
        c.execute("UPDATE cloud_mfa_setups SET attempts=attempts+1 WHERE user_id=?", (actor["id"],))
        try:
            provider().verify(access_token(request), data.code)
        except AccountSecurityError as error:
            failure = error
            # No replay after an uncertain provider write. A new setup requires a new explicit action.
            if error.code == "SECURITY_OUTCOME_UNKNOWN":
                c.execute("DELETE FROM cloud_mfa_setups WHERE user_id=?", (actor["id"],))
                auth_cloud.invalidate_account_sessions(c, actor["id"])
        else:
            c.execute("DELETE FROM cloud_mfa_setups WHERE user_id=?", (actor["id"],))
            auth_cloud.invalidate_account_sessions(c, actor["id"])
    if failure:
        reject(failure)
    return {"notice": "Authenticator replaced. Your CRM sessions were signed out. Sign in with the new authenticator."}


@router.delete("/mfa/setup/{setup_id}")
def discard_setup(setup_id: str, request: Request, actor=Depends(cloud_user)):
    with locked_session(request, actor) as c:
        c.execute("DELETE FROM cloud_mfa_setups WHERE user_id=? AND session_id=? AND setup_id=?",
                  (actor["id"], request.state.cloud_session["id"], setup_id))
    return {"acknowledged": True}
