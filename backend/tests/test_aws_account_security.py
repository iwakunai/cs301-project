"""Exact Cognito SDK calls and safe errors; Botocore Stubber, never AWS."""
import boto3
import pytest
from botocore.stub import Stubber

from app.aws.account_security import AccountSecurityError, CognitoAccountSecurity


def client():
    return boto3.client("cognito-idp", region_name="ap-southeast-1", aws_access_key_id="offline", aws_secret_access_key="offline")


def test_token_authorized_operations_never_use_an_admin_identity():
    sdk = client()
    adapter = CognitoAccountSecurity(client=sdk)
    with Stubber(sdk) as stub:
        stub.add_response("change_password", {}, {"AccessToken": "test-token", "PreviousPassword": "old-password", "ProposedPassword": "new-password"})
        stub.add_response("associate_software_token", {"SecretCode": "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"}, {"AccessToken": "test-token"})
        stub.add_response("verify_software_token", {"Status": "SUCCESS"}, {"AccessToken": "test-token", "UserCode": "012345", "FriendlyDeviceName": "Scrooge staff authenticator"})
        adapter.change_password("test-token", "old-password", "new-password")
        assert adapter.associate("test-token") == "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
        adapter.verify("test-token", "012345")
        stub.assert_no_pending_responses()


@pytest.mark.parametrize("code,status", [("NotAuthorizedException",403),("InvalidPasswordException",422),("TooManyRequestsException",429),("InternalErrorException",503)])
def test_provider_messages_never_escape_and_calls_are_not_retried(code, status):
    sdk = client()
    with Stubber(sdk) as stub:
        stub.add_client_error("change_password", service_error_code=code, service_message="private-provider-text", expected_params={"AccessToken":"test-token","PreviousPassword":"old","ProposedPassword":"new"})
        with pytest.raises(AccountSecurityError) as found:
            CognitoAccountSecurity(client=sdk).change_password("test-token","old","new")
        assert found.value.status == status and "private-provider-text" not in str(found.value)
        stub.assert_no_pending_responses()


def test_non_successful_verification_and_invalid_setup_key_are_refused():
    sdk = client()
    with Stubber(sdk) as stub:
        stub.add_response("verify_software_token", {"Status":"ERROR"})
        stub.add_response("associate_software_token", {"SecretCode":"invalid-private-key"})
        for operation in (lambda: CognitoAccountSecurity(client=sdk).verify("token","123456"), lambda: CognitoAccountSecurity(client=sdk).associate("token")):
            with pytest.raises(AccountSecurityError): operation()
