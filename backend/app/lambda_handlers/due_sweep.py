"""KYC DueSweep (schedule kyc-due, daily 00:00 Asia/Singapore, fixed payload {"mode": "SWEEP"}).

Two saved-date checks, CRM state only (no bank action):
- a COMPLETED review whose next review date has arrived -> one KYC_REVIEW job per review version
  and date (dispatch marker), for kyc-worker to open the next cycle;
- an IN_REVIEW case whose anchored response deadline has passed, with no actual client response
  and not on HOLD -> EXPIRED (expected-version save). Never revived automatically.
Bounded to 200 reviews per run.
"""
from . import _sweep, bootstrap, fixed_mode, log_json

log = bootstrap("worker")

SERVICE = {"id": "due-sweep", "name": "KYC due sweep", "role": "SERVICE"}


def handler(event, context):
    if not fixed_mode(event, "SWEEP"):
        raise ValueError("Unrecognised event")
    result = _sweep.sweep(SERVICE, reminders=False, kyc_reviews=True)
    log_json(log, mode="SWEEP", sweep="kyc", **result)
    return result
