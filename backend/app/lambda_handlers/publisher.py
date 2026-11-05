"""Publisher: scheduled PUBLISH bridges PENDING outbox rows to SQS for enabled job kinds.

Row locks from FOR UPDATE SKIP LOCKED end at commit, so they cannot hold a claim
across the SQS send. The lease column does: one transaction filters on and sets
it. A crash after the lease but before PUBLISHED re-sends after the lease ends;
consumers are idempotent. Kinds outside ENABLED_JOB_KINDS stay PENDING.
"""
import logging
import os
import time

from . import bootstrap, fixed_mode, log_json

log = bootstrap("worker")

# Kind -> queue URL environment variable (from OpenTofu). Add a kind here only when its consumer exists.
QUEUE_ENV = {"DOCUMENT": "AWS_QUEUE_URL_DOC_Q", "AUDIT": "AWS_QUEUE_URL_AUDIT_Q", "IMPORT": "AWS_QUEUE_URL_INGESTION", "AUDIO": "AWS_QUEUE_URL_AUDIO_Q",
             "REMINDER": "AWS_QUEUE_URL_REMINDER_Q", "KYC_REVIEW": "AWS_QUEUE_URL_KYC_Q",
             "NOTIFICATION": "AWS_QUEUE_URL_NOTIFY_Q", "AI": "AWS_QUEUE_URL_AI_Q"}
LEASE_SECONDS, BATCH = 120, 50


def enabled_kinds():
    kinds = sorted({k.strip() for k in os.getenv("ENABLED_JOB_KINDS", "").split(",") if k.strip()})
    unknown = [k for k in kinds if k not in QUEUE_ENV]
    if not kinds or unknown:
        raise ValueError("ENABLED_JOB_KINDS must list reviewed job kinds with a configured queue.")
    return kinds


def claim(kinds, now, limit=BATCH):
    from app import db
    with db.tx() as c:
        # One ? per allowlisted kind: the Data API adapter forbids array bindings.
        marks = ",".join("?" * len(kinds))
        lock = " FOR UPDATE OF o SKIP LOCKED" if c.postgres else ""
        rows = [dict(r) for r in c.execute(
            "SELECT o.id AS id, o.job_id AS job_id, j.kind AS kind FROM outbox o JOIN jobs j ON j.id=o.job_id "
            "WHERE o.status='PENDING' AND (o.lease_until IS NULL OR o.lease_until<?) "
            "AND (j.kind<>'AUDIO' OR j.status='PENDING') "
            f"AND j.kind IN ({marks}) ORDER BY o.created_at LIMIT ?{lock}",
            (now, *kinds, limit)).fetchall()]
        if rows:
            c.execute(f"UPDATE outbox SET lease_until=?,attempts=attempts+1 WHERE id IN ({','.join('?' * len(rows))})",
                      (now + LEASE_SECONDS, *[r["id"] for r in rows]))
    return rows


def mark_published(outbox_id):
    from app import db, records
    with db.tx() as c:
        c.execute("UPDATE outbox SET status='PUBLISHED',published_at=? WHERE id=? AND status='PENDING'",
                  (records.now(), outbox_id))


def publish(sender=None, now=None):
    kinds = enabled_kinds()
    if sender is None:
        from app.aws.messaging import SQSJobs
        sender = SQSJobs({k: os.environ[QUEUE_ENV[k]] for k in kinds})
    rows, published, failed = claim(kinds, int(now if now is not None else time.time())), 0, 0
    for row in rows:
        try:
            sender.send(row["kind"], row["job_id"])
        except Exception:
            # Lease expires and the next run retries; no payload/provider text in logs.
            failed += 1
            logging.getLogger("crm.lambda").error("Outbox send failed; retained for retry [%s]", row["kind"])
            continue
        mark_published(row["id"])
        published += 1
    return {"claimed": len(rows), "published": published, "failed": failed}


def handler(event, context):
    if not fixed_mode(event, "PUBLISH"):
        raise ValueError("Unrecognised event")
    result = publish()
    log_json(log, mode="PUBLISH", **result)
    if result["failed"]:
        raise RuntimeError("Some outbox rows were not published; they remain PENDING for the next run.")
    return result
