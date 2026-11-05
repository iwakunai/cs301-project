"""Cognito staff lifecycle: create, disable (with global sign-out) and enable.

CRM SQL remains the role/active/ownership authority; these calls only keep the
identity provider aligned. Error text from the provider is never returned.
"""
import os
import re

from botocore.exceptions import ClientError

from .common import CloudConfigurationError, make_client


class StaffIdentityError(RuntimeError):
    """Cognito refused or failed; the code is safe to log, the message is generic."""

    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code


def _code(error):
    code = error.response.get("Error", {}).get("Code") if isinstance(error, ClientError) else None
    return code if isinstance(code, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", code) else type(error).__name__


def _attributes(user):
    items = user.get("UserAttributes", user.get("Attributes", []))
    return {item["Name"]: item["Value"] for item in items if "Name" in item and "Value" in item}


class CognitoStaffAdmin:
    def __init__(self, user_pool_id, *, client=None):
        if not isinstance(user_pool_id, str) or not re.fullmatch(r"ap-southeast-1_[A-Za-z0-9]{1,55}", user_pool_id):
            raise CloudConfigurationError("Configure a Singapore Cognito user pool ID.")
        self.pool = user_pool_id
        self.client = client if client is not None else make_client("cognito-idp", read_timeout=10)

    @classmethod
    def from_env(cls, *, client=None):
        return cls(os.getenv("COGNITO_USER_POOL_ID", ""), client=client)

    def create(self, email, name, *, reuse_unmapped=None):
        """Return the new user's sub. Cognito emails the temporary password.

        If the username already exists (a retry after a failed SQL commit), the
        existing sub is reused only when the email matches and `reuse_unmapped(sub)`
        confirms no staff mapping exists for it.
        """
        email = email.strip().lower()
        try:
            result = self.client.admin_create_user(
                UserPoolId=self.pool, Username=email, DesiredDeliveryMediums=["EMAIL"],
                UserAttributes=[{"Name": "email", "Value": email}, {"Name": "email_verified", "Value": "true"},
                                {"Name": "name", "Value": name}])
            return _attributes(result["User"])["sub"]
        except ClientError as error:
            if _code(error) != "UsernameExistsException":
                raise StaffIdentityError("Staff identity could not be created.", _code(error)) from None
        try:
            existing = self.client.admin_get_user(UserPoolId=self.pool, Username=email)
        except ClientError as error:
            raise StaffIdentityError("Staff identity could not be confirmed.", _code(error)) from None
        attributes = _attributes(existing)
        sub = attributes.get("sub")
        if not sub or attributes.get("email", "").lower() != email or reuse_unmapped is None or not reuse_unmapped(sub):
            raise StaffIdentityError("A staff identity already exists for that email.", "UsernameExistsException")
        return sub

    def disable(self, username):
        try:
            self.client.admin_disable_user(UserPoolId=self.pool, Username=username)
            self.client.admin_user_global_sign_out(UserPoolId=self.pool, Username=username)
        except ClientError as error:
            raise StaffIdentityError("Staff identity could not be disabled.", _code(error)) from None

    def enable(self, username):
        try:
            self.client.admin_enable_user(UserPoolId=self.pool, Username=username)
        except ClientError as error:
            raise StaffIdentityError("Staff identity could not be enabled.", _code(error)) from None

    def is_enabled(self, username):
        try:
            return bool(self.client.admin_get_user(UserPoolId=self.pool, Username=username).get("Enabled"))
        except ClientError as error:
            raise StaffIdentityError("Staff identity could not be read.", _code(error)) from None

    def assessment_identity(self, email):
        """Read an operator-created synthetic identity; never create or email it."""
        from ..assessment import ACCOUNTS
        if email not in ACCOUNTS:
            raise ValueError("Unknown assessment account.")
        try:
            result = self.client.admin_get_user(UserPoolId=self.pool, Username=email)
        except ClientError as error:
            raise StaffIdentityError("Create the assessment identity in its configured pool first.", _code(error)) from None
        attributes = _attributes(result)
        if (attributes.get("email", "").lower() != email or attributes.get("email_verified") != "true"
                or not result.get("Enabled")
                or result.get("UserStatus") not in {"CONFIRMED", "FORCE_CHANGE_PASSWORD"}):
            raise StaffIdentityError("Assessment identity settings require operator attention.", "AssessmentIdentityInvalid")
        from uuid import UUID
        try:
            return str(UUID(attributes["sub"]))
        except (KeyError, TypeError, ValueError):
            raise StaffIdentityError("Assessment identity could not be confirmed.", "AssessmentIdentityInvalid") from None
