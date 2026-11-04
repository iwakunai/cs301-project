"""Own-account Cognito operations. Tokens, passwords and setup keys are never logged.

These APIs authorize with the caller's access token, not an administrator IAM role.
One SDK attempt only: a lost response can mean a credential change succeeded.
"""
import re

from botocore.exceptions import BotoCoreError, ClientError

from .common import make_client


class AccountSecurityError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code = status, code


class CognitoAccountSecurity:
    def __init__(self, *, client=None):
        self.client = client if client is not None else make_client("cognito-idp", read_timeout=5)

    def _call(self, operation, **parameters):
        try:
            return getattr(self.client, operation)(**parameters)
        except ClientError as error:
            code = error.response.get("Error", {}).get("Code")
            if code in {"CodeMismatchException", "EnableSoftwareTokenMFAException"}:
                raise AccountSecurityError(422, "INVALID_CODE", "That code was not accepted. Try the current code from the new authenticator.") from None
            if code in {"InvalidPasswordException", "PasswordHistoryPolicyViolationException"}:
                raise AccountSecurityError(422, "PASSWORD_POLICY", "Choose a new password that meets the staff password policy.") from None
            if code == "NotAuthorizedException":
                raise AccountSecurityError(403, "SECURITY_NOT_AUTHORIZED", "The current password or sign-in was not accepted. Check your password or sign in again.") from None
            if code in {"TooManyRequestsException", "LimitExceededException", "TooManyFailedAttemptsException"}:
                raise AccountSecurityError(429, "SECURITY_THROTTLED", "Too many attempts. Wait before trying again.") from None
            if code in {"InvalidParameterException", "SoftwareTokenMFANotFoundException", "ForbiddenException"}:
                raise AccountSecurityError(400, "SECURITY_REQUEST_REJECTED", "This security change was not accepted. Sign in again or contact the project operator.") from None
            raise AccountSecurityError(503, "SECURITY_OUTCOME_UNKNOWN", "The result could not be confirmed. Do not repeat the change automatically; sign in again to check it.") from None
        except (BotoCoreError, TimeoutError, OSError):
            raise AccountSecurityError(503, "SECURITY_OUTCOME_UNKNOWN", "The response was lost. The change may have succeeded; sign in again to check before repeating it.") from None

    def change_password(self, token, previous, proposed):
        self._call("change_password", AccessToken=token, PreviousPassword=previous, ProposedPassword=proposed)

    def associate(self, token):
        result = self._call("associate_software_token", AccessToken=token)
        secret = result.get("SecretCode")
        if not isinstance(secret, str) or not re.fullmatch(r"[A-Z2-7]{16,128}", secret):
            raise AccountSecurityError(503, "SECURITY_OUTCOME_UNKNOWN", "The setup response could not be confirmed. Start a fresh setup after signing in again.")
        return secret

    def verify(self, token, code):
        result = self._call("verify_software_token", AccessToken=token, UserCode=code, FriendlyDeviceName="Scrooge staff authenticator")
        if result.get("Status") != "SUCCESS":
            raise AccountSecurityError(422, "INVALID_CODE", "That code was not accepted. Try the current code from the new authenticator.")
