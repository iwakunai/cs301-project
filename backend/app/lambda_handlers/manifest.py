"""Manifest: the independent mock bank's export API (Flow C2), behind the IAM-only source HTTP API.

GET /exports/<day>             -> manifest: schemaVersion, version, sizeBytes, sha256, downloadUrl
GET /objects/<day>/<version>   -> the exact export bytes the manifest describes

Exports are built from the day's object in B02 (source-s3), exports/<YYYY-MM-DD>, read at its exact
current version and digest (scripts/upload-source-fixture.py --day puts it there). A day with no object
exports no transactions. For the same fixture content and day the bytes equal the local source
container's (app/source_export.py).
No CRM SQL: this function gets no Aurora settings and its role has no rds-data permission.
"""
import json
import os
import re
from datetime import date, datetime, timedelta, timezone

from . import bootstrap

log = bootstrap("source")

from app.source_export import EXPORT_PREFIX  # noqa: E402  (after the runtime guard)
PROVIDER = "SYNTHETIC_S3_SOURCE"
SINGAPORE = timezone(timedelta(hours=8))
_DAY = r"(\d{4}-\d{2}-\d{2})"
_cache = {}


def fixture_store():
    from app.aws.storage import ExportObjects
    return ExportObjects(os.getenv("AWS_BUCKET_SOURCE_S3", ""), EXPORT_PREFIX, os.getenv("AWS_KMS_KEY_ARN", ""))


def load_export(store, day):
    """The day's stored export at its current exact version, and the object it came from.

    No object for the day means nothing was exported: an empty export. Parsed once per version per environment.
    """
    from app import source_export
    current = store.current_version_if_present(day)
    if current is None:
        return source_export.EMPTY_FIXTURE, {"sourceObject": None, "sourceObjectVersionId": None}
    cached = _cache.get(day)
    if not cached or cached["versionId"] != current["versionId"]:
        data = store.read_bytes(day, current["versionId"], size=current["size"],
                                mime_type="application/json", sha256=current["sha256"])
        if len(_cache) >= 31:
            _cache.clear()
        cached = _cache[day] = {"versionId": current["versionId"], "fixture": source_export.check_fixture(json.loads(data))}
    return cached["fixture"], {"sourceObject": EXPORT_PREFIX + day, "sourceObjectVersionId": current["versionId"]}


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
    fixture, source = load_export(store_factory(), str(day))
    data = source_export.export_bytes(fixture, day)
    if len(data) > source_export.MAX_EXPORT_BYTES:
        return response(500, {"code": "EXPORT_TOO_LARGE", "message": "Export exceeds the source bound."})
    if manifest_match:
        return response(200, source_export.manifest(data, day, f"https://{domain}", PROVIDER, source))
    # sort_keys JSON with ensure_ascii is pure ASCII, so the text body is the exact hashed bytes.
    return response(200, data.decode("ascii"))


def handler(event, context):
    return handle(event)
