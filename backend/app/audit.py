"""Independent post-operation capture. Failures must not roll back business work."""
import json
import logging
import os
import hashlib
import uuid
import re
import time
from datetime import datetime, timezone
from . import client_ip, db, jobs, records, runtime

log = logging.getLogger("crm.audit")


def import_processing(run):
    """Operational counts and bounded reasons, never raw source rows or errors."""
    result = {key: run.get(key, 0) for key in
        ("acceptedCount", "rejectedCount", "totalRecordsProcessed", "progressPercent", "newCount", "unchangedCount")
        if type(run.get(key, 0)) is int and run.get(key, 0) >= 0}
    if run.get("status") in {"PENDING", "RUNNING", "PARTIAL", "COMPLETED", "FAILED"}:
        result["status"] = run["status"]
    for key in ("startedAt", "completedAt"):
        try:
            result[key] = datetime.fromisoformat(run[key].replace("Z", "+00:00")).isoformat()
        except (KeyError, TypeError, ValueError, AttributeError):
            pass
    allowed_reasons = {"Invalid/unavailable account or transaction row", "Invalid transaction"}
    result["rejectionDetails"] = [{
        "recordRef": str(item.get("recordRef", "")) if re.fullmatch(r"[1-9][0-9]{0,2}|1000", str(item.get("recordRef", ""))) else "[REDACTED]",
        "reason": item.get("reason") if item.get("reason") in allowed_reasons else "Row rejected; see restricted import details"
    } for item in run.get("rejectionDetails", [])[:1000] if isinstance(item, dict)]
    if run.get("status") == "FAILED":
        result["failureReason"] = "Source validation/connection failed after bounded retries."
    return result


def source_ip():
    """(ip, source) resolved once per request by the middleware; repair and worker paths have no request."""
    if not runtime.is_cloud():
        return client_ip.LOCAL
    return (records.request_context.get() or {}).get("ip") or client_ip.NOT_CAPTURED


def capture(actor, action, entity_type, entity_id, outcome="SUCCESS", client_id=None, event_id=None, source=None, processing=None, correlation_id=None, reason=None, ip=None):
    # Preserve the ordinary post-business contract: never fail the committed operation.
    _capture(actor, action, entity_type, entity_id, outcome, client_id, event_id, source, processing, correlation_id, reason, ip=ip)


def capture_confirmed(actor, action, entity_type, entity_id, *, outcome="SUCCESS", client_id=None, event_id=None, reason=None):
    """Confirm atomic audit-event/AUDIT-outbox persistence before an intake refusal ACK.

    False includes an unknown commit outcome: the same stable event ID is reconciled
    on redelivery. This is SQL durability, not delivery to the protected audit bucket.
    """
    return _capture(actor, action, entity_type, entity_id, outcome, client_id, event_id, None, None, None, reason, confirmed=True)


