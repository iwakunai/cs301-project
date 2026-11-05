"""Cloud AUDIO registrations. Originals become runnable only after exact-byte acceptance."""
import os
import re
import time
from urllib.parse import quote

from botocore.exceptions import ClientError

from . import db, records, storage
from .core import authorize_client
from .errors import fail


def audio_store():
    from .aws.storage import S3PrivateObjects
    return S3PrivateObjects(os.environ["AWS_BUCKET_AUDIO"], "audio/", os.environ["AWS_KMS_KEY_ARN"])


def registration(c, actor, client_id, metadata, store=None):
    if os.getenv("TRANSCRIBE_INTAKE_ENABLED", "0") != "1":
        fail(503, "AUDIO_UNAVAILABLE", "Audio intake is temporarily unavailable. Keep your recording and try again later.")
    if not re.fullmatch(r"[a-f0-9]{64}", metadata.get("sha256") or ""):
        fail(422, "CHECKSUM_REQUIRED", "A SHA-256 checksum is required for this recording.")
    store = store or audio_store()
    result = storage.register_upload(c, actor, client_id, metadata, "AUDIO")
    evidence = records.load(c, "evidence", result["evidenceId"])
    evidence.update(sha256=metadata["sha256"], s3Key="audio/" + evidence["id"])
    records.save(c, "evidence", evidence, expected=evidence["version"])
    c.execute("UPDATE outbox SET status='HELD' WHERE job_id=?", (result["jobId"],))
    capability = store.upload_url(evidence["id"], size=metadata["fileSizeBytes"],
                                  mime_type=metadata["mimeType"].lower(), sha256=metadata["sha256"])
    result.update(directUploadUrl=capability["url"], requiredHeaders=capability["requiredHeaders"],
                  uploadMode="S3_PRESIGNED", completionUrl=f"/api/v1/uploads/{evidence['id']}/complete")
    return result


def _load(c, actor, evidence_id, *, registering=True):
    # Read client id first, then acquire locks in client -> upload -> evidence order.
    row = c.execute("SELECT client_id FROM uploads WHERE id=?", (evidence_id,)).fetchone()
    if not row:
        fail(404, "NOT_FOUND", "Upload registration not found.")
    authorize_client(c, actor, row["client_id"], write=True)
    staff = records.load(c, "user", actor["id"])
    if staff["status"] != "ACTIVE" or staff["role"] != "AGENT":
        fail(403, "STAFF_DISABLED", "This staff account can no longer accept or access recordings.")
    lock = " FOR UPDATE" if c.postgres else ""
    row = c.execute("SELECT * FROM uploads WHERE id=?" + lock, (evidence_id,)).fetchone()
    if row["kind"] != "AUDIO" or (registering and row["actor_id"] != actor["id"]):
        fail(403, "FORBIDDEN_OWNERSHIP", "This audio registration is not available to you.")
    c.execute("SELECT id FROM records WHERE kind='evidence' AND id=?" + lock, (evidence_id,)).fetchone()
    return dict(row), records.load(c, "evidence", evidence_id)


def _receipt(evidence):
    return {key: evidence[key] for key in ("id", "uploadStatus", "uploadedAt")}


def accepted_binding(row, evidence, store):
    """Validate server-owned binding, including channel handoff. Never parse a caller URL."""
    version = evidence.get("acceptedVersion")
    params = store._params(evidence["id"], version or "null")
    expected = f"s3://{store.bucket}/{params['Key']}?versionId={quote(version, safe='')}"
    # Channel handoff historically used an unescaped S3 version string.
    legacy = f"s3://{store.bucket}/{params['Key']}?versionId={version}"
    if (row.get("accepted_path") not in {expected, legacy} or row.get("digest") != evidence.get("sha256")
            or evidence.get("s3Key") != params["Key"] or evidence.get("uploadStatus") != "UPLOADED"):
        fail(409, "ORIGINAL_INTEGRITY", "Audio original binding is inconsistent.")
    return version


