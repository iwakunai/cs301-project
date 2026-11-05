"""Short transactions and generation fences for asynchronous AUDIO work.

All writers take the project advisory lock before domain/provider row locks.
The admission lock counts outstanding jobs, not concurrent Lambda invocations.
No network/decoder work is performed here.
"""
import json
import os
import time

from . import db, jobs, records

ACTIVE = ("PREPARING", "STARTING", "START_UNKNOWN", "WAITING_PROVIDER", "COLLECTING")
TERMINAL = ("COMPLETED", "FAILED", "SUPPRESSED")
LEASE = 150
SAFE_ERROR = "Audio processing could not complete. Review the recording or use a manual note."


class ClaimHeld(RuntimeError):
    pass


def _lock(c, job_id):
    if c.postgres:
        c.execute("SELECT pg_advisory_xact_lock(3010401)")
    job = jobs.get(c, job_id)
    if job["kind"] != "AUDIO":
        raise ValueError("Expected an AUDIO job.")
    lock = " FOR UPDATE" if c.postgres else ""
    c.execute("SELECT id FROM records WHERE kind='client' AND id=?" + lock, (job["client_id"],)).fetchone()
    upload = c.execute("SELECT * FROM uploads WHERE id=?" + lock, (job["payload"]["evidenceId"],)).fetchone()
    for kind in ("evidence", "source"):
        c.execute("SELECT id FROM records WHERE kind=? AND id=?" + lock, (kind, job["payload"]["evidenceId"])).fetchone()
    c.execute("SELECT id FROM jobs WHERE id=?" + lock, (job_id,)).fetchone()
    row = c.execute("SELECT * FROM audio_provider_jobs WHERE job_id=?" + lock, (job_id,)).fetchone()
    return jobs.get(c, job_id), dict(upload) if upload else None, dict(row) if row else None


def _snapshot(c, job, upload, binding=None):
    """Current owner, versions and exact accepted original must all still agree."""
    from .audio_cloud import accepted_binding
    client = records.load(c, "client", job["client_id"])
    owner = records.load(c, "user", client["assignedAgentId"])
    evidence = records.load(c, "evidence", job["payload"]["evidenceId"])
    source = records.load(c, "source", evidence["id"])
    if (not upload or upload["kind"] != "AUDIO" or upload["client_id"] != job["client_id"]
            or client["status"] == "DELETED" or owner["status"] != "ACTIVE" or owner["role"] != "AGENT"
            or owner["id"] != job["payload"].get("actorId") or owner["id"] != job["payload"].get("ownerId")
            or upload["actor_id"] != owner["id"] or evidence["clientId"] != client["id"]
            or evidence.get("jobId") != job["id"] or evidence.get("kind") != "AUDIO"
            or source["clientId"] != client["id"] or source.get("transcriptionJobId") != job["id"]
            or source.get("transcriptionStatus") != "PENDING" or source.get("aiStatus") != "NONE"):
        raise ValueError("Stale audio owner or source.")
    # Validation only: do not instantiate SDK clients in a transaction.
    from .aws.storage import S3PrivateObjects
    store = S3PrivateObjects(os.environ["AWS_BUCKET_AUDIO"], "audio/", os.environ["AWS_KMS_KEY_ARN"], client=object())
    version = accepted_binding(upload, evidence, store)
    if (not isinstance(evidence.get("sha256"), str) or upload["digest"] != evidence["sha256"]
            or evidence.get("fileSizeBytes") != upload["expected_size"] or evidence.get("mimeType") != upload["mime"]):
        raise ValueError("Original registration differs from accepted evidence.")
    if binding and (binding["owner_id"] != owner["id"] or binding["source_version"] != source["version"]
            or binding["evidence_version"] != evidence["version"] or binding["original_version"] != version
            or binding["original_sha256"] != upload["digest"] or binding["original_bucket"] != store.bucket
            or binding["original_key"] != evidence["s3Key"]):
        raise ValueError("Stale audio binding.")
    return evidence, source, owner, store


def _valid(c, job, upload, row):
    try:
        _snapshot(c, job, upload, row)
        return not row["enrollment_suppressed"]
    except (ValueError, KeyError):
        return False
    except Exception as error:
        # Domain HTTP errors are stale/missing records; infrastructure errors must retry.
        from fastapi import HTTPException
        if isinstance(error, HTTPException):
            return False
        raise


