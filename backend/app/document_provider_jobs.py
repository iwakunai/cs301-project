"""Short transactions and generation fences for asynchronous DOCUMENT work.

All writers take the project advisory lock before domain/provider row locks.
The admission lock counts outstanding jobs, not concurrent Lambda invocations.
No network/decoder work is performed here.
"""
import json
import os
import time
from datetime import datetime, timezone

from . import db, jobs, records

ACTIVE = ("PREPARING", "STARTING", "START_UNKNOWN", "WAITING_PROVIDER", "COLLECTING")
TERMINAL = ("COMPLETED", "FAILED", "SUPPRESSED")
LEASE = 210
SAFE_ERROR = "Document processing could not complete. Review the original or upload a clearer document."


class ClaimHeld(RuntimeError):
    pass


def _available_slots(c):
    maximum = int(os.getenv("TEXTRACT_MAX_INFLIGHT", "2"))
    if not 1 <= maximum <= 2:
        raise ValueError("Textract admission must be one or two jobs.")
    count = c.execute("SELECT COUNT(*) AS n FROM document_provider_jobs WHERE state IN (?,?,?,?,?)", ACTIVE).fetchone()["n"]
    return max(0, maximum - count)


def _lock(c, job_id):
    if c.postgres:
        c.execute("SELECT pg_advisory_xact_lock(3010501)")
    job = jobs.get(c, job_id)
    if job["kind"] != "DOCUMENT":
        raise ValueError("Expected a DOCUMENT job.")
    lock = " FOR UPDATE" if c.postgres else ""
    c.execute("SELECT id FROM records WHERE kind='client' AND id=?" + lock, (job["client_id"],)).fetchone()
    upload = c.execute("SELECT * FROM uploads WHERE id=?" + lock, (job["payload"]["evidenceId"],)).fetchone()
    for kind in ("onboarding", "evidence"):
        c.execute("SELECT id FROM records WHERE kind=? AND id=?" + lock, (kind, job["client_id"] if kind == "onboarding" else job["payload"]["evidenceId"])).fetchone()
    c.execute("SELECT id FROM jobs WHERE id=?" + lock, (job_id,)).fetchone()
    row = c.execute("SELECT * FROM document_provider_jobs WHERE job_id=?" + lock, (job_id,)).fetchone()
    return jobs.get(c, job_id), dict(upload) if upload else None, dict(row) if row else None


