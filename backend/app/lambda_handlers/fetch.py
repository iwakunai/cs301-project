"""Fetch (F3, Flow C1): the only caller of the source API. Scheduled daily pull + stale-run repair.

Fixed Scheduler payload {"mode": "DAILY_IMPORT"} (import-fetch, daily 02:00 Asia/Singapore):
1. Register yesterday's export run once (same idempotency key as the local scheduler).
2. For each PENDING run (scheduled, or registered by staff through Core), oldest first:
   SigV4 manifest request, then a GET of the exact version it names; size and SHA-256 check.
   - verified bytes -> B03 (raw) at imports/<runId>, conditional create; then, in one SQL
     transaction, run -> RUNNING and an IMPORT job (exact B03 version + digest) for the
     publisher to send to the ingestion queue
   - integrity failure -> bytes (if any) -> B04 (quarantine); run -> FAILED. No import.
   - no export for that day (404) -> run FAILED
   - source unreachable -> run stays PENDING for the next scheduled pull; FAILED after
     MAX_FETCH_ATTEMPTS pulls
A browser request never reaches this function: Core can only register a PENDING run.
"""
import logging
import os
import time
from datetime import datetime, timedelta, timezone

from . import bootstrap, fixed_mode, log_json, stable_event_id

log = bootstrap("worker")

SINGAPORE = timezone(timedelta(hours=8))
SERVICE = {"id": "scheduled-fetch", "name": "Scheduled source fetch", "role": "SERVICE"}
OBJECT_PREFIX = "imports/"
BATCH = 5                 # runs per invocation; the rest wait for the next pull
MAX_FETCH_ATTEMPTS = 3    # scheduled pulls with the source unreachable before a run fails
TRIES_PER_PULL = 2        # quick in-invocation retries for a transient source error
STOP_BELOW_MS = 40_000    # leave time to record the last run before the 120 s timeout


def stores():
    from app.aws.storage import S3PrivateObjects
    kms = os.getenv("AWS_KMS_KEY_ARN", "")
    return (S3PrivateObjects(os.getenv("AWS_BUCKET_RAW", ""), OBJECT_PREFIX, kms),
            S3PrivateObjects(os.getenv("AWS_BUCKET_QUARANTINE", ""), OBJECT_PREFIX, kms))


def source_client():
    from app.aws.source_api import SignedSourceClient
    return SignedSourceClient(os.getenv("SOURCE_API_URL", ""))


def _audit(run, state):
    from app import audit
    try:
        audit.capture(SERVICE, "IMPORT_FETCH_" + state, "IMPORT", run["id"],
                      outcome="FAILED" if state == "FAILED" else "SUCCESS",
                      event_id=stable_event_id(run["id"], "FETCH", state), processing=run)
    except Exception:
        logging.getLogger("crm.audit").error("Fetch audit unavailable; saved run state preserved")


def _finish(run_id, change):
    """Apply change(run) to a still-PENDING run; returns the saved run or None if it moved on."""
    from app import db, records
    with db.tx() as c:
        run = records.load(c, "import", run_id)
        if run["status"] != "PENDING":
            return None
        change(run)
        records.save(c, "import", run, expected=run["version"])
        return run


def _fail(run_id, code, reason, quarantined=False):
    from app import records

    def change(run):
        run.update(status="FAILED", completedAt=records.now(), failureCode=code, failureReason=reason)
        if quarantined:
            run["quarantined"] = True
    run = _finish(run_id, change)
    if run is None:
        return "skipped"
    _audit(run, "FAILED")
    return "failed"


def _retry_later(run_id):
    from app import records
    outcome = {}

    def change(run):
        attempts = int(run.get("fetchAttempts", 0)) + 1
        run["fetchAttempts"] = attempts
        if attempts >= MAX_FETCH_ATTEMPTS:
            run.update(status="FAILED", completedAt=records.now(), failureCode="SOURCE_UNAVAILABLE",
                       failureReason="Source validation/connection failed after bounded retries.")
        outcome["state"] = run["status"]
    run = _finish(run_id, change)
    if run is None:
        return "skipped"
    if outcome["state"] == "FAILED":
        _audit(run, "FAILED")
        return "failed"
    return "retrying"


