"""Validated raw Textract SNS completion hints through the document result queue."""
import json
import os
import re
from . import bootstrap, fixed_mode, queue_arn

log = bootstrap("worker")


def event_name(event, bucket):
    if not isinstance(event, dict) or event.get("API") != "StartDocumentAnalysis" or event.get("Status") not in {"SUCCEEDED", "FAILED", "PARTIAL_SUCCESS"}:
        raise ValueError("Unexpected OCR completion.")
    job_id, token = event.get("JobId"), event.get("JobTag")
    location = event.get("DocumentLocation", {})
    if (not isinstance(job_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", job_id)
            or not isinstance(token, str) or not re.fullmatch(r"[a-f0-9]{64}", token)
            or not isinstance(location, dict) or location.get("S3Bucket") != bucket):
        raise ValueError("Unexpected OCR identity or source.")
    return token, job_id, location.get("S3ObjectName")


def handler(event, context):
    from app import document_textract, document_provider_jobs
    from app.aws.messaging import identifier
    if fixed_mode(event, "REPAIR_RESULT"):
        return document_textract.repair(context, result=True)
    expected = queue_arn(os.getenv("AWS_QUEUE_URL_DOC_RESULT_Q"), "AWS_QUEUE_URL_DOC_RESULT_Q")
    if not isinstance(event, dict) or set(event) != {"Records"} or not isinstance(event["Records"], list) or not 1 <= len(event["Records"]) <= 10:
        raise ValueError("Expected a bounded SQS event.")
    ids = [identifier(record.get("messageId")) for record in event["Records"] if isinstance(record, dict)]
    if len(ids) != len(event["Records"]) or len(set(ids)) != len(ids):
        raise ValueError("Invalid delivery identities.")
    failures = []
    for record in event["Records"]:
        try:
            if record.get("eventSource") != "aws:sqs" or record.get("eventSourceARN") != expected:
                raise ValueError("Unexpected queue source.")
            raw = record.get("body")
            if not isinstance(raw, str) or len(raw.encode()) > 8192:
                raise ValueError("Completion event exceeds bound.")
            token, provider_id, key = event_name(json.loads(raw), os.environ["AWS_BUCKET_EVIDENCE"])
            job_id = document_provider_jobs.by_token(token, provider_id)
            if job_id:
                from app import db
                with db.tx() as c:
                    row = c.execute("SELECT original_key FROM document_provider_jobs WHERE job_id=?", (job_id,)).fetchone()
                    if row["original_key"] != key:
                        raise ValueError("OCR completion source differs from saved binding.")
                document_textract.process(job_id, result=True)
        except Exception:
            failures.append({"itemIdentifier": record["messageId"]})
    return {"batchItemFailures": failures}