def _snapshot(c, job, upload, binding=None):
    """Current owner, versions and exact accepted original must all still agree."""
    from .document_cloud import accepted_binding
    client = records.load(c, "client", job["client_id"])
    owner = records.load(c, "user", client["assignedAgentId"])
    evidence = records.load(c, "evidence", job["payload"]["evidenceId"])
    from . import features, storage
    storage.ensure_document_review_open(c, job["client_id"])
    review = features.onboarding(c, job["client_id"])
    if (not upload or upload["kind"] != "DOCUMENT" or upload["client_id"] != job["client_id"]
            or client["status"] == "DELETED" or owner["status"] != "ACTIVE" or owner["role"] != "AGENT"
            or owner["id"] != job["payload"].get("actorId") or owner["id"] != job["payload"].get("ownerId")
            or upload["actor_id"] != owner["id"] or evidence["clientId"] != client["id"]
            or evidence.get("jobId") != job["id"] or evidence.get("kind") != "DOCUMENT"
            or evidence.get("documentType") == "UNCLASSIFIED" or evidence["id"] in review.get("excludedEvidenceIds", [])):
        raise ValueError("Stale document owner, classification or review cycle.")
    # Validation only: do not instantiate SDK clients in a transaction.
    from .aws.storage import S3PrivateObjects
    store = S3PrivateObjects(os.environ["AWS_BUCKET_EVIDENCE"], "originals/", os.environ["AWS_KMS_KEY_ARN"], client=object())
    version = accepted_binding(upload, evidence, store)
    if (not isinstance(evidence.get("sha256"), str) or upload["digest"] != evidence["sha256"]
            or evidence.get("fileSizeBytes") != upload["expected_size"] or evidence.get("mimeType") != upload["mime"]):
        raise ValueError("Original registration differs from accepted evidence.")
    if binding and (binding["owner_id"] != owner["id"] or binding["review_cycle"] != review["reviewCycle"]
            or binding["evidence_version"] != evidence["version"] or binding["original_version"] != version
            or binding["original_sha256"] != upload["digest"] or binding["original_bucket"] != store.bucket
            or binding["original_key"] != evidence["s3Key"]):
        raise ValueError("Stale document binding.")
    return evidence, review, owner, store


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
    prior = c.execute("SELECT data FROM records WHERE kind='documentOutcome' AND id=?", (job_id,)).fetchone()
    if prior and json.loads(prior["data"])["state"] == state:
        return
    context = records.request_context.get()
    token = None
    if not context or not context.get("actor"):
        token = records.request_context.set({"actor": {"id": "document-worker", "name": "Document worker", "role": "SERVICE"}, "revisions": []})
    try:
        records.save(c, "documentOutcome", {"id": job_id, "clientId": job["client_id"], "state": state, "provider": "AWS_TEXTRACT"},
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
                evidence, review, owner, store = _snapshot(c, job, upload)
            except Exception as error:
                from fastapi import HTTPException
                if not isinstance(error, (ValueError, KeyError, HTTPException)):
                    raise
                _public_failed(c, job_id)
                return None
            if not _available_slots(c):
                raise ClaimHeld("Textract admission is full.")
            c.execute("INSERT INTO document_provider_jobs(job_id,evidence_id,client_id,owner_id,review_cycle,evidence_version,"
                "original_bucket,original_key,original_version,original_sha256,original_size,original_mime,"
                "state,next_check_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,'PREPARING',?,?,?)",
                (job_id, evidence["id"], job["client_id"], owner["id"], review["reviewCycle"], evidence["version"],
                 store.bucket, evidence["s3Key"], evidence["acceptedVersion"], upload["digest"], upload["expected_size"], upload["mime"],
                 now, now, now))
            row = dict(c.execute("SELECT * FROM document_provider_jobs WHERE job_id=?", (job_id,)).fetchone())
        if row["lease_until"] is not None and row["lease_until"] > now:
            raise ClaimHeld("Document processing lease is held.")
        if result and not row["request_json"]:
            return None
        valid = _valid(c, job, upload, row)
        if not valid:
            row["enrollment_suppressed"] = 1
            _public_failed(c, job_id)
            if not row["request_json"]:  # Proven never started: no committed provider request.
                c.execute("UPDATE document_provider_jobs SET state='SUPPRESSED',enrollment_suppressed=1,lease_until=NULL,updated_at=? WHERE job_id=?",
                          (now, job_id))
                return None
        updated = c.execute("UPDATE document_provider_jobs SET generation=generation+1,attempts=attempts+1,lease_until=?,"
            "enrollment_suppressed=?,updated_at=? WHERE job_id=? AND generation=? AND state=?",
            (now + LEASE, row["enrollment_suppressed"], now, job_id, row["generation"], row["state"]))
        if not updated.rowcount:
            raise ClaimHeld("Document generation changed.")
        if valid:
            c.execute("UPDATE jobs SET status='RUNNING',lease_until=NULL,updated_at=? WHERE id=?", (records.now(), job_id))
        return dict(c.execute("SELECT * FROM document_provider_jobs WHERE job_id=?", (job_id,)).fetchone())


def update(row, state, **fields):
    allowed = {"dimensions_json", "request_json", "request_token", "provider_job_id", "lease_until", "next_check_at", "last_error_code"}
    if state not in ACTIVE + TERMINAL or set(fields) - allowed:
        raise ValueError("Invalid private document transition.")
    with db.tx() as c:
        job, upload, current = _lock(c, row["job_id"])
        _fence(row, current)
        if not _valid(c, job, upload, current):
            c.execute("UPDATE document_provider_jobs SET enrollment_suppressed=1 WHERE job_id=?", (row["job_id"],))
            _public_failed(c, row["job_id"])
            # A request may already be in flight; never free its slot based on staleness.
            if not current["request_json"]:
                state, fields = "SUPPRESSED", {"lease_until": None}
        assignments = ",".join(name + "=?" for name in fields)
        c.execute("UPDATE document_provider_jobs SET state=?,updated_at=?" + ("," + assignments if assignments else "")
                  + " WHERE job_id=? AND generation=?", (state, int(time.time()), *fields.values(), row["job_id"], row["generation"]))
        return dict(c.execute("SELECT * FROM document_provider_jobs WHERE job_id=?", (row["job_id"],)).fetchone())


def _fence(row, current):
    if not current or current["generation"] != row["generation"] or current["state"] in TERMINAL:
        raise ClaimHeld("Document generation was replaced or completed.")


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
            _public_failed(c, job["id"])
            state = "FAILED"
        else:
            from . import features
            from .lambda_handlers._jobs import complete
            result = features.execute_job(c, job, media_result=prepared)
            complete(c, job, result)
            state = "COMPLETED"
        c.execute("UPDATE document_provider_jobs SET state=?,enrollment_suppressed=?,lease_until=NULL,last_error_code=?,updated_at=? "
                  "WHERE job_id=? AND generation=?", (state, int(not valid), error, int(time.time()), job["id"], row["generation"]))
        _outcome(c, job["id"], state)
        return state


def by_token(token, provider_job_id):
    with db.tx() as c:
        row = c.execute("SELECT job_id,provider_job_id FROM document_provider_jobs WHERE request_token=?", (token,)).fetchone()
        if row and row["provider_job_id"] not in {None, provider_job_id}:
            raise ValueError("OCR completion identity differs from the saved job.")
        return row["job_id"] if row else None


def due(*, result=False, limit=2):
    states = ("STARTING", "START_UNKNOWN", "WAITING_PROVIDER", "COLLECTING") if result else ("PREPARING", "STARTING", "START_UNKNOWN")
    now = int(time.time())
    with db.tx() as c:
        ready = [r["job_id"] for r in c.execute("SELECT job_id FROM document_provider_jobs WHERE state IN ("
            + ",".join("?" for _ in states) + ") AND next_check_at<=? AND (lease_until IS NULL OR lease_until<=?) "
            "ORDER BY next_check_at,job_id LIMIT ?", (*states, now, now, limit)).fetchall()]
        if result or len(ready) >= limit:
            return ready
        remaining = min(limit - len(ready), _available_slots(c))
        if not remaining:
            return ready
        # Give normal SQS delivery a minute and recover only recent publications.
        # Leave older backlog and dead-lettered work for operator investigation.
        # claim() rechecks capacity and the exact original under lock.
        cutoff = datetime.fromtimestamp(now - 60, timezone.utc).isoformat()
        earliest = datetime.fromtimestamp(now - 20 * 60, timezone.utc).isoformat()
        waiting = c.execute(
            "SELECT j.id FROM jobs j JOIN outbox o ON o.id=j.id AND o.job_id=j.id "
            "WHERE j.kind='DOCUMENT' AND j.status='PENDING' AND j.available_at<=? "
            "AND o.status='PUBLISHED' AND o.published_at BETWEEN ? AND ? "
            "AND NOT EXISTS (SELECT 1 FROM document_provider_jobs d WHERE d.job_id=j.id) "
            "ORDER BY o.published_at,j.id LIMIT ?", (now, earliest, cutoff, remaining)).fetchall()
        return ready + [row["id"] for row in waiting]
