"""Private, KMS-encrypted, single-PUT S3 objects bound to server registration UUIDs.

These low-level operations do not authorize callers, accept database registrations
or enqueue jobs. Those transactions/current-owner checks must be wired explicitly.
Presigned URLs are bearer capabilities, not inherently single-use. Conditional
create plus exact accepted VersionId binding protects the domain's original.
"""
import base64
import hashlib
import hmac
import os
import re
from datetime import date, datetime, timezone
from uuid import UUID

from botocore.exceptions import ClientError

from .common import CloudConfigurationError, make_client, require_sg_arn

MAX_BYTES = 20 * 1024 * 1024
UPLOAD_TYPES = frozenset({"application/pdf", "image/tiff", "image/jpeg", "image/png",
                          "audio/wav", "audio/x-wav", "audio/mpeg", "audio/mp4", "audio/ogg",
                          "audio/flac", "audio/webm"})


class ObjectIntegrityError(ValueError):
    """An object cannot be accepted as the registered exact original."""


def _matches_type(mime_type, data):
    """Basic container signature, not authenticity/malware validation."""
    if mime_type == "application/pdf":
        return data.startswith(b"%PDF-")
    if mime_type == "image/png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if mime_type == "image/jpeg":
        return data.startswith(b"\xff\xd8\xff")
    if mime_type == "image/tiff":
        return data[:4] in (b"II*\x00", b"MM\x00*")
    if mime_type in {"audio/wav", "audio/x-wav"}:
        return data[:4] == b"RIFF" and data[8:12] == b"WAVE"
    if mime_type == "audio/mpeg":
        return data.startswith(b"ID3") or (len(data) > 1 and data[0] == 255 and data[1] & 224 == 224)
    if mime_type == "audio/mp4":
        return data[4:8] == b"ftyp"
    magic = {"audio/ogg": b"OggS", "audio/flac": b"fLaC", "audio/webm": b"\x1aE\xdf\xa3"}
    return mime_type == "application/json" or (mime_type in magic and data.startswith(magic[mime_type]))


