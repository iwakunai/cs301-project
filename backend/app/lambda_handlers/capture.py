"""Capture: asynchronous REVISION capture (audit.capture_revision) and the scheduled REPAIR (audit.reconcile).

Core invokes this function (Event) once per saved revision after the business transaction, passing references
only. Reads, denials and failures are still captured in-process by Core, and the AUTH_CHECKPOINT path is not
implemented yet. REPAIR re-creates events for revisions that have none, leaving very recent ones to their invoke.
"""
import uuid

from . import bootstrap, fixed_mode, log_json

log = bootstrap("worker")

REPAIR_MIN_AGE_SECONDS = 300
_REVISION_KEYS = {"schemaVersion", "eventId", "sourceKind", "sourceId"}


def _revision_reference(event):
    """The revision ID of a well-formed REVISION invoke; ValueError for anything else."""
    if not isinstance(event, dict) or set(event) != _REVISION_KEYS or event["schemaVersion"] != 1:
        raise ValueError("Unrecognised event")
    if event["sourceKind"] != "REVISION":
        raise ValueError("Unsupported audit source")
    ids = []
    for key in ("eventId", "sourceId"):
        try:
            ids.append(str(uuid.UUID(event[key])))
        except (AttributeError, TypeError, ValueError):
            raise ValueError("Unrecognised event")
    if ids[0] != ids[1] or ids[0] != event["sourceId"]:
        raise ValueError("Unrecognised event")
    return ids[0]


def handler(event, context):
    if fixed_mode(event, "REPAIR"):
        from app import audit
        repaired = audit.reconcile(limit=50, min_age_seconds=REPAIR_MIN_AGE_SECONDS)
        log_json(log, mode="REPAIR", repaired=repaired)
        return {"repaired": repaired}
    revision_id = _revision_reference(event)
    from app import audit
    result = audit.capture_revision(revision_id)
    log_json(log, mode="REVISION", revisionId=revision_id, result=result)
    return {"result": result}