def _download(run, client, sleep):
    from app import imports
    from app.aws.source_api import SourceTransportError
    day = imports.export_day(run).isoformat()
    for attempt in range(TRIES_PER_PULL):
        try:
            return day, *imports.fetch_export(day, client.base_url, client.get)
        except SourceTransportError as error:
            if error.status == 404 or attempt + 1 == TRIES_PER_PULL:
                raise
            sleep(2)


def fetch_run(run, client, raw, quarantine, sleep=time.sleep):
    from app import db, imports, jobs, records
    from app.aws.source_api import SourceTransportError
    from app.aws.storage import ObjectIntegrityError
    try:
        day, manifest, data = _download(run, client, sleep)
        # Conditional create: a repeat pull of identical bytes keeps the first exact version.
        receipt = raw.write_once(run["id"], data)
    except SourceTransportError as error:
        if error.status == 404:
            return _fail(run["id"], "NO_EXPORT", "The source has no export for that day.")
        return _retry_later(run["id"])
    except (imports.SourceIntegrityError, ObjectIntegrityError) as error:
        held = getattr(error, "data", None)
        quarantined = False
        if held:
            try:
                quarantine.write_once(run["id"], held)
                quarantined = True
            except Exception:
                logging.getLogger("crm.lambda").error("Quarantine copy failed; run still marked FAILED")
        return _fail(run["id"], "SOURCE_INTEGRITY", "Source export failed integrity checks.", quarantined)
    except Exception:
        logging.getLogger("crm.lambda").error("Fetch failed before the run was queued; retained for retry")
        return _retry_later(run["id"])
    with db.tx() as c:
        current = records.load(c, "import", run["id"])
        if current["status"] != "PENDING":
            return "skipped"
        current.update(status="RUNNING", progressPercent=10, sourceVersion=manifest["version"],
                       sourceSha256=manifest["sha256"])
        records.save(c, "import", current, expected=current["version"])
        # Same transaction: the run never shows RUNNING without its durable IMPORT intent.
        jobs.enqueue(c, "IMPORT", None, {
            "runId": run["id"], "date": day, "actorId": current.get("requestedBy") or SERVICE["id"],
            "manifest": {"version": manifest["version"], "sha256": manifest["sha256"], "sizeBytes": manifest["sizeBytes"],
                         **{k: manifest[k] for k in ("sourceObject", "sourceObjectVersionId") if k in manifest}},
            "raw": {"versionId": receipt["versionId"], "sha256": receipt["sha256"], "size": receipt["size"]}})
    _audit(current, "QUEUED")
    return "queued"


def pull(now=None, client=None, raw=None, quarantine=None, time_left=None, sleep=time.sleep):
    from app import audit, db, imports, records
    clock = now or datetime.now(SINGAPORE)
    client = client or source_client()
    if raw is None or quarantine is None:
        raw, quarantine = stores()
    summary = {"registered": 0, "queued": 0, "failed": 0, "retrying": 0, "skipped": 0, "deferred": 0}
    context = {"actor": SERVICE, "revisions": []}
    token = records.request_context.set(context)
    try:
        with db.tx() as c:
            if imports.register_daily(c, clock.date() - timedelta(days=1), "SCHEDULED_DAILY_PULL"):
                summary["registered"] = 1
            pending = sorted((r for r in records.list_records(c, "import") if r.get("status") == "PENDING"),
                             key=lambda r: (r["startedAt"], r["id"]))
        for index, run in enumerate(pending):
            if index >= BATCH or (time_left is not None and time_left() < STOP_BELOW_MS):
                summary["deferred"] = len(pending) - index
                break
            summary[fetch_run(run, client, raw, quarantine, sleep)] += 1
    finally:
        records.request_context.reset(token)
        try:
            audit.capture_revisions(context["revisions"], "IMPORT_FETCH_STATE_RETAINED")
        except Exception:
            logging.getLogger("crm.audit").error("Fetch revision audit unavailable; saved state preserved")
    return summary


def handler(event, context):
    if not fixed_mode(event, "DAILY_IMPORT"):
        raise ValueError("Unrecognised event")
    result = pull(time_left=getattr(context, "get_remaining_time_in_millis", None))
    log_json(log, mode="DAILY_IMPORT", **result)
    return result
