"""Core: every FastAPI route via API Gateway, plus the trusted LIFECYCLE_REPAIR schedule.

The envelope is classified before any body is read. An API Gateway event whose
JSON body says {"mode":"LIFECYCLE_REPAIR"} is still an HTTP request and goes to
FastAPI, where no route accepts it. A browser can never select a Scheduler mode.
"""
from . import bootstrap, fixed_mode, log_json

log = bootstrap("core")

from mangum import Mangum  # noqa: E402  (after the runtime guard)
from app.main import app  # noqa: E402

# lifespan off: the local seed/DDL lifespan must never run on cloud.
_http = Mangum(app, lifespan="off", api_gateway_base_path="/")


def _is_apigw(event):
    return (isinstance(event, dict) and isinstance(event.get("requestContext"), dict)
            and ("httpMethod" in event or "routeKey" in event))


def lifecycle_repair():
    from app import auth_cloud
    result = auth_cloud.lifecycle_repair()
    log_json(log, mode="LIFECYCLE_REPAIR", **result)
    return result


def handler(event, context):
    if _is_apigw(event):
        return _http(event, context)
    if fixed_mode(event, "LIFECYCLE_REPAIR"):
        return lifecycle_repair()
    raise ValueError("Unrecognised event")
