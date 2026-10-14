"""Real botocore models and offline signed URLs; not S3/KMS/Object Lock acceptance."""
import base64
import hashlib
from datetime import datetime, timedelta, timezone
from io import BytesIO
from urllib.parse import parse_qs, urlsplit

import boto3
import pytest
from botocore.config import Config
from botocore.exceptions import ClientError
from botocore.response import StreamingBody
from botocore.stub import Stubber

from app.aws.common import CloudConfigurationError
from app.aws.storage import MAX_BYTES, ObjectIntegrityError, S3PrivateObjects

REGISTRATION = "10d3fc24-9b11-42e0-b852-b9eab411e302"
KMS = "arn:aws:kms:ap-southeast-1:123456789012:key/10d3fc24-9b11-42e0-b852-b9eab411e302"
DATA = b"%PDF-synthetic-original"
DIGEST = hashlib.sha256(DATA).hexdigest()
CHECKSUM = base64.b64encode(bytes.fromhex(DIGEST)).decode()
EXPECTED = {"size": len(DATA), "mime_type": "application/pdf", "sha256": DIGEST}
PARAMS = {"Bucket": "crm-private-test", "Key": "originals/" + REGISTRATION, "ExpectedBucketOwner": "123456789012"}


@pytest.fixture
def service():
    client = boto3.client("s3", region_name="ap-southeast-1", aws_access_key_id="test", aws_secret_access_key="test",
                          config=Config(signature_version="s3v4", retries={"total_max_attempts": 1}))
    return S3PrivateObjects("crm-private-test", "originals/", KMS, client=client)


def metadata(**changes):
    return {"VersionId": "version-exact-1", "ContentLength": len(DATA), "ContentType": "application/pdf",
            "ChecksumSHA256": CHECKSUM, "ServerSideEncryption": "aws:kms", "SSEKMSKeyId": KMS, **changes}


def test_presign_put_binds_checksum_encryption_conditional_create_and_size(service):
    result = service.upload_url(REGISTRATION, **EXPECTED)
    query = parse_qs(urlsplit(result["url"]).query)
    assert query["X-Amz-Expires"] == ["300"]
    signed = set(query["X-Amz-SignedHeaders"][0].split(";"))
    assert {"content-type", "content-length", "if-none-match", "x-amz-checksum-sha256",
            "x-amz-server-side-encryption", "x-amz-server-side-encryption-aws-kms-key-id",
            "x-amz-expected-bucket-owner"} <= signed
    assert result["requiredHeaders"]["If-None-Match"] == "*"
    assert result["requiredHeaders"]["x-amz-checksum-sha256"] == CHECKSUM
    assert result["expectedSize"] == len(DATA)
    assert urlsplit(result["url"]).path == "/originals/" + REGISTRATION


def test_head_accepts_only_exact_version_size_digest_type_and_kms(service):
    with Stubber(service.client) as stub:
        stub.add_response("head_object", metadata(), {**PARAMS, "VersionId": "version-exact-1", "ChecksumMode": "ENABLED"})
        assert service.inspect_uploaded(REGISTRATION, "version-exact-1", **EXPECTED)["sha256"] == DIGEST
        stub.assert_no_pending_responses()


@pytest.mark.parametrize("changes", [{"VersionId": "different-version"}, {"ContentLength": 1},
                                     {"ContentType": "text/html"}, {"ChecksumSHA256": "wrong"},
                                     {"ServerSideEncryption": "AES256"}, {"SSEKMSKeyId": KMS.replace("key/", "key/other-")}])
def test_head_rejects_registration_mismatch(service, changes):
    with Stubber(service.client) as stub:
        stub.add_response("head_object", metadata(**changes), {**PARAMS, "VersionId": "version-exact-1", "ChecksumMode": "ENABLED"})
        with pytest.raises(ObjectIntegrityError):
            service.inspect_uploaded(REGISTRATION, "version-exact-1", **EXPECTED)


def test_get_url_preserves_exact_version_no_store_and_expiry(service):
    result = service.read_url(REGISTRATION, "version-exact-1")
    query = parse_qs(urlsplit(result["url"]).query)
    assert query["versionId"] == ["version-exact-1"] and query["X-Amz-Expires"] == ["60"]
    assert query["response-cache-control"] == ["no-store"]
    assert query["response-content-disposition"] == ["attachment"]


@pytest.mark.parametrize("data", [DATA, DATA[:-1] + b"!", DATA + b"extra"])
def test_stream_is_bounded_verified_and_closed(service, data):
    raw = BytesIO(data)
    with Stubber(service.client) as stub:
        stub.add_response("get_object", {**metadata(), "Body": StreamingBody(raw, len(data))},
                          {**PARAMS, "VersionId": "version-exact-1", "ChecksumMode": "ENABLED"})
        if data == DATA:
            assert service.read_bytes(REGISTRATION, "version-exact-1", **EXPECTED) == DATA
        else:
            with pytest.raises(ObjectIntegrityError):
                service.read_bytes(REGISTRATION, "version-exact-1", **EXPECTED)
    assert raw.closed


