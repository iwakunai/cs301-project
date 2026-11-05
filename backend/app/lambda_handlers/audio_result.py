"""Validated EventBridge hints through the result queue; exact stored bindings only."""
import json
import os
import re
from . import bootstrap, fixed_mode, queue_arn

log = bootstrap("worker")


def event_name(event, account):
    if (not isinstance(event, dict) or event.get("source") != "aws.transcribe"
            or event.get("detail-type") != "Transcribe Job State Change" or event.get("account") != account
            or event.get("region") != "ap-southeast-1" or not isinstance(event.get("detail"), dict)):
        raise ValueError("Unexpected transcription event.")
    detail = event["detail"]
    name = detail.get("TranscriptionJobName")
    if detail.get("TranscriptionJobStatus") not in {"COMPLETED", "FAILED"} or not isinstance(name, str) or not re.fullmatch(r"crm-[a-f0-9]{64}", name):
        raise ValueError("Unexpected transcription identity or state.")
    return name


def handler(event, context):
    from app import audio_transcribe, audio_provider_jobs
    from app.aws.messaging import identifier
    if fixed_mode(event, "REPAIR_RESULT"):
        return audio_transcribe.repair(context, result=True)
    expected = queue_arn(os.getenv("AWS_QUEUE_URL_AUDIO_RESULT_Q"), "AWS_QUEUE_URL_AUDIO_RESULT_Q")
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
            name = event_name(json.loads(raw), expected.split(":")[4])
            job_id = audio_provider_jobs.by_name(name)
            if job_id:
                audio_transcribe.process(job_id, result=True)
        except Exception:
            failures.append({"itemIdentifier": record["messageId"]})
    return {"batchItemFailures": failures}