def _public_failed(c, job_id):
    changed = c.execute("UPDATE jobs SET status='FAILED',error=?,lease_until=NULL,updated_at=? WHERE id=? AND status NOT IN ('COMPLETED','FAILED')",
                        (SAFE_ERROR, records.now(), job_id))
    if changed.rowcount:
        _outcome(c, job_id, "FAILED")


def _outcome(c, job_id, state):
    """Small retained SERVICE revision repairs audit even when source enrollment is suppressed."""
    job = jobs.get(c, job_id)
    prior = c.execute("SELECT data FROM records WHERE kind='audioOutcome' AND id=?", (job_id,)).fetchone()
    if prior and json.loads(prior["data"])["state"] == state:
        return
    context = records.request_context.get()
    token = None
    if not context or not context.get("actor"):
        token = records.request_context.set({"actor": {"id": "audio-worker", "name": "Audio worker", "role": "SERVICE"}, "revisions": []})
    try:
        records.save(c, "audioOutcome", {"id": job_id, "clientId": job["client_id"], "state": state, "provider": "AWS_TRANSCRIBE"},
                     client_id=job["client_id"])
    finally:
        if token is not None:
            records.request_context.reset(token)


def claim(job_id, *, result=False, now=None):
    now = int(time.time()) if now is None else now
    with db.tx() as c:
        job, upload, row = _lock(c, job_id)
        if row and row["state"] in TERMINAL:
            return None
        if not row:
            if result:
                return None
            if job["status"] != "PENDING":
                if job["status"] in {"FAILED", "COMPLETED"}:
                    return None
                raise ClaimHeld("Original not accepted yet.")
            try:
                evidence, source, owner, store = _snapshot(c, job, upload)
            except Exception as error:
                from fastapi import HTTPException
                if not isinstance(error, (ValueError, KeyError, HTTPException)):
                    raise
                _public_failed(c, job_id)
                return None
            maximum = int(os.getenv("TRANSCRIBE_MAX_INFLIGHT", "2"))
            if not 1 <= maximum <= 2:
                raise ValueError("Transcribe admission must be one or two jobs.")
            count = c.execute("SELECT COUNT(*) AS n FROM audio_provider_jobs WHERE state IN (?,?,?,?,?)", ACTIVE).fetchone()["n"]
            if count >= maximum:
                raise ClaimHeld("Transcribe admission is full.")
            language = os.getenv("TRANSCRIBE_LANGUAGE_CODE", "en-GB")
            if language not in {"en-GB", "en-US"}:
                raise ValueError("Unsupported audio language.")
            c.execute("INSERT INTO audio_provider_jobs(job_id,evidence_id,client_id,owner_id,source_version,evidence_version,"
                "original_bucket,original_key,original_version,original_sha256,original_size,original_mime,language_code,"
                "state,next_check_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'PREPARING',?,?,?)",
                (job_id, evidence["id"], job["client_id"], owner["id"], source["version"], evidence["version"],
                 store.bucket, evidence["s3Key"], evidence["acceptedVersion"], upload["digest"], upload["expected_size"], upload["mime"],
                 language, now, now, now))
            row = dict(c.execute("SELECT * FROM audio_provider_jobs WHERE job_id=?", (job_id,)).fetchone())
        if row["lease_until"] is not None and row["lease_until"] > now:
            raise ClaimHeld("Audio processing lease is held.")
        if result and not row["request_json"]:
            return None
        valid = _valid(c, job, upload, row)
        if not valid:
            row["enrollment_suppressed"] = 1
            _public_failed(c, job_id)
            if not row["request_json"]:  # Proven never started: no committed provider request.
                c.execute("UPDATE audio_provider_jobs SET state='SUPPRESSED',enrollment_suppressed=1,lease_until=NULL,updated_at=? WHERE job_id=?",
                          (now, job_id))
                return None
        updated = c.execute("UPDATE audio_provider_jobs SET generation=generation+1,attempts=attempts+1,lease_until=?,"
            "enrollment_suppressed=?,updated_at=? WHERE job_id=? AND generation=? AND state=?",
            (now + LEASE, row["enrollment_suppressed"], now, job_id, row["generation"], row["state"]))
        if not updated.rowcount:
            raise ClaimHeld("Audio generation changed.")
        if valid:
            c.execute("UPDATE jobs SET status='RUNNING',lease_until=NULL,updated_at=? WHERE id=?", (records.now(), job_id))
        return dict(c.execute("SELECT * FROM audio_provider_jobs WHERE job_id=?", (job_id,)).fetchone())


