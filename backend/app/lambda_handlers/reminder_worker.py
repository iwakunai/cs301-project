"""Reminder Worker (F2 follow-ups): reminder-q consumer, one in-app reminder per REMINDER job.

Rechecks the current owner, task version and status after queue delay (features.execute_job):
a completed, cancelled, edited or reassigned task is suppressed, never reminded. The reminder ID
is derived from the task ID and version, so a redelivery cannot create a second reminder. In-app
only: no client contact and no email.
"""
import os

from . import _jobs, bootstrap, queue_arn

log = bootstrap("worker")

SERVICE = {"id": "reminder-worker", "name": "Reminder worker", "role": "SERVICE"}
LEASE_SECONDS = 90   # past the 60 s function timeout, inside the 360 s queue visibility


def _work(job):
    from app import db, features
    with db.tx() as c:
        _jobs.still_claimed(c, job)
        result = _jobs.prior_result(c, job)
        if result is None:
            result = features.execute_job(c, job)
        return _jobs.complete(c, job, result)


def process_one(job_id, now=None):
    return _jobs.run(job_id, kind="REMINDER", service=SERVICE, lease_seconds=LEASE_SECONDS, work=_work,
                     failure_message="Reminder processing failed; review the task state.", now=now)


def handler(event, context):
    from app.aws.messaging import process_sqs_batch
    return process_sqs_batch(event, expected_queue_arn=queue_arn(os.getenv("AWS_QUEUE_URL_REMINDER_Q"), "AWS_QUEUE_URL_REMINDER_Q"),
                             allowed_kinds={"REMINDER"}, process=lambda kind, job_id: process_one(job_id))
