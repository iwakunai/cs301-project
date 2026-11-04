"""Lambda entry points: app.lambda_handlers.<function_id_with_underscores>.handler.

One container image serves all 21 functions; OpenTofu selects the module with
image_config.command. Implemented: the core-audit slice (core, publisher, capture,
audit_writer, auth_worker) and the imports slice (manifest, fetch, processor).
Every other module refuses all events.
"""
import json
import logging
import re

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
