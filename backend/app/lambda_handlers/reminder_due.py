"""Due Reminder (schedule reminder-due, daily 00:00 Asia/Singapore, fixed payload {"mode": "SWEEP"}).

Finds follow-up tasks due today or earlier (Singapore calendar day) that are open, have in-app
reminders on and an active owner, and enqueues one REMINDER job per task version. A dispatch
marker per task version makes a repeated sweep enqueue nothing new. The publisher sends the jobs
to reminder-q. No per-task timer or Lambda. Bounded to 200 tasks per run.
"""
from . import _sweep, bootstrap, fixed_mode, log_json

log = bootstrap("worker")

SERVICE = {"id": "reminder-due", "name": "Due reminder sweep", "role": "SERVICE"}


def handler(event, context):
    if not fixed_mode(event, "SWEEP"):
        raise ValueError("Unrecognised event")
    result = _sweep.sweep(SERVICE, reminders=True, kyc_reviews=False)
    log_json(log, mode="SWEEP", sweep="reminders", **result)
    return result
