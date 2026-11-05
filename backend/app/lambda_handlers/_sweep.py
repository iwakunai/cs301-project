"""Shared body of the two daily schedules (reminder-due and due-sweep).

Each runs one half of features.sweep_due under a SERVICE actor, so KYC expiry changes keep
their revision provenance, then captures those revisions for the independent audit.
"""
from . import _jobs


def sweep(service, *, reminders, kyc_reviews, at=None):
    from app import db, features, records
    context = {"actor": service, "revisions": []}
    token = records.request_context.set(context)
    try:
        with db.tx() as c:
            return features.sweep_due(c, at, reminders=reminders, kyc_reviews=kyc_reviews)
    finally:
        records.request_context.reset(token)
        _jobs.capture_revisions(context, "SCHEDULED_STATE_RETAINED")