def _capture(actor, action, entity_type, entity_id, outcome, client_id, event_id, source, processing, correlation_id, reason, *, confirmed=False, ip=None):
    event_id = event_id or str(uuid.uuid4())
    address, address_source = ip or source_ip()
    event={"id":event_id,"timestamp":records.now(),"actorUserId":actor["id"],"actorName":actor["name"],"actorRole":actor["role"],"action":action,"entityType":entity_type,"entityId":entity_id,"outcome":outcome,"safeSummary":f"{action.replace('_',' ').title()} · {outcome.lower()}","clientReference":client_id,"ipAddress":address,"ipSource":address_source}
    if reason is not None:
        # Bounded machine code only (e.g. a channel refusal), never free text or message content.
        if not re.fullmatch(r"[A-Z][A-Z_]{0,39}", reason):
            raise ValueError("Audit reason must be a bounded code.")
        event["reasonCode"]=reason
        event["safeSummary"]=f"{action.replace('_',' ').title()} · {reason.lower()}"
    if correlation_id is not None:
        event["requestId"]=str(uuid.UUID(correlation_id))
    if source:
        event["timestamp"] = source["created_at"]
        event["sourceRevisionId"] = source["id"]
        before=json.loads(source["before_data"] or "{}")
        after=json.loads(source["after_data"])
        if source["kind"] == "import":
            processing = after
        event["changedFields"]=[k for k in after if before.get(k)!=after[k] and k not in {"updatedAt","version"}]
        # Approved critical profile/state values only; no raw notes, monetary
        # balances, message bodies, private URLs or provider tokens in audit.
        allowed={"firstName","lastName","status","verificationStatus","riskBand","assignedAgentId"}
        event["criticalChanges"]={k:{"before":before.get(k),"after":after[k]} for k in allowed if k in after and before.get(k)!=after[k]}
        for k in {"firstName","lastName"}&event["criticalChanges"].keys():
            event["criticalChanges"][k]={"before":"[REDACTED]" if before.get(k) else None,"after":"[REDACTED]","sourceRevisionId":source["id"]}
    if processing is not None:
        event["processing"] = import_processing(processing)
    try:
        with db.tx() as c:
            inserted=c.execute("INSERT INTO audit_events(id,data,timestamp,actor_id,entity_id,outcome) VALUES(?,?,?,?,?,?) ON CONFLICT DO NOTHING",(event_id,json.dumps(event),event["timestamp"],actor["id"],entity_id,outcome))
            if inserted.rowcount:jobs.enqueue(c,"AUDIT",None,{"eventId":event_id})
            elif confirmed:
                # A stable ID may be retried, but must never silently name another outcome.
                saved = c.execute("SELECT data FROM audit_events WHERE id=?", (event_id,)).fetchone()
                prior = json.loads(saved["data"]) if saved else {}
                if any(prior.get(key) != event.get(key) for key in
                       ("action", "entityType", "entityId", "actorUserId", "outcome", "reasonCode")):
                    return False
                pending = c.execute("SELECT j.id FROM jobs j JOIN outbox o ON o.job_id=j.id "
                    "WHERE j.kind='AUDIT' AND CAST(j.payload AS jsonb)->>'eventId'=? LIMIT 1"
                    if c.postgres else "SELECT j.id FROM jobs j JOIN outbox o ON o.job_id=j.id "
                    "WHERE j.kind='AUDIT' AND json_extract(j.payload,'$.eventId')=? LIMIT 1", (event_id,)).fetchone()
                if not pending:
                    # Reconcile a historical partial record without duplicating an existing delivery.
                    jobs.enqueue(c, "AUDIT", None, {"eventId":event_id})
        return True
    except Exception:
        # Don't log raw request bodies, customer content, tokens or URLs.
        log.error("Independent audit capture unavailable; business outcome preserved")
        return False


def _stored_ip(row):
    """(ip, source) saved on the revision context, or None for rows saved before it was recorded."""
    return (row["ip_address"], row["ip_source"] or "NOT_CAPTURED") if row["ip_address"] else None


def reconcile(limit=50, min_age_seconds=0):
    """Re-create audit events for saved revisions that have none.

    `min_age_seconds` leaves revisions that are still waiting for their asynchronous capture alone, so a
    repair does not write the event first under the generic repair action.
    """
    cutoff = datetime.fromtimestamp(time.time() - min_age_seconds, timezone.utc).isoformat() if min_age_seconds else None
    with db.tx() as c:
        rows=c.execute("SELECT r.*,ctx.actor_data,ctx.ip_address,ctx.ip_source FROM revisions r JOIN revision_context ctx ON ctx.id=r.id LEFT JOIN audit_events a ON a.id=r.id WHERE a.id IS NULL AND r.actor_id IS NOT NULL"
                       +(" AND r.created_at<?" if cutoff else "")+" ORDER BY r.created_at LIMIT ?",(*((cutoff,) if cutoff else ()),limit)).fetchall()
    for row in rows:
        actor=json.loads(row["actor_data"])
        capture(actor,"RETAINED_REVISION_REPAIRED",row["kind"].upper(),row["entity_id"],event_id=row["id"],source=row,ip=_stored_ip(row))
    return len(rows)


