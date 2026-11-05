"""Processor (Flow C3): ingestion-queue consumer that imports one verified export per IMPORT job.

Per job: claim it with a lease; read the exact B03 version Fetch recorded and re-check its
size and SHA-256; then, in one SQL transaction, validate rows (imports.process: account,
client and currency must match, repeated source references never duplicate) and write
transactions, balance snapshots, the run outcome and the job result.

Idempotent: a completed or failed job, or a stored execution result, is acknowledged without
re-running. Transient failures go back to PENDING and are retried by SQS; integrity failures
and the third failed attempt mark the job and run FAILED and are acknowledged (no DLQ churn).
"""
import json
import logging
import os
import time

from . import bootstrap, queue_arn, stable_event_id

log = bootstrap("worker")

SERVICE = {"id": "import-processor", "name": "Import processor", "role": "SERVICE"}
OBJECT_PREFIX = "imports/"
LEASE_SECONDS = 330        # past the 300 s function timeout, inside the 1800 s queue visibility
MAX_ATTEMPTS = 3
FAILED_REASON = "Source validation/connection failed after bounded retries."


class ClaimHeld(RuntimeError):
    """Another delivery is processing this job now; SQS redelivers after visibility."""


def raw_store():
    from app.aws.storage import S3PrivateObjects
    return S3PrivateObjects(os.getenv("AWS_BUCKET_RAW", ""), OBJECT_PREFIX, os.getenv("AWS_KMS_KEY_ARN", ""))


def _claim(job_id, now):
    from app import db, jobs, records
    with db.tx() as c:
        lock = " FOR UPDATE" if c.postgres else ""
        row = c.execute("SELECT kind,status FROM jobs WHERE id=?" + lock, (job_id,)).fetchone()
        if not row or row["kind"] != "IMPORT":
            raise ValueError("Import job not found.")
        if row["status"] in {"COMPLETED", "FAILED"}:
            return None
        claimed = c.execute("UPDATE jobs SET status='RUNNING',attempts=attempts+1,lease_until=?,updated_at=? "
                            "WHERE id=? AND (status='PENDING' OR (status='RUNNING' AND lease_until<?))",
                            (now + LEASE_SECONDS, records.now(), job_id, now))
        if not claimed.rowcount:
            raise ClaimHeld("Import job is leased by another delivery.")
        return jobs.get(c, job_id)


def _still_claimed(c, job):
    lock = " FOR UPDATE" if c.postgres else ""
    row = c.execute("SELECT status,attempts FROM jobs WHERE id=?" + lock, (job["id"],)).fetchone()
    if not row or row["status"] != "RUNNING" or row["attempts"] != job["attempts"]:
        raise ClaimHeld("Import job lease was replaced.")


def _audit(job, state):
    from app import audit, db, records
    try:
        with db.tx() as c:
            run = records.load(c, "import", job["payload"]["runId"])
        audit.capture(SERVICE, "IMPORT_" + state, "JOB", job["id"], outcome="FAILED" if state == "FAILED" else "SUCCESS",
                      event_id=stable_event_id(job["id"], state), processing=run)
    except Exception:
        logging.getLogger("crm.audit").error("Processor audit unavailable; saved job outcome preserved")


def _import(job, store_factory):
    from app import db, imports, records
    payload = job["payload"]
    raw, manifest = payload["raw"], payload["manifest"]
    if raw["sha256"] != manifest["sha256"] or raw["size"] != manifest["sizeBytes"]:
        raise imports.SourceIntegrityError("Stored object does not match the verified manifest.")
    data = store_factory().read_bytes(payload["runId"], raw["versionId"], size=raw["size"],
                                      mime_type="application/json", sha256=raw["sha256"])
    with db.tx() as c:
        _still_claimed(c, job)
        prior = c.execute("SELECT result FROM execution_results WHERE id=?", (job["id"],)).fetchone()
        result = json.loads(prior["result"]) if prior else imports.process(c, job, manifest, data)
        if not prior:
            c.execute("INSERT INTO execution_results(id,result) VALUES(?,?)", (job["id"], json.dumps(result)))
        c.execute("UPDATE jobs SET status='COMPLETED',result=?,lease_until=NULL,error=NULL,updated_at=? WHERE id=?",
                  (json.dumps(result), records.now(), job["id"]))
    return result


def _record_failure(job, terminal):
    from app import db, records
    with db.tx() as c:
        updated = c.execute("UPDATE jobs SET status=?,error=?,lease_until=NULL,updated_at=? "
                            "WHERE id=? AND attempts=? AND status='RUNNING'",
                            ("FAILED" if terminal else "PENDING", "Import processing failed; review source or state.",
                             records.now(), job["id"], job["attempts"]))
        if updated.rowcount and terminal:
            run = records.load(c, "import", job["payload"]["runId"])
            if run["status"] not in {"COMPLETED", "PARTIAL", "FAILED"}:
                run.update(status="FAILED", completedAt=records.now(), failureCode="IMPORT_FAILED", failureReason=FAILED_REASON)
                records.save(c, "import", run, expected=run["version"])
        return bool(updated.rowcount)


def process_one(job_id, store_factory=raw_store, now=None):
    from app import audit, imports, records
    from app.aws.storage import ObjectIntegrityError
    job = _claim(job_id, int(now if now is not None else time.time()))
    if job is None:
        return "duplicate"
    context = {"actor": SERVICE, "revisions": []}
    token = records.request_context.set(context)
    try:
        try:
            _import(job, store_factory)
        except ClaimHeld:
            raise
        except Exception as error:
            terminal = isinstance(error, (imports.SourceIntegrityError, ObjectIntegrityError)) or job["attempts"] >= MAX_ATTEMPTS
            recorded = _record_failure(job, terminal)
            if not terminal:
                raise
            if recorded:
                _audit(job, "FAILED")
            return "failed"
    finally:
        records.request_context.reset(token)
        try:
            audit.capture_revisions(context["revisions"], "IMPORT_STATE_RETAINED")
        except Exception:
            logging.getLogger("crm.audit").error("Processor revision audit unavailable; saved state preserved")
    _audit(job, "COMPLETED")
    return "completed"


def handler(event, context):
    from app.aws.messaging import process_sqs_batch
    return process_sqs_batch(event, expected_queue_arn=queue_arn(os.getenv("AWS_QUEUE_URL_INGESTION"), "AWS_QUEUE_URL_INGESTION"),
                             allowed_kinds={"IMPORT"}, process=lambda kind, job_id: process_one(job_id))
