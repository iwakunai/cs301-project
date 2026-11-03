"""Lambda entry points: app.lambda_handlers.<function_id_with_underscores>.handler.

One container image serves all 21 functions; OpenTofu selects the module with
image_config.command. Only the core-audit slice is implemented (core, publisher,
capture, audit_writer, auth_worker). Every other module refuses all events.
"""
import json
import logging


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