class S3PrivateObjects:
    def __init__(self, bucket, prefix, kms_key_arn, *, client=None):
        if not isinstance(bucket, str) or not re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", bucket) or ".." in bucket or re.fullmatch(r"\d+\.\d+\.\d+\.\d+", bucket):
            raise CloudConfigurationError("Configure a private general-purpose S3 bucket name.")
        if not isinstance(prefix, str) or not re.fullmatch(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*/", prefix):
            raise CloudConfigurationError("Configure a fixed server-owned S3 prefix ending in '/'.")
        self.bucket, self.prefix = bucket, prefix
        self.kms_key_arn = require_sg_arn(kms_key_arn, "kms", "key/")
        self.account_id = self.kms_key_arn.split(":")[4]
        self.client = client if client is not None else make_client("s3")

    @classmethod
    def from_env(cls):
        return cls(os.getenv("AWS_PRIVATE_BUCKET", ""), os.getenv("AWS_PRIVATE_PREFIX", "originals/"),
                   os.getenv("AWS_PRIVATE_KMS_KEY_ARN", ""))

    def _params(self, registration_id, version_id=None):
        try:
            canonical = str(UUID(registration_id))
        except (ValueError, TypeError, AttributeError):
            raise ValueError("A server-created registration UUID is required.") from None
        if canonical != registration_id:
            raise ValueError("A canonical registration UUID is required.")
        params = {"Bucket": self.bucket, "Key": self.prefix + canonical,
                  "ExpectedBucketOwner": self.account_id}
        if version_id is not None:
            if not isinstance(version_id, str) or not 1 <= len(version_id) <= 1024 or version_id == "null" or any(ord(c) < 32 for c in version_id):
                raise ValueError("An exact version from an enabled-versioning bucket is required.")
            params["VersionId"] = version_id
        return params

    @staticmethod
    def _expected(size, mime_type, sha256, *, audit=False):
        if type(size) is not int or not 0 < size <= MAX_BYTES:
            raise ValueError("Object size must be between 1 byte and 20 MiB.")
        if mime_type not in (UPLOAD_TYPES | {"application/json"} if audit else UPLOAD_TYPES):
            raise ValueError("Unsupported object content type.")
        if not isinstance(sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", sha256):
            raise ValueError("A registered lowercase SHA-256 digest is required.")
        return base64.b64encode(bytes.fromhex(sha256)).decode("ascii")

    @staticmethod
    def _expiry(expires_in):
        if type(expires_in) is not int or not 1 <= expires_in <= 300:
            raise ValueError("Private capabilities expire within 300 seconds.")
        return expires_in

    def upload_url(self, registration_id, *, size, mime_type, sha256, expires_in=300):
        """Caller first saves an authorized registration with these exact expectations."""
        checksum = self._expected(size, mime_type, sha256)
        params = {**self._params(registration_id), "ContentType": mime_type, "ContentLength": size,
                  "ChecksumSHA256": checksum, "ServerSideEncryption": "aws:kms",
                  "SSEKMSKeyId": self.kms_key_arn, "IfNoneMatch": "*"}
        url = self.client.generate_presigned_url("put_object", Params=params,
                                                ExpiresIn=self._expiry(expires_in), HttpMethod="PUT")
        return {"key": params["Key"], "url": url, "expiresInSeconds": expires_in,
                "expectedSize": size,
                "requiredHeaders": {"Content-Type": mime_type, "x-amz-checksum-sha256": checksum,
                                    "x-amz-server-side-encryption": "aws:kms",
                                    "x-amz-server-side-encryption-aws-kms-key-id": self.kms_key_arn,
                                    "x-amz-expected-bucket-owner": self.account_id, "If-None-Match": "*"}}

    def _verify(self, result, *, size, mime_type, sha256, version_id=None):
        checksum = self._expected(size, mime_type, sha256, audit=True)
        actual_version = result.get("VersionId")
        # Reject disabled/suspended versioning; never accept a mutable 'null' version.
        self._params("00000000-0000-0000-0000-000000000000", actual_version or "null")
        if (version_id is not None and actual_version != version_id) or result.get("ContentLength") != size or result.get("ContentType") != mime_type:
            raise ObjectIntegrityError("Object version, size or content type differs from registration.")
        if not hmac.compare_digest(result.get("ChecksumSHA256", ""), checksum):
            raise ObjectIntegrityError("Object checksum differs from registration.")
        if result.get("ServerSideEncryption") != "aws:kms" or result.get("SSEKMSKeyId") != self.kms_key_arn:
            raise ObjectIntegrityError("Object encryption differs from configured private storage.")
        return {"versionId": actual_version, "sha256": sha256, "size": size, "mimeType": mime_type}

    def inspect_uploaded(self, registration_id, version_id, *, size, mime_type, sha256):
        """Metadata check only; read_bytes validates type before domain acceptance."""
        self._expected(size, mime_type, sha256)
        result = self.client.head_object(**self._params(registration_id, version_id or "null"), ChecksumMode="ENABLED")
        return self._verify(result, size=size, mime_type=mime_type, sha256=sha256, version_id=version_id)

    def current_version(self, registration_id, *, mime_type="application/json"):
        """Exact current version of an operator-uploaded object (for example the source fixture).

        Returns what read_bytes needs. Requires versioning, SSE-KMS under the configured key and
        a stored SHA-256 checksum, so later reads are bound to this exact version and digest.
        """
        result = self.client.head_object(**self._params(registration_id), ChecksumMode="ENABLED")
        stored = result.get("ChecksumSHA256", "")
        try:
            sha256 = base64.b64decode(stored, validate=True).hex()
        except (ValueError, TypeError):
            raise ObjectIntegrityError("Object has no stored SHA-256 checksum.") from None
        if len(sha256) != 64:
            raise ObjectIntegrityError("Object has no stored SHA-256 checksum.")
        return self._verify(result, size=result.get("ContentLength"), mime_type=mime_type, sha256=sha256)

    def read_url(self, registration_id, version_id, *, expires_in=60):
        """Call only after current staff/owner + accepted-version authorization."""
        params = {**self._params(registration_id, version_id or "null"), "ResponseCacheControl": "no-store",
                  "ResponseContentDisposition": "attachment"}
        return {"url": self.client.generate_presigned_url("get_object", Params=params,
                                                          ExpiresIn=self._expiry(expires_in), HttpMethod="GET"),
                "expiresInSeconds": expires_in, "requiredHeaders": {"x-amz-expected-bucket-owner": self.account_id}}

    def audio_browser_url(self, registration_id, version_id):
        """Owner-authorized AUDIO only. Browser GET cannot supply signed owner headers."""
        if self.prefix != "audio/":
            raise ValueError("Browser audio access requires the fixed audio prefix.")
        params = self._params(registration_id, version_id or "null")
        params.pop("ExpectedBucketOwner")
        params.update(ResponseCacheControl="no-store", ResponseContentDisposition="inline")
        return {"url": self.client.generate_presigned_url("get_object", Params=params, ExpiresIn=60, HttpMethod="GET"),
                "expiresInSeconds": 60}

    def read_bytes(self, registration_id, version_id, *, size, mime_type, sha256):
        """Bounded provider-side retrieval; verifies metadata and actual bytes before use."""
        self._expected(size, mime_type, sha256, audit=True)
        result = self.client.get_object(**self._params(registration_id, version_id or "null"), ChecksumMode="ENABLED")
        body = result["Body"]
        try:
            self._verify(result, size=size, mime_type=mime_type, sha256=sha256, version_id=version_id)
            data = bytearray()
            while len(data) <= size:
                part = body.read(min(65536, size + 1 - len(data)))
                if not part:
                    break
                data.extend(part)
            if len(data) != size or not hmac.compare_digest(hashlib.sha256(data).hexdigest(), sha256):
                raise ObjectIntegrityError("Original bytes failed bounded integrity verification.")
            if not _matches_type(mime_type, data):
                raise ObjectIntegrityError("Original container signature differs from its declared format.")
            return bytes(data)
        finally:
            body.close()

    def write_once(self, registration_id, data, *, mime_type="application/json", retention_until=None):
        """Stable audit/object create; duplicate acknowledgement verified against S3.

        GOVERNANCE retention is used only when explicitly supplied by policy. This
        never bypasses retention and does not create a default retention duration.
        """
        if not isinstance(data, bytes):
            raise ValueError("Protected object input must be bounded bytes.")
        digest = hashlib.sha256(data).hexdigest()
        checksum = self._expected(len(data), mime_type, digest, audit=True)
        retention = {}
        if retention_until is not None:
            if not isinstance(retention_until, datetime) or retention_until.tzinfo is None or retention_until <= datetime.now(timezone.utc):
                raise ValueError("Explicit retention must be a future timezone-aware timestamp.")
            retention = {"ObjectLockMode": "GOVERNANCE", "ObjectLockRetainUntilDate": retention_until}
        params = {**self._params(registration_id), "Body": data, "ContentLength": len(data),
                  "ContentType": mime_type, "ChecksumSHA256": checksum, "IfNoneMatch": "*",
                  "ServerSideEncryption": "aws:kms", "SSEKMSKeyId": self.kms_key_arn, **retention}
        try:
            result = self.client.put_object(**params)
            version = result.get("VersionId")
            self._params(registration_id, version or "null")
        except ClientError as error:
            if error.response.get("ResponseMetadata", {}).get("HTTPStatusCode") != 412:
                raise
            # Conditional create already exists: compare trusted bytes/checksum,
            # then preserve that exact immutable version rather than overwrite.
            result = self.client.head_object(**self._params(registration_id), ChecksumMode="ENABLED")
            receipt = self._verify(result, size=len(data), mime_type=mime_type, sha256=digest)
            version = receipt["versionId"]
            if retention and (result.get("ObjectLockMode") != "GOVERNANCE" or result.get("ObjectLockRetainUntilDate", datetime.min.replace(tzinfo=timezone.utc)) < retention_until):
                raise ObjectIntegrityError("Existing object does not meet requested retention.")
        return {"key": self._params(registration_id)["Key"], "versionId": version,
                "sha256": digest, "size": len(data), "mimeType": mime_type}


class ExportObjects(S3PrivateObjects):
    """Operator-placed source exports named by export day (YYYY-MM-DD). Other key contracts stay UUID-only.

    Exact version, SSE-KMS, stored SHA-256 and bounded reads are inherited unchanged.
    """
    def _params(self, key, version_id=None):
        if not isinstance(key, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", key):
            return super()._params(key, version_id)
        date.fromisoformat(key)
        params = super()._params("00000000-0000-0000-0000-000000000000", version_id)
        params["Key"] = self.prefix + key
        return params

    def put_version(self, day, data, *, mime_type="application/json"):
        """Deliberate re-export of a day: a new version of its object. The previous version stays in the bucket."""
        if not isinstance(data, bytes):
            raise ValueError("Protected object input must be bounded bytes.")
        digest = hashlib.sha256(data).hexdigest()
        checksum = self._expected(len(data), mime_type, digest, audit=True)
        result = self.client.put_object(**self._params(day), Body=data, ContentLength=len(data),
                                        ContentType=mime_type, ChecksumSHA256=checksum,
                                        ServerSideEncryption="aws:kms", SSEKMSKeyId=self.kms_key_arn)
        version = result.get("VersionId")
        self._params(day, version or "null")  # rejects a bucket without versioning
        return {"key": self._params(day)["Key"], "versionId": version,
                "sha256": digest, "size": len(data), "mimeType": mime_type}

    def current_version_if_present(self, day):
        """The day's current exact version, or None when no export was placed for it."""
        try:
            return self.current_version(day)
        except ClientError as error:
            if error.response.get("ResponseMetadata", {}).get("HTTPStatusCode") != 404:
                raise
            return None


class ProcessingAudio(S3PrivateObjects):
    """Conditional normalized WAVs. Other private-object key contracts stay UUID-only."""
    def _params(self, key, version_id=None):
        if not isinstance(key, str) or not re.fullmatch(r"processing/[a-f0-9]{64}/[a-f0-9-]{36}\.wav", key):
            raise ValueError("A server-created processing key is required.")
        UUID(key.rsplit("/", 1)[1][:-4])
        params = super()._params("00000000-0000-0000-0000-000000000000", version_id)
        params["Key"] = key
        return params

    def _verify(self, result, **expected):
        # Parent metadata verification calls _params with its UUID sentinel.
        version = result.get("VersionId")
        S3PrivateObjects._params(self, "00000000-0000-0000-0000-000000000000", version or "null")
        checksum = self._expected(expected["size"], expected["mime_type"], expected["sha256"], audit=True)
        if (expected.get("version_id") is not None and expected["version_id"] != version
                or result.get("ContentLength") != expected["size"] or result.get("ContentType") != expected["mime_type"]
                or not hmac.compare_digest(result.get("ChecksumSHA256", ""), checksum)
                or result.get("ServerSideEncryption") != "aws:kms" or result.get("SSEKMSKeyId") != self.kms_key_arn):
            raise ObjectIntegrityError("Processing object differs from the immutable normalized input.")
        return {"versionId": version, "sha256": expected["sha256"], "size": expected["size"], "mimeType": expected["mime_type"]}


class RawMailObjects:
    """B05 reader for messages SES wrote under a fixed prefix (diagram F4.1).

    SES chooses the key, so this is not a registration-UUID store: it reads one exact version,
    owned by this account, bounded in size. Bucket default SSE-KMS encrypts the object
    (the receipt rule leaves KmsKeyArn unset); reading needs only kms:Decrypt.
    """

    def __init__(self, bucket, prefix, kms_key_arn, *, client=None):
        store = S3PrivateObjects(bucket, prefix, kms_key_arn, client=client if client is not None else object())
        self.bucket, self.prefix, self.account_id = store.bucket, store.prefix, store.account_id
        self.client = client if client is not None else make_client("s3")

    def read(self, key, version_id, *, max_bytes):
        if (not isinstance(key, str) or not key.startswith(self.prefix) or len(key) <= len(self.prefix)
                or len(key) > 1024 or any(ord(c) < 32 for c in key) or ".." in key):
            raise ObjectIntegrityError("Message key is outside the receipt prefix.")
        if not isinstance(version_id, str) or not 1 <= len(version_id) <= 1024 or version_id == "null" or any(ord(c) < 32 for c in version_id):
            raise ObjectIntegrityError("An exact message version is required.")
        result = self.client.get_object(Bucket=self.bucket, Key=key, VersionId=version_id, ExpectedBucketOwner=self.account_id)
        body = result["Body"]
        try:
            size = result.get("ContentLength")
            if type(size) is not int or not 0 < size <= max_bytes:
                raise ObjectIntegrityError("Message size is outside its bound.")
            if result.get("VersionId") not in (None, version_id):
                raise ObjectIntegrityError("S3 returned a different message version.")
            data = bytearray()
            while len(data) <= size:
                part = body.read(min(65536, size + 1 - len(data)))
                if not part:
                    break
                data.extend(part)
            if len(data) != size:
                raise ObjectIntegrityError("Message bytes differ from their stated size.")
            return bytes(data)
        finally:
            body.close()
