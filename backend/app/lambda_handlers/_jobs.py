"""Shared claim / complete / fail steps for the reminders-kyc-notify queue consumers.

Same lease protocol as the imports Processor: a job is claimed with a lease in one SQL
transaction, every write re-checks that the claim is still ours, and the outcome plus its
execution result are committed together. Duplicate SQS deliveries of a COMPLETED or FAILED job
are acknowledged without re-running.

Failure handling: a domain refusal (HTTPException 4xx from features.fail, for example
STALE_JOB_OWNER or VERSION_CONFLICT) is terminal at once, because retrying the same stale job
cannot succeed. Anything else goes back to PENDING and SQS redelivers, up to MAX_ATTEMPTS.

Optional keyword hooks for consumers that need more (the AI worker); omitted, behaviour is as above:
terminal(error, job) -> bool replaces is_terminal; on_terminal(c, job) runs inside the transaction
that records a terminal failure; reclaim_limit fails a job whose expired lease is found at or past
that many attempts (a delivery that died without recording anything) instead of running it again;
failure_message may be a callable(error) -> str.
"""
import json
import logging
import time

from . import stable_event_id

MAX_ATTEMPTS = 3


class ClaimHeld(RuntimeError):
    """Another delivery holds the lease; SQS redelivers after the visibility timeout."""


class WorkerStopped(RuntimeError):
    """Passed to a callable failure_message when reclaim_limit fails a job whose earlier deliveries
    all stopped (timeout, out-of-memory, crash) before recording an outcome."""


def _message(failure_message, error):
    return failure_message(error) if callable(failure_message) else failure_message


def claim(job_id, kind, lease_seconds, now=None, *, reclaim_limit=None, on_reclaim_limit=None):
    """Lease the job. Returns the job, None for an already finished job, or ("failed", job) when
    reclaim_limit is reached (on_reclaim_limit(c, job) then records the failure in this transaction)."""
    from app import db, jobs, records
    now = int(now if now is not None else time.time())
    with db.tx() as c:
        lock = " FOR UPDATE" if c.postgres else ""
        row = c.execute("SELECT kind,status,attempts,lease_until FROM jobs WHERE id=?" + lock, (job_id,)).fetchone()
        if not row or row["kind"] != kind:
            raise ValueError(f"{kind} job not found.")
        if row["status"] in {"COMPLETED", "FAILED"}:
            return None
        if (reclaim_limit is not None and row["status"] == "RUNNING" and row["lease_until"] is not None
                and row["lease_until"] < now and row["attempts"] >= reclaim_limit):
            job = jobs.get(c, job_id)
            on_reclaim_limit(c, job)
            return ("failed", job)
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


def _fail_row(c, job, terminal, message, on_terminal=None):
    from app import records
    updated = c.execute("UPDATE jobs SET status=?,error=?,lease_until=NULL,updated_at=? "
                        "WHERE id=? AND attempts=? AND status='RUNNING'",
                        ("FAILED" if terminal else "PENDING", message, records.now(), job["id"], job["attempts"]))
    if updated.rowcount and terminal and on_terminal is not None:
        on_terminal(c, job)
    return bool(updated.rowcount)


def record_failure(job, terminal, message, on_terminal=None):
    """on_terminal(c, job) runs in the same transaction, only when this delivery's row was updated
    and the failure is terminal."""
    from app import db
    with db.tx() as c:
        return _fail_row(c, job, terminal, message, on_terminal)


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


def run(job_id, *, kind, service, lease_seconds, work, failure_message, now=None,
        terminal=None, on_terminal=None, reclaim_limit=None):
    """Claim, run work(job) -> result (work commits the result via complete()), audit the outcome.

    Returns "duplicate", "completed" or "failed"; raises (so SQS retries) for transient errors.
    """
    from app import records
    stopped = _message(failure_message, WorkerStopped("The worker stopped before finishing."))
    context = {"actor": service, "revisions": []}
    token = records.request_context.set(context)
    try:
        # on_terminal may save records, so the SERVICE context also covers the reclaim-limit path.
        job = claim(job_id, kind, lease_seconds, now, reclaim_limit=reclaim_limit,
                    on_reclaim_limit=lambda c, stale: _fail_row(c, stale, True, stopped, on_terminal))
        if job is None:
            return "duplicate"
        if isinstance(job, tuple):
            audit(service, job[1], "FAILED")
            return "failed"
        try:
            work(job)
        except ClaimHeld:
            raise
        except Exception as error:
            final = (terminal or is_terminal)(error, job)
            recorded = record_failure(job, final, _message(failure_message, error), on_terminal)
            if not final:
                raise
            if recorded:
                audit(service, job, "FAILED")
            return "failed"
    finally:
        records.request_context.reset(token)
        capture_revisions(context, f"{kind}_STATE_RETAINED")
    audit(service, job, "COMPLETED")
    return "completed"
