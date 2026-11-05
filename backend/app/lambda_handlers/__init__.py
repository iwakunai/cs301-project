"""Lambda entry points: app.lambda_handlers.<function_id_with_underscores>.handler.

One container image serves all 21 functions; OpenTofu selects the module with
image_config.command. Implemented: the core-audit slice (core, publisher, capture,
audit_writer, auth_worker), the imports slice (manifest, fetch, processor), the channels
slice (email_adapter, wa_adapter), the transcribe workers (audio_start, audio_result), the
reminders-kyc-notify slice (reminder_due, reminder_worker, due_sweep, kyc_worker,
notify_worker, feedback_worker) and the ai slice (ai_worker).
Every other module (doc_start, doc_result) refuses all events.
"""
import json
import logging
import re
import uuid

_QUEUE_URL = re.compile(r"^https://sqs\.(ap-southeast-1)\.amazonaws\.com/(\d{12})/([A-Za-z0-9_-]{1,80})$")


def bootstrap(role):
    """Fail closed before any adapter is used; returns a JSON logger."""
    from app import runtime
    runtime.assert_runtime(role)
    logging.getLogger().setLevel(logging.INFO)
    return logging.getLogger("crm.lambda")


def fixed_mode(event, mode):
    """Scheduler payloads are fixed in OpenTofu; anything else is not a schedule."""
    return isinstance(event, dict) and event == {"mode": mode}


def log_json(logger, **fields):
    logger.info(json.dumps(fields, sort_keys=True))


def queue_arn(url, setting):
    """ARN of the queue a consumer must accept events from, derived from its configured URL."""
    match = _QUEUE_URL.match(url or "")
    if not match:
        raise ValueError(f"{setting} must be a Singapore SQS queue URL.")
    region, account, name = match.groups()
    return f"arn:aws:sqs:{region}:{account}:{name}"


# Fixed namespace for audit event IDs derived from a worker outcome (job or run ID + state).
_AUDIT_EVENT_NAMESPACE = uuid.UUID("6d1f3c2a-4b7e-5a90-8c1d-2e3f4a5b6c7d")


def stable_event_id(*parts):
    """Deterministic canonical UUID for one worker outcome. A retry gives the same ID (insert is
    ON CONFLICT DO NOTHING), and the audit writer can use it as its B10 key, which must be a UUID."""
    return str(uuid.uuid5(_AUDIT_EVENT_NAMESPACE, ":".join(str(p) for p in parts)))
