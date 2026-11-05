"""Shared claim / complete / fail steps for the reminders-kyc-notify queue consumers.

Same lease protocol as the imports Processor: a job is claimed with a lease in one SQL
transaction, every write re-checks that the claim is still ours, and the outcome plus its
execution result are committed together. Duplicate SQS deliveries of a COMPLETED or FAILED job
are acknowledged without re-running.

Failure handling: a domain refusal (HTTPException 4xx from features.fail, for example
STALE_JOB_OWNER or VERSION_CONFLICT) is terminal at once, because retrying the same stale job
cannot succeed. Anything else goes back to PENDING and SQS redelivers, up to MAX_ATTEMPTS.
"""
import json
import logging
import time

from . import stable_event_id

MAX_ATTEMPTS = 3


class ClaimHeld(RuntimeError):
    """Another delivery holds the lease; SQS redelivers after the visibility timeout."""


def claim(job_id, kind, lease_seconds, now=None):
    from app import db, jobs, records
    now = int(now if now is not None else time.time())
    with db.tx() as c:
        lock = " FOR UPDATE" if c.postgres else ""
        row = c.execute("SELECT kind,status FROM jobs WHERE id=?" + lock, (job_id,)).fetchone()
        if not row or row["kind"] != kind:
            raise ValueError(f"{kind} job not found.")
        if row["status"] in {"COMPLETED", "FAILED"}:
            return None
        claimed = c.execute("UPDATE jobs SET status='RUNNING',attempts=attempts+1,lease_until=?,updated_at=? "
                            "WHERE id=? AND (status='PENDING' OR (status='RUNNING' AND lease_until<?))",
                            (now + lease_seconds, records.now(), job_id, now))
        if not claimed.rowcount:
            raise ClaimHeld(f"{kind} job is leased by another delivery.")
        return jobs.get(c, job_id)


def still_claimed(c, job):
    lock = " FOR UPDATE" if c.postgres else ""
    row = c.execute("SELECT status,attempts FROM jobs WHERE id=?" + lock, (job["id"],)).fetchone()
    if not row or row["status"] != "RUNNING" or row["attempts"] != job["attempts"]:
        raise ClaimHeld("Job lease was replaced.")


def prior_result(c, job):
    row = c.execute("SELECT result FROM execution_results WHERE id=?", (job["id"],)).fetchone()
    return json.loads(row["result"]) if row else None


def complete(c, job, result):
    """Store the execution result once and mark the job COMPLETED (inside the caller's transaction)."""
    from app import records
    if prior_result(c, job) is None:
        c.execute("INSERT INTO execution_results(id,result) VALUES(?,?)", (job["id"], json.dumps(result)))
    c.execute("UPDATE jobs SET status='COMPLETED',result=?,lease_until=NULL,error=NULL,updated_at=? WHERE id=?",
              (json.dumps(result), records.now(), job["id"]))
    return result


def is_terminal(error, job):
    from fastapi import HTTPException
    if isinstance(error, HTTPException) and 400 <= error.status_code < 500:
        return True
    return job["attempts"] >= MAX_ATTEMPTS


def record_failure(job, terminal, message):
    from app import db, records
    with db.tx() as c:
        updated = c.execute("UPDATE jobs SET status=?,error=?,lease_until=NULL,updated_at=? "
                            "WHERE id=? AND attempts=? AND status='RUNNING'",
                            ("FAILED" if terminal else "PENDING", message, records.now(), job["id"], job["attempts"]))
        return bool(updated.rowcount)


def audit(service, job, state):
    """Post-outcome audit; a failure here never undoes the saved outcome."""
    from app import audit as audit_module
    try:
        audit_module.capture(service, f"{job['kind']}_{state}", "JOB", job["id"],
                             outcome="FAILED" if state == "FAILED" else "SUCCESS", client_id=job.get("client_id"),
                             event_id=stable_event_id(job["id"], state))
    except Exception:
        logging.getLogger("crm.audit").error("Worker audit unavailable; saved job outcome preserved")


def capture_revisions(context, action):
    from app import audit as audit_module
    try:
        audit_module.capture_revisions(context["revisions"], action)
    except Exception:
        logging.getLogger("crm.audit").error("Worker revision audit unavailable; saved state preserved")


def run(job_id, *, kind, service, lease_seconds, work, failure_message, now=None):
    """Claim, run work(job) -> result (work commits the result via complete()), audit the outcome.

    Returns "duplicate", "completed" or "failed"; raises (so SQS retries) for transient errors.
    """
    from app import records
    job = claim(job_id, kind, lease_seconds, now)
    if job is None:
        return "duplicate"
    context = {"actor": service, "revisions": []}
    token = records.request_context.set(context)
    try:
        try:
            work(job)
        except ClaimHeld:
            raise
        except Exception as error:
            terminal = is_terminal(error, job)
            recorded = record_failure(job, terminal, failure_message)
            if not terminal:
                raise
            if recorded:
                audit(service, job, "FAILED")
            return "failed"
    finally:
        records.request_context.reset(token)
        capture_revisions(context, f"{kind}_STATE_RETAINED")
    audit(service, job, "COMPLETED")
    return "completed"
