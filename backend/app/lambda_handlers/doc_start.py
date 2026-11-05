"""DOCUMENT queue references and exact scheduled start repair."""
import os
from . import bootstrap, fixed_mode, queue_arn

log = bootstrap("worker")


def handler(event, context):
    from app import document_textract
    from app.aws.messaging import process_sqs_batch
    if fixed_mode(event, "REPAIR_START"):
        return document_textract.repair(context)
    return process_sqs_batch(event, expected_queue_arn=queue_arn(os.getenv("AWS_QUEUE_URL_DOC_Q"), "AWS_QUEUE_URL_DOC_Q"),
        allowed_kinds={"DOCUMENT"}, process=lambda kind, job_id: document_textract.process(job_id))