def capture_revisions(ids, action, request_id=None):
    for id in ids:
        with db.tx() as c:
            row=c.execute("SELECT r.*,ctx.actor_data FROM revisions r JOIN revision_context ctx ON ctx.id=r.id WHERE r.id=?",(id,)).fetchone()
        if row:
            source=json.loads(row["after_data"])
            capture(json.loads(row["actor_data"]),action,row["kind"].upper(),row["entity_id"],client_id=source.get("clientId"),event_id=id,source=row,correlation_id=request_id)


# --- Asynchronous capture of saved revisions (cloud) -----------------------------------------------------------

_dispatcher = None


def set_dispatcher(dispatcher):
    """Replace the Capture invoker (tests). None returns to the one built from AUDIT_CAPTURE_FUNCTION_ARN."""
    global _dispatcher
    _dispatcher = dispatcher


def _capture_dispatcher():
    """The Capture invoker, or None when revisions are captured in-process (local, or no function configured)."""
    global _dispatcher
    if not runtime.is_cloud():
        return None
    if _dispatcher is None:
        arn = os.getenv("AUDIT_CAPTURE_FUNCTION_ARN", "")
        if not arn:
            return None
        from .aws.messaging import AuditCaptureDispatch
        _dispatcher = AuditCaptureDispatch(arn)
    return _dispatcher


def stamp_revisions(ids, action, request_id, ip):
    """Save what only the request knows (action, request ID, source IP) on the revisions' retained context."""
    address, address_source = ip or client_ip.NOT_CAPTURED
    with db.tx() as c:
        c.execute("UPDATE revision_context SET action=?,request_id=?,ip_address=?,ip_source=? WHERE id IN ("+",".join("?"*len(ids))+")",
                  (action, request_id, address, address_source, *ids))


def dispatch_revisions(ids, action, request_id=None, ip=None):
    """After the business transaction: hand each saved revision to Capture, which writes the audit event.

    Only references are sent. Whatever is not accepted (stamp failure, invoke refused or unknown) is captured
    in-process instead, under the same event ID, so a duplicate is a no-op and the audit trail never depends on
    one invoke. Without a configured Capture function this is the in-process capture.
    """
    dispatcher = _capture_dispatcher()
    if dispatcher is None:
        return capture_revisions(ids, action)
    try:
        stamp_revisions(ids, action, request_id, ip)
    except Exception:
        log.error("Audit context not saved; capturing in-process")
        return capture_revisions(ids, action, request_id)
    unsent = []
    for id in ids:
        try:
            accepted = dispatcher.submit(event_id=id, source_kind="REVISION", source_id=id).get("status") == "ACCEPTED"
        except Exception:
            accepted = False
        if not accepted:
            unsent.append(id)
    if unsent:
        log.error("Audit capture invoke not accepted; capturing in-process")
        capture_revisions(unsent, action, request_id)


def capture_revision(revision_id):
    """Capture's REVISION mode: write the audit event for one saved revision, idempotent on its ID.

    Raises when the revision is missing or the event cannot be saved, so the asynchronous invoke is retried
    and then lands in the capture-failure queue. An existing event (written in-process or by repair) is left as is.
    """
    with db.tx() as c:
        if c.execute("SELECT id FROM audit_events WHERE id=?",(revision_id,)).fetchone():
            return "EXISTS"
        row=c.execute("SELECT r.*,ctx.actor_data,ctx.action,ctx.request_id,ctx.ip_address,ctx.ip_source FROM revisions r JOIN revision_context ctx ON ctx.id=r.id WHERE r.id=?",(revision_id,)).fetchone()
    if not row:
        raise LookupError("Revision not found.")
    source=json.loads(row["after_data"])
    ok=_capture(json.loads(row["actor_data"]),row["action"] or "RETAINED_REVISION_REPAIRED",row["kind"].upper(),row["entity_id"],"SUCCESS",
                source.get("clientId"),revision_id,row,None,row["request_id"],None,confirmed=True,ip=_stored_ip(row))
    if not ok:
        raise RuntimeError("Audit event could not be saved.")
    return "CAPTURED"
