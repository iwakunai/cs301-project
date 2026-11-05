"""Authorized cloud DOCUMENT intake and version-bound original viewing."""
import os
import re
import time
from urllib.parse import quote

from botocore.exceptions import ClientError

from . import db, records, storage
from .core import authorize_client
from .errors import fail


def document_store():
    from .aws.storage import S3PrivateObjects
    return S3PrivateObjects(os.environ["AWS_BUCKET_EVIDENCE"], "originals/", os.environ["AWS_KMS_KEY_ARN"])


def registration(c, actor, client_id, metadata, store=None):
    if os.getenv("TEXTRACT_INTAKE_ENABLED", "0") != "1":
        fail(503, "DOCUMENT_UNAVAILABLE", "Document intake is temporarily unavailable. Keep your file and try again later.")
    if not re.fullmatch(r"[a-f0-9]{64}", metadata.get("sha256") or ""):
        fail(422, "CHECKSUM_REQUIRED", "A SHA-256 checksum is required for this document.")
    if metadata["mimeType"].lower() in {"image/png", "image/jpeg"} and metadata["fileSizeBytes"] > 10_000_000:
        fail(422, "SIZE_LIMIT", "Cloud PNG/JPEG documents must be within 10 MB; PDF/TIFF may be within 20 MiB.")
    store = store or document_store()
    result = storage.register_upload(c, actor, client_id, metadata, "DOCUMENT")
    ev = records.load(c, "evidence", result["evidenceId"])
    ev.update(sha256=metadata["sha256"], s3Key="originals/" + ev["id"])
    records.save(c, "evidence", ev, expected=ev["version"])
    c.execute("UPDATE outbox SET status='HELD' WHERE job_id=?", (result["jobId"],))
    capability = store.upload_url(ev["id"], size=metadata["fileSizeBytes"],
                                 mime_type=metadata["mimeType"].lower(), sha256=metadata["sha256"])
    result.update(directUploadUrl=capability["url"], requiredHeaders=capability["requiredHeaders"],
                  uploadMode="S3_PRESIGNED", completionUrl=f"/api/v1/uploads/{ev['id']}/complete")
    return result


def load(c, actor, evidence_id, *, registering=False):
    row = c.execute("SELECT client_id FROM uploads WHERE id=?", (evidence_id,)).fetchone()
    if not row:
        fail(404, "NOT_FOUND", "Upload registration not found.")
    authorize_client(c, actor, row["client_id"], write=True)
    staff = records.load(c, "user", actor["id"])
    if staff["status"] != "ACTIVE" or staff["role"] != "AGENT":
        fail(403, "STAFF_DISABLED", "An active owning Agent is required.")
    if registering:
        storage.ensure_document_review_open(c, row["client_id"])
    lock = " FOR UPDATE" if c.postgres else ""
    row = c.execute("SELECT * FROM uploads WHERE id=?" + lock, (evidence_id,)).fetchone()
    if row["kind"] != "DOCUMENT" or (registering and row["actor_id"] != actor["id"]):
        fail(403, "FORBIDDEN_OWNERSHIP", "This document registration is not available to you.")
    c.execute("SELECT id FROM records WHERE kind='evidence' AND id=?" + lock, (evidence_id,)).fetchone()
    return dict(row), records.load(c, "evidence", evidence_id)


def accepted_binding(row, ev, store):
    version = ev.get("acceptedVersion")
    params = store._params(ev["id"], version or "null")
    paths = {f"s3://{store.bucket}/{params['Key']}?versionId={quote(version, safe='')}",
             f"s3://{store.bucket}/{params['Key']}?versionId={version}"}
    if (row.get("accepted_path") not in paths or row.get("digest") != ev.get("sha256")
            or ev.get("s3Key") != params["Key"] or ev.get("uploadStatus") != "UPLOADED"):
        fail(409, "ORIGINAL_INTEGRITY", "Document original binding is inconsistent.")
    return version


def complete(actor, evidence_id, version_id=None, *, store=None):
    store = store or document_store()
    def receipt(ev):
        return {k: ev[k] for k in ("id", "uploadStatus", "uploadedAt")}
    with db.tx() as c:
        row, ev = load(c, actor, evidence_id, registering=True)
        if row["accepted_path"]:
            if version_id is not None and version_id != accepted_binding(row, ev, store):
                fail(409, "UPLOAD_BOUND", "A different version was already accepted.")
            accepted_binding(row, ev, store)
            return receipt(ev)
        if row["expires_at"] < int(time.time()):
            fail(403, "UPLOAD_EXPIRED", "Upload capability expired before acceptance.")
        expected_version = ev["version"]
    try:
        if version_id is None:
            version_id = store.current_version(evidence_id, mime_type=row["mime"])["versionId"]
        store.read_bytes(evidence_id, version_id, size=row["expected_size"], mime_type=row["mime"], sha256=ev["sha256"])
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") in {"NoSuchKey", "NoSuchVersion", "404", "NotFound"}:
            fail(404, "ORIGINAL_UNAVAILABLE", "No uploaded original was found for this registration.")
        raise
    with db.tx() as c:
        fresh, current = load(c, actor, evidence_id, registering=True)
        if fresh["accepted_path"]:
            if accepted_binding(fresh, current, store) != version_id:
                fail(409, "UPLOAD_BOUND", "A different original was already accepted.")
            return receipt(current)
        if fresh["expires_at"] < int(time.time()):
            fail(403, "UPLOAD_EXPIRED", "Upload capability expired before acceptance.")
        if current["version"] != expected_version or current.get("sha256") != ev.get("sha256"):
            fail(409, "UPLOAD_STATE", "Registration changed during original verification.")
        lock = " FOR UPDATE" if c.postgres else ""
        job = c.execute("SELECT status FROM jobs WHERE id=?" + lock, (fresh["job_id"],)).fetchone()
        if not job or job["status"] != "WAITING_UPLOAD":
            fail(409, "UPLOAD_STATE", "The job is no longer awaiting this document.")
        stamp = records.now()
        path = f"s3://{store.bucket}/originals/{evidence_id}?versionId={quote(version_id, safe='')}"
        c.execute("UPDATE uploads SET accepted_path=?,digest=?,accepted_at=? WHERE id=?",
                  (path, current["sha256"], stamp, evidence_id))
        current.update(uploadStatus="UPLOADED", uploadedAt=stamp, acceptedVersion=version_id)
        records.save(c, "evidence", current, expected=expected_version)
        c.execute("UPDATE jobs SET status='PENDING',updated_at=? WHERE id=?", (stamp, fresh["job_id"]))
        c.execute("UPDATE outbox SET status='PENDING' WHERE job_id=? AND status='HELD'", (fresh["job_id"],))
        return receipt(current)


def access(actor, evidence_id, *, store=None):
    store = store or document_store()
    with db.tx() as c:
        row, ev = load(c, actor, evidence_id)
        if not row["accepted_path"]:
            fail(404, "ORIGINAL_UNAVAILABLE", "No accepted document is available yet.")
        version = accepted_binding(row, ev, store)
    params = store._params(evidence_id, version)
    params.pop("ExpectedBucketOwner")  # A browser GET cannot supply signed owner headers.
    params.update(ResponseCacheControl="no-store", ResponseContentDisposition="inline", ResponseContentType=ev["mimeType"])
    return {"accessUrl": store.client.generate_presigned_url("get_object", Params=params, ExpiresIn=60, HttpMethod="GET"),
            "expiresInSeconds": 60}
