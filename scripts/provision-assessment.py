#!/usr/bin/env python3
"""Preview/link exactly two pre-created assessment identities. Never accepts passwords."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

from botocore.exceptions import ClientError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


class ProvisioningFailure(RuntimeError):
    """Fixed operator stage and allowlisted code; never raw provider/configuration text."""

    def __init__(self, stage, error):
        codes = {"AccessDenied", "AccessDeniedException", "NotAuthorizedException", "UserNotFoundException",
                 "ResourceNotFoundException", "AssessmentIdentityInvalid", "ExpiredToken", "ExpiredTokenException",
                 "InvalidClientTokenId", "UnrecognizedClientException", "ThrottlingException", "TooManyRequestsException",
                 "DatabaseErrorException", "DatabaseUnavailableException", "DatabaseResumingException",
                 "SecretsErrorException", "BadRequestException", "UnsupportedResultException"}
        code = error.response.get("Error", {}).get("Code") if isinstance(error, ClientError) else getattr(error, "code", None)
        kind = type(error).__name__
        self.stage = stage
        self.code = (code if isinstance(code, str) and code in codes else kind if kind in {
            "CloudConfigurationError", "CalledProcessError", "TimeoutExpired", "JSONDecodeError", "KeyError",
            "ValueError", "TypeError", "FileNotFoundError", "ModuleNotFoundError", "NoCredentialsError",
            "PartialCredentialsError", "EndpointConnectionError", "ReadTimeoutError", "ConnectTimeoutError",
            "StaffIdentityError", "DataAPIError", "DuplicateKey", "CommitOutcomeUnknown"} else "UnexpectedError")


@contextmanager
def stage(name):
    try:
        yield
    except Exception as error:
        raise ProvisioningFailure(name, error) from None


def relink_staff(c, candidate, email, role, sub, *, apply):
    """Explicit, atomic conversion of one fixed grading account; retain its CRM identity."""
    from app import auth_cloud, records
    lock = " FOR UPDATE" if c.postgres else ""
    row = c.execute("SELECT data FROM records WHERE kind='user' AND id=?" + lock,
                    (candidate["id"],)).fetchone()
    user = json.loads(row["data"]) if row else {}
    old = c.execute("SELECT sub FROM staff_identities WHERE user_id=?" + lock,
                    (candidate["id"],)).fetchall()
    if (user.get("email", "").lower() != email or user.get("role") != role
            or user.get("status") != "ACTIVE" or user.get("identityProvider", "staff") != "staff"
            or len(old) != 1 or old[0]["sub"] == sub):
        raise ValueError("Existing grading staff record is not eligible for an explicit relink.")
    if apply:
        auth_cloud.revoke_user_sessions(c, user["id"])
        removed = c.execute("DELETE FROM staff_identities WHERE user_id=? AND sub=?",
                            (user["id"], old[0]["sub"]))
        if removed.rowcount != 1:
            raise ValueError("Existing grading mapping changed; relink refused.")
        now = int(time.time())
        c.execute("INSERT INTO staff_identities(sub,user_id,created_at,security_changed_at) VALUES(?,?,?,?)",
                  (sub, user["id"], now, now))
        updated = {**user, "identityProvider": "assessment", "updatedAt": records.now()}
        records.save(c, "user", updated, expected=user["version"])
    return {"email": email, "role": role, "action": "relinked" if apply else "would-relink", "id": user["id"]}


def provision(c, identities, *, apply=False, relink_existing_staff=False):
    from app import records
    from app.assessment import ACCOUNTS
    if set(identities) != set(ACCOUNTS) or len(set(identities.values())) != 2:
        raise ValueError("Exactly two distinct configured assessment identities are required.")
    users = records.list_records(c, "user")
    result = []
    for email, (name, role) in ACCOUNTS.items():
        sub = str(uuid.UUID(identities[email]))
        same_email = [u for u in users if u.get("email", "").lower() == email]
        mapping = c.execute("SELECT user_id FROM staff_identities WHERE sub=?", (sub,)).fetchone()
        if same_email or mapping:
            if relink_existing_staff and len(same_email) == 1 and not mapping:
                result.append(relink_staff(c, same_email[0], email, role, sub, apply=apply))
                continue
            if (len(same_email) != 1 or not mapping or mapping["user_id"] != same_email[0]["id"]
                    or same_email[0].get("identityProvider") != "assessment"
                    or same_email[0]["role"] != role or same_email[0]["status"] != "ACTIVE"):
                raise ValueError("An assessment identity conflicts with an existing staff record; nothing may be overwritten.")
            result.append({"email": email, "role": role, "action": "unchanged", "id": same_email[0]["id"]})
            continue
        user_id = str(uuid.uuid4())
        if apply:
            stamp = records.now()
            records.save(c, "user", {"id": user_id, "email": email, "name": name, "role": role,
                         "identityProvider": "assessment", "status": "ACTIVE", "version": 1,
                         "lastLoginAt": "Never", "createdAt": stamp, "updatedAt": stamp, "assignedClientCount": 0})
            c.execute("INSERT INTO staff_identities(sub,user_id,created_at) VALUES(?,?,?)", (sub, user_id, int(time.time())))
        result.append({"email": email, "role": role, "action": "created" if apply else "would-create", "id": user_id})
    return result


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--confirm", default="")
    parser.add_argument("--relink-existing-staff", action="store_true",
                        help="Preview/relink only fixed grading staff with matching ACTIVE roles, preserving CRM IDs.")
    parser.add_argument("--confirm-relink", default="")
    args = parser.parse_args(argv)
    if args.apply and args.confirm != "link-assessment-accounts":
        parser.error("--apply requires --confirm link-assessment-accounts")
    if args.apply and args.relink_existing_staff and args.confirm_relink != "relink-assessment-staff":
        parser.error("Applying a staff relink requires --confirm-relink relink-assessment-staff")
    # Bind all settings to the initialized foundation state, never inherited SQL/pool overrides.
    with stage("foundation-output"):
        output = subprocess.run(["tofu", "-chdir=tofu", "output", "-json", "stack"], cwd=ROOT,
                                capture_output=True, text=True, timeout=120, check=True)
        stack = json.loads(output.stdout)
        core = stack["backend_env"]["core"]
        pool = core.get("ASSESSMENT_USER_POOL_ID", "")
        if not pool or pool == core["COGNITO_USER_POOL_ID"]:
            raise ValueError("Deploy the separate staged assessment pool before provisioning.")
        os.environ.update({k: v for k, v in core.items() if k.startswith(("AURORA_", "COGNITO_", "ASSESSMENT_"))})
        os.environ.update(APP_ENV="aws", AWS_ADAPTERS_ENABLED="1")
    with stage("aws-account"):
        from app.aws.common import make_client
        if make_client("sts").get_caller_identity()["Account"] != stack["account_id"]:
            raise ValueError("Operator account does not match the reviewed foundation.")
    from app.aws.cognito_admin import CognitoStaffAdmin
    from app.assessment import ACCOUNTS
    from app import audit, db
    with stage("cognito-client"):
        admin = CognitoStaffAdmin(pool)
    identities = {}
    for email in ACCOUNTS:
        with stage("cognito-admin" if email == "admin@crm.com" else "cognito-agent"):
            identities[email] = admin.assessment_identity(email)
    with stage("database-link"):
        with db.tx() as c:
            # Serialise rare operator runs before duplicate checks. No business feature locks change.
            c.execute("SELECT pg_advisory_xact_lock(301202611)")
            result = provision(c, identities, apply=args.apply, relink_existing_staff=args.relink_existing_staff)
    if args.apply:
        operator = {"id": "service-assessment-provisioning", "name": "Assessment provisioning operator", "role": "SERVICE"}
        for row in result:
            action = "ASSESSMENT_RELINK" if row["action"] == "relinked" else "ASSESSMENT_PROVISION"
            audit.capture(operator, action, "USER", row["id"],
                          event_id=str(uuid.uuid5(uuid.NAMESPACE_URL, "assessment-provision:" + identities[row["email"]])))
    print(json.dumps({"applied": args.apply, "accounts": [{k: r[k] for k in ("email", "role", "action")} for r in result]}))
    return 0


def main(argv=None):
    try:
        return run(argv)
    except ProvisioningFailure as error:
        print(f"Assessment provisioning failed at {error.stage} ({error.code}). "
              "No automatic retry; reconcile any provision outcome before retrying.", file=sys.stderr)
        return 1
    except Exception:
        # Runtime/provider exceptions may contain sensitive values; never print them.
        print("Assessment provisioning failed. Check configuration, identity settings and role permissions; no automatic retry.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
