"""Independent post-operation capture. Failures must not roll back business work."""
import json
import logging
import os
import hashlib
import uuid
import re
from datetime import datetime
from . import db, jobs, records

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


def capture(actor, action, entity_type, entity_id, outcome="SUCCESS", client_id=None, event_id=None, source=None, processing=None, correlation_id=None, reason=None):
    # Preserve the ordinary post-business contract: never fail the committed operation.
    _capture(actor, action, entity_type, entity_id, outcome, client_id, event_id, source, processing, correlation_id, reason)


def capture_confirmed(actor, action, entity_type, entity_id, *, outcome="SUCCESS", client_id=None, event_id=None, reason=None):
    """Confirm atomic audit-event/AUDIT-outbox persistence before an intake refusal ACK.

    False includes an unknown commit outcome: the same stable event ID is reconciled
    on redelivery. This is SQL durability, not delivery to the protected audit bucket.
    """
    return _capture(actor, action, entity_type, entity_id, outcome, client_id, event_id, None, None, None, reason, confirmed=True)


def _capture(actor, action, entity_type, entity_id, outcome, client_id, event_id, source, processing, correlation_id, reason, *, confirmed=False):
    event_id = event_id or str(uuid.uuid4())
    event={"id":event_id,"timestamp":records.now(),"actorUserId":actor["id"],"actorName":actor["name"],"actorRole":actor["role"],"action":action,"entityType":entity_type,"entityId":entity_id,"outcome":outcome,"safeSummary":f"{action.replace('_',' ').title()} · {outcome.lower()}","clientReference":client_id,"ipAddress":"NOT_CAPTURED" if os.getenv("APP_ENV","local")=="aws" else "LOCAL"}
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


def reconcile(limit=50):
    with db.tx() as c:
        rows=c.execute("SELECT r.*,ctx.actor_data FROM revisions r JOIN revision_context ctx ON ctx.id=r.id LEFT JOIN audit_events a ON a.id=r.id WHERE a.id IS NULL AND r.actor_id IS NOT NULL ORDER BY r.created_at LIMIT ?",(limit,)).fetchall()
    for row in rows:
        actor=json.loads(row["actor_data"])
        capture(actor,"RETAINED_REVISION_REPAIRED",row["kind"].upper(),row["entity_id"],event_id=row["id"],source=row)
    return len(rows)


def capture_revisions(ids, action):
    for id in ids:
        with db.tx() as c:
            row=c.execute("SELECT r.*,ctx.actor_data FROM revisions r JOIN revision_context ctx ON ctx.id=r.id WHERE r.id=?",(id,)).fetchone()
        if row:
            source=json.loads(row["after_data"])
            capture(json.loads(row["actor_data"]),action,row["kind"].upper(),row["entity_id"],client_id=source.get("clientId"),event_id=id,source=row)
