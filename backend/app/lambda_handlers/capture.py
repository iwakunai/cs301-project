"""Capture: scheduled REPAIR only (audit.reconcile).

Core still captures every outcome in-process after the business transaction
(app/main.py). This repairs revisions whose in-process capture failed. The
REVISION / AUTH_CHECKPOINT asynchronous invoke path is not implemented yet.
"""
from . import bootstrap, fixed_mode, log_json

log = bootstrap("worker")


def handler(event, context):
    if not fixed_mode(event, "REPAIR"):
        raise ValueError("Unrecognised event")
    from app import audit
    repaired = audit.reconcile(limit=50)
    log_json(log, mode="REPAIR", repaired=repaired)
    return {"repaired": repaired}
