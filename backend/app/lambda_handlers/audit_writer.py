"""Audit writer: audit-q consumer that copies each SQL audit event to the protected bucket (B10).

Per job: load audit_events.data, conditional create (If-None-Match: *) with SSE-KMS and
a SHA-256 checksum, then record the delivery receipt. An existing object with a
different digest is a conflict, never an overwrite. Any failure raises, so the
message is reported in batchItemFailures and retried, then dead-lettered.

Key: audit/<yyyy>/<mm>/<eventId> (no extension; S3PrivateObjects binds keys to UUIDs).
"""
import json
import os
import re
import time
from datetime import datetime

from . import bootstrap

log = bootstrap("worker")

_QUEUE_URL = re.compile(r"^https://sqs\.(ap-southeast-1)\.amazonaws\.com/(\d{12})/([A-Za-z0-9_-]{1,80})$")


def queue_arn(url):
    match = _QUEUE_URL.match(url or "")
    if not match:
        raise ValueError("AWS_QUEUE_URL_AUDIT_Q must be a Singapore SQS queue URL.")
    region, account, name = match.groups()
    return f"arn:aws:sqs:{region}:{account}:{name}"


def store_for(timestamp):
    from app.aws.storage import S3PrivateObjects
    stamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    return S3PrivateObjects(os.getenv("AWS_BUCKET_AUDIT_S3", ""), f"audit/{stamp:%Y}/{stamp:%m}/",
                            os.getenv("AWS_KMS_KEY_ARN", ""))


def write_one(job_id, store_factory=store_for):
    from app import db, records
    with db.tx() as c:
        job = c.execute("SELECT kind,payload FROM jobs WHERE id=?", (job_id,)).fetchone()
        if not job or job["kind"] != "AUDIT":
            raise ValueError("Audit job not found.")
        event_id = json.loads(job["payload"])["eventId"]
        delivered = c.execute("SELECT event_id FROM audit_deliveries WHERE event_id=?", (event_id,)).fetchone()
        event = None if delivered else c.execute("SELECT data,timestamp FROM audit_events WHERE id=?", (event_id,)).fetchone()
    if not delivered:
        if not event:
            raise ValueError("Audit event not found.")
        store = store_factory(event["timestamp"])
        # write_once raises ObjectIntegrityError if an existing object's digest differs.
        receipt = store.write_once(event_id, event["data"].encode("utf-8"))
        with db.tx() as c:
            c.execute("INSERT INTO audit_deliveries(event_id,bucket,object_key,version_id,sha256,delivered_at) "
                      "VALUES(?,?,?,?,?,?) ON CONFLICT(event_id) DO NOTHING",
                      (event_id, store.bucket, receipt["key"], receipt["versionId"], receipt["sha256"], int(time.time())))
    with db.tx() as c:
        c.execute("UPDATE jobs SET status='COMPLETED',updated_at=? WHERE id=? AND status<>'COMPLETED'",
                  (records.now(), job_id))
    return event_id


def handler(event, context):
    from app.aws.messaging import process_sqs_batch
    return process_sqs_batch(event, expected_queue_arn=queue_arn(os.getenv("AWS_QUEUE_URL_AUDIT_Q")),
                             allowed_kinds={"AUDIT"}, process=lambda kind, job_id: write_one(job_id))