def put_params(data=DATA, mime_type="application/pdf", **retention):
    return {**PARAMS, "Body": data, "ContentLength": len(data), "ContentType": mime_type,
            "ChecksumSHA256": base64.b64encode(hashlib.sha256(data).digest()).decode(),
            "IfNoneMatch": "*", "ServerSideEncryption": "aws:kms", "SSEKMSKeyId": KMS, **retention}


def test_write_once_exact_version_and_no_implicit_retention(service):
    with Stubber(service.client) as stub:
        stub.add_response("put_object", {"VersionId": "version-exact-1"}, put_params())
        receipt = service.write_once(REGISTRATION, DATA, mime_type="application/pdf")
        assert receipt["versionId"] == "version-exact-1" and receipt["sha256"] == DIGEST


def test_conditional_duplicate_verifies_digest_and_retention(service):
    until = datetime.now(timezone.utc) + timedelta(hours=1)
    with Stubber(service.client) as stub:
        stub.add_client_error("put_object", service_error_code="PreconditionFailed", http_status_code=412,
                              expected_params=put_params(ObjectLockMode="GOVERNANCE", ObjectLockRetainUntilDate=until))
        stub.add_response("head_object", metadata(ObjectLockMode="GOVERNANCE", ObjectLockRetainUntilDate=until),
                          {**PARAMS, "ChecksumMode": "ENABLED"})
        assert service.write_once(REGISTRATION, DATA, mime_type="application/pdf", retention_until=until)["versionId"] == "version-exact-1"


def test_conditional_duplicate_cannot_hide_different_bytes(service):
    with Stubber(service.client) as stub:
        stub.add_client_error("put_object", service_error_code="PreconditionFailed", http_status_code=412, expected_params=put_params())
        stub.add_response("head_object", metadata(ChecksumSHA256="different"), {**PARAMS, "ChecksumMode": "ENABLED"})
        with pytest.raises(ObjectIntegrityError):
            service.write_once(REGISTRATION, DATA, mime_type="application/pdf")


def test_conditional_duplicate_cannot_hide_missing_retention(service):
    until = datetime.now(timezone.utc) + timedelta(hours=1)
    with Stubber(service.client) as stub:
        stub.add_client_error("put_object", service_error_code="PreconditionFailed", http_status_code=412,
                              expected_params=put_params(ObjectLockMode="GOVERNANCE", ObjectLockRetainUntilDate=until))
        stub.add_response("head_object", metadata(), {**PARAMS, "ChecksumMode": "ENABLED"})
        with pytest.raises(ObjectIntegrityError, match="retention"):
            service.write_once(REGISTRATION, DATA, mime_type="application/pdf", retention_until=until)


def test_409_conflict_is_not_blindly_retried(service):
    with Stubber(service.client) as stub:
        stub.add_client_error("put_object", service_error_code="ConditionalRequestConflict", http_status_code=409, expected_params=put_params())
        with pytest.raises(ClientError):
            service.write_once(REGISTRATION, DATA, mime_type="application/pdf")
        stub.assert_no_pending_responses()


@pytest.mark.parametrize("registration,version", [("../../secret", "v"), (REGISTRATION, "null"), (REGISTRATION, None), (REGISTRATION, ""), (REGISTRATION, "bad\nversion")])
def test_keys_and_versions_cannot_be_selected_arbitrarily(service, registration, version):
    with pytest.raises(ValueError):
        service.read_url(registration, version)


def test_matching_digest_does_not_make_invalid_container_a_valid_document(service):
    invalid = b"not-a-document"
    digest = hashlib.sha256(invalid).hexdigest()
    raw = BytesIO(invalid)
    with Stubber(service.client) as stub:
        stub.add_response("get_object", {**metadata(ContentLength=len(invalid), ChecksumSHA256=base64.b64encode(bytes.fromhex(digest)).decode()),
                                         "Body": StreamingBody(raw, len(invalid))},
                          {**PARAMS, "VersionId": "version-exact-1", "ChecksumMode": "ENABLED"})
        with pytest.raises(ObjectIntegrityError, match="container signature"):
            service.read_bytes(REGISTRATION, "version-exact-1", size=len(invalid), mime_type="application/pdf", sha256=digest)
    assert raw.closed


@pytest.mark.parametrize("changes", [{"size": MAX_BYTES + 1}, {"size": True}, {"size": 0},
                                     {"mime_type": "text/html"}, {"sha256": "not-a-digest"}, {"expires_in": 301}])
def test_invalid_registration_is_rejected_before_sdk_call(service, changes):
    with pytest.raises(ValueError):
        service.upload_url(REGISTRATION, **{**EXPECTED, **changes})


@pytest.mark.parametrize("bucket,prefix,kms", [("crm-private-test", "../", KMS),
                                             ("https://attacker.invalid", "originals/", KMS),
                                             ("crm-private-test", "originals/", KMS.replace("ap-southeast-1", "us-east-1"))])
def test_bad_storage_configuration_rejected(bucket, prefix, kms):
    with pytest.raises(CloudConfigurationError):
        S3PrivateObjects(bucket, prefix, kms, client=object())