def update(row, state, **fields):
    allowed = {"processing_key", "processing_version", "processing_sha256", "duration_seconds", "provider_job_name",
               "output_bucket", "output_key", "output_version", "request_json", "lease_until", "next_check_at", "last_error_code"}
    if state not in ACTIVE + TERMINAL or set(fields) - allowed:
        raise ValueError("Invalid private audio transition.")
    with db.tx() as c:
        job, upload, current = _lock(c, row["job_id"])
        _fence(row, current)
        if not _valid(c, job, upload, current):
            c.execute("UPDATE audio_provider_jobs SET enrollment_suppressed=1 WHERE job_id=?", (row["job_id"],))
            _public_failed(c, row["job_id"])
            # A request may already be in flight; never free its slot based on staleness.
            if not current["request_json"]:
                state, fields = "SUPPRESSED", {"lease_until": None}
        assignments = ",".join(name + "=?" for name in fields)
        c.execute("UPDATE audio_provider_jobs SET state=?,updated_at=?" + ("," + assignments if assignments else "")
                  + " WHERE job_id=? AND generation=?", (state, int(time.time()), *fields.values(), row["job_id"], row["generation"]))
        return dict(c.execute("SELECT * FROM audio_provider_jobs WHERE job_id=?", (row["job_id"],)).fetchone())


def _fence(row, current):
    if not current or current["generation"] != row["generation"] or current["state"] in TERMINAL:
        raise ClaimHeld("Audio generation was replaced or completed.")


def finish(row, prepared=None, *, error=None, provider_terminal=True):
    with db.tx() as c:
        job, upload, current = _lock(c, row["job_id"])
        _fence(row, current)
        valid = _valid(c, job, upload, current)
        if not provider_terminal:
            raise ValueError("Outstanding provider work cannot release admission.")
        if not valid:
            _public_failed(c, job["id"])
            state = "SUPPRESSED"
        elif error:
            source = records.load(c, "source", row["evidence_id"])
            source.update(transcriptionStatus="FAILED", transcriptionError=SAFE_ERROR)
            records.save(c, "source", source, expected=current["source_version"])
            _public_failed(c, job["id"])
            state = "FAILED"
        else:
            source = records.load(c, "source", row["evidence_id"])
            source.update(prepared, durationSeconds=current["duration_seconds"], transcriptionStatus="COMPLETED",
                          sourceVersion=current["original_version"])
            # Data API has a 64 KiB row limit. Preserve complete text or fail visibly.
            if len(json.dumps(source, sort_keys=True).encode()) > 48 * 1024:
                source["transcriptSegments"] = []
                source["notice"] += " Timed segments omitted to fit safe record size."
            if len(json.dumps(source, sort_keys=True).encode()) > 48 * 1024:
                raise ValueError("Transcript record exceeds safe storage bound.")
            records.save(c, "source", source, expected=current["source_version"])
            receipt = json.dumps({"sourceId": source["id"], "provider": "AWS_TRANSCRIBE", "model": "AWS_TRANSCRIBE"})
            c.execute("INSERT INTO execution_results(id,result) VALUES(?,?) ON CONFLICT DO NOTHING", (job["id"], receipt))
            c.execute("UPDATE jobs SET status='COMPLETED',result=?,error=NULL,lease_until=NULL,updated_at=? WHERE id=?",
                      (receipt, records.now(), job["id"]))
            state = "COMPLETED"
        c.execute("UPDATE audio_provider_jobs SET state=?,enrollment_suppressed=?,lease_until=NULL,last_error_code=?,updated_at=? "
                  "WHERE job_id=? AND generation=?", (state, int(not valid), error, int(time.time()), job["id"], row["generation"]))
        _outcome(c, job["id"], state)
        return state


def by_name(name):
    with db.tx() as c:
        row = c.execute("SELECT job_id FROM audio_provider_jobs WHERE provider_job_name=?", (name,)).fetchone()
        return row["job_id"] if row else None


def due(*, result=False, limit=2):
    states = ("STARTING", "START_UNKNOWN", "WAITING_PROVIDER", "COLLECTING") if result else ("PREPARING", "STARTING", "START_UNKNOWN")
    now = int(time.time())
    with db.tx() as c:
        return [r["job_id"] for r in c.execute("SELECT job_id FROM audio_provider_jobs WHERE state IN ("
            + ",".join("?" for _ in states) + ") AND next_check_at<=? AND (lease_until IS NULL OR lease_until<=?) "
            "ORDER BY next_check_at,job_id LIMIT ?", (*states, now, now, limit)).fetchall()]