def complete(actor, evidence_id, version_id=None, *, store=None):
    store = store or audio_store()
    with db.tx() as c:
        row, evidence = _load(c, actor, evidence_id)
        if row["accepted_path"]:
            version = accepted_binding(row, evidence, store)
            if version_id is not None and version_id != version:
                fail(409, "UPLOAD_BOUND", "This registration already has a different accepted version.")
            return _receipt(evidence)
        if row["expires_at"] < int(time.time()):
            fail(403, "UPLOAD_EXPIRED", "Upload capability expired before acceptance.")
        expected_version = evidence["version"]
    # No database transaction is held across S3 calls or bounded byte verification.
    try:
        if version_id is None:
            version_id = store.current_version(evidence_id, mime_type=row["mime"])["versionId"]
        store.read_bytes(evidence_id, version_id, size=row["expected_size"], mime_type=row["mime"], sha256=evidence["sha256"])
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") in {"NoSuchKey", "NoSuchVersion", "404", "NotFound"}:
            fail(404, "ORIGINAL_UNAVAILABLE", "No uploaded original was found for this registration.")
        raise
    from .aws.storage import ObjectIntegrityError
    # Recheck all authorization/bindings after I/O, before making the job runnable.
    with db.tx() as c:
        fresh, current = _load(c, actor, evidence_id)
        if fresh["accepted_path"]:
            if accepted_binding(fresh, current, store) != version_id:
                fail(409, "UPLOAD_BOUND", "A different original was already accepted.")
            return _receipt(current)
        if fresh["expires_at"] < int(time.time()):
            fail(403, "UPLOAD_EXPIRED", "Upload capability expired before acceptance.")
        if current["version"] != expected_version or current.get("sha256") != evidence.get("sha256"):
            raise ObjectIntegrityError("Registration changed during original verification.")
        lock = " FOR UPDATE" if c.postgres else ""
        job = c.execute("SELECT status FROM jobs WHERE id=?" + lock, (fresh["job_id"],)).fetchone()
        if not job or job["status"] != "WAITING_UPLOAD":
            fail(409, "UPLOAD_STATE", "The upload job is no longer awaiting this recording.")
        stamp = records.now()
        path = f"s3://{store.bucket}/audio/{evidence_id}?versionId={quote(version_id, safe='')}"
        c.execute("UPDATE uploads SET accepted_path=?,digest=?,accepted_at=? WHERE id=?",
                  (path, current["sha256"], stamp, evidence_id))
        current.update(uploadStatus="UPLOADED", uploadedAt=stamp, acceptedVersion=version_id)
        records.save(c, "evidence", current, expected=expected_version)
        records.save(c, "source", {"id": evidence_id, "clientId": fresh["client_id"], "channel": "PHONE_AUDIO",
            "title": current["fileName"], "rawContent": "", "sourceMetadata": {"timestamp": stamp, "audioFileName": current["fileName"]},
            "transcriptionJobId": fresh["job_id"], "transcriptionStatus": "PENDING", "aiStatus": "NONE", "version": 1, "createdAt": stamp},
            client_id=fresh["client_id"])
        c.execute("UPDATE jobs SET status='PENDING',updated_at=? WHERE id=?", (stamp, fresh["job_id"]))
        c.execute("UPDATE outbox SET status='PENDING' WHERE job_id=? AND status='HELD'", (fresh["job_id"],))
        return _receipt(current)


def access(actor, evidence_id, *, store=None):
    store = store or audio_store()
    with db.tx() as c:
        row, evidence = _load(c, actor, evidence_id, registering=False)
        if not row["accepted_path"]:
            fail(404, "ORIGINAL_UNAVAILABLE", "No accepted recording is available yet.")
        version = accepted_binding(row, evidence, store)
    capability = store.audio_browser_url(evidence_id, version)
    return {"accessUrl": capability["url"], "expiresInSeconds": capability["expiresInSeconds"]}
