"""AUDIO references from the start queue; fixed scheduled recovery."""
import os
from . import bootstrap, fixed_mode, queue_arn

log = bootstrap("worker")


def handler(event, context):
    from app import audio_transcribe
    from app.aws.messaging import process_sqs_batch
    if fixed_mode(event, "REPAIR_START"):
        return audio_transcribe.repair(context)
    return process_sqs_batch(event, expected_queue_arn=queue_arn(os.getenv("AWS_QUEUE_URL_AUDIO_Q"), "AWS_QUEUE_URL_AUDIO_Q"),
        allowed_kinds={"AUDIO"}, process=lambda kind, job_id: audio_transcribe.process(job_id))
