"""Auth worker: acknowledges and logs queue messages; captures nothing yet.

No Cognito sign-in event source is defined yet (no CloudTrail/EventBridge rule
targets auth-q). Login audit on cloud is the Core fallback: one LOGIN_COMPLETE
event when a cloud_sessions row is first created (app/auth_cloud.py).
"""
from . import bootstrap, log_json

log = bootstrap("worker")


def handler(event, context):
    records = event.get("Records") if isinstance(event, dict) else None
    if not isinstance(records, list):
        raise ValueError("Unrecognised event")
    log_json(log, mode="AUTH_EVENTS_ACKNOWLEDGED", count=len(records), captured=False)
    return {"batchItemFailures": []}
