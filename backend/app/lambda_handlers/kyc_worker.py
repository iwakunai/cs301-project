"""KYC Worker (F6): kyc-q consumer, opens one periodic KYC review cycle per KYC_REVIEW job.

Rechecks the current owner, the completed review's version and its saved next review date
(features.execute_job). If they still match, the review moves to IN_REVIEW with a fresh risk
assessment and one HIGH-priority in-app task for the Agent; the task ID is derived from the client
and cycle version, so a redelivery cannot add a second task. No client email and no bank action:
the Agent decides whether to contact the client, through Core.
"""
import os

from . import _jobs, bootstrap, queue_arn

log = bootstrap("worker")

SERVICE = {"id": "kyc-worker", "name": "KYC worker", "role": "SERVICE"}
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
    return _jobs.run(job_id, kind="KYC_REVIEW", service=SERVICE, lease_seconds=LEASE_SECONDS, work=_work,
                     failure_message="KYC review processing failed; review the KYC state.", now=now)


def handler(event, context):
    from app.aws.messaging import process_sqs_batch
    return process_sqs_batch(event, expected_queue_arn=queue_arn(os.getenv("AWS_QUEUE_URL_KYC_Q"), "AWS_QUEUE_URL_KYC_Q"),
                             allowed_kinds={"KYC_REVIEW"}, process=lambda kind, job_id: process_one(job_id))
