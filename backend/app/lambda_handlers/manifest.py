"""Manifest: the independent mock bank's export API (Flow C2), behind the IAM-only source HTTP API.

GET /exports/<day>             -> manifest: schemaVersion, version, sizeBytes, sha256, downloadUrl
GET /objects/<day>/<version>   -> the exact export bytes the manifest describes

Exports are built from one fixture object in B02 (source-s3), read at its exact current
version and digest (scripts/upload-source-fixture.py puts it there). Byte-identical to the
local source container for the same fixture and day (app/source_export.py).
No CRM SQL: this function gets no Aurora settings and its role has no rds-data permission.
"""
import json
import os
import re
from datetime import date, datetime, timedelta, timezone

from . import bootstrap

log = bootstrap("source")

from app.source_export import FIXTURE_ID, FIXTURE_PREFIX  # noqa: E402  (after the runtime guard)
PROVIDER = "SYNTHETIC_S3_SOURCE"
SINGAPORE = timezone(timedelta(hours=8))
_DAY = r"(\d{4}-\d{2}-\d{2})"
_cache = {}


def fixture_store():
    from app.aws.storage import S3PrivateObjects
    return S3PrivateObjects(os.getenv("AWS_BUCKET_SOURCE_S3", ""), FIXTURE_PREFIX, os.getenv("AWS_KMS_KEY_ARN", ""))


def load_fixture(store):
    """The fixture at its current exact version; parsed once per version per environment."""
    from app import source_export
    current = store.current_version(FIXTURE_ID)
    if _cache.get("versionId") != current["versionId"]:
        data = store.read_bytes(FIXTURE_ID, current["versionId"], size=current["size"],
                                mime_type="application/json", sha256=current["sha256"])
        _cache.clear()
        _cache.update(versionId=current["versionId"], fixture=source_export.check_fixture(json.loads(data)))
    return _cache["fixture"]


def response(status, body, content_type="application/json"):
    return {"statusCode": status, "headers": {"content-type": content_type, "cache-control": "no-store"},
            "body": body if isinstance(body, str) else json.dumps(body, sort_keys=True), "isBase64Encoded": False}


def export_day(text, today=None):
    day = date.fromisoformat(text)
    if day > (today or datetime.now(SINGAPORE).date()):
        raise ValueError("No export exists for a future day.")
    return day


def handle(event, store_factory=fixture_store, today=None):
    from app import source_export
    if not isinstance(event, dict) or event.get("version") != "2.0" or not isinstance(event.get("requestContext"), dict):
        raise ValueError("Expected an API Gateway HTTP API (payload 2.0) request.")
    context = event["requestContext"]
    http = context.get("http") or {}
    # The route requires AWS_IAM; a request without a verified IAM caller is not from that route.
    if not isinstance((context.get("authorizer") or {}).get("iam"), dict):
        return response(403, {"code": "FORBIDDEN", "message": "Signed requests only."})
    if http.get("method") != "GET":
        return response(405, {"code": "METHOD_NOT_ALLOWED", "message": "GET only."})
    path, domain = http.get("path", ""), context.get("domainName", "")
    if not re.fullmatch(r"[a-z0-9]{10}\.execute-api\.ap-southeast-1\.amazonaws\.com", domain or ""):
        return response(400, {"code": "BAD_REQUEST", "message": "Unexpected source host."})
    manifest_match = re.fullmatch(rf"/exports/{_DAY}", path)
    object_match = re.fullmatch(rf"/objects/{_DAY}/{_DAY}", path)
    try:
        if manifest_match:
            day = export_day(manifest_match.group(1), today)
        elif object_match and object_match.group(1) == object_match.group(2):
            day = export_day(object_match.group(1), today)
        else:
            return response(404, {"code": "NOT_FOUND", "message": "No such export."})
    except ValueError:
        return response(404, {"code": "NOT_FOUND", "message": "No such export."})
    data = source_export.export_bytes(load_fixture(store_factory()), day)
    if len(data) > source_export.MAX_EXPORT_BYTES:
        return response(500, {"code": "EXPORT_TOO_LARGE", "message": "Export exceeds the source bound."})
    if manifest_match:
        return response(200, source_export.manifest(data, day, f"https://{domain}", PROVIDER))
    # sort_keys JSON with ensure_ascii is pure ASCII, so the text body is the exact hashed bytes.
    return response(200, data.decode("ascii"))


def handler(event, context):
    return handle(event)
