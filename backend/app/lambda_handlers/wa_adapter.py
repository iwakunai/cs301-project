"""wa-adapter (diagram F4.1): the signed WhatsApp test webhook, POST /api/v1/channels/whatsapp.

D-CH3: no Meta integration. An operator signs a JSON payload with the channel_signing secret
(M10): X-Channel-Timestamp (Unix seconds, within ±300 s) and X-Channel-Signature =
hex HMAC-SHA256(key, timestamp + "." + raw body). Same checks and codes as the local
/channels/mock-whatsapp route: signature over the exact raw bytes, schema, phone binding through
the UNIQUE approved projection, current ACTIVE Agent owner, Message-ID replay with different
bytes refused (409). Media is refused with 422 in this slice; wa-adapter has no bucket access.

Until the secret has a value of at least 32 characters, every request gets 503.
API Gateway's Cognito authorizer does not cover this route (auth NONE); the HMAC is the gate.
"""
import base64
import json
import logging
import os
import time

from . import bootstrap

log = bootstrap("worker")

SERVICE = {"id": "SYSTEM:WA_ADAPTER", "name": "Signed WhatsApp adapter", "role": "SYSTEM"}
ADAPTER = "SIGNED_WEBHOOK"
PATH = "/api/v1/channels/whatsapp"
SECRET_TTL_SECONDS = 300
_secret = {"value": None, "until": 0}


def signing_key(client=None, now=None):
    """GetSecretValue, cached for five minutes so a rotated key takes effect without a deploy."""
    now = time.time() if now is None else now
    if _secret["value"] is not None and now < _secret["until"]:
        return _secret["value"]
    from app.aws.common import make_client
    name = os.getenv("CHANNEL_SIGNING_SECRET_NAME", "")
    if not name:
        return ""
    try:
        value = (client or make_client("secretsmanager", read_timeout=5)).get_secret_value(SecretId=name).get("SecretString", "")
    except Exception as error:
        # An empty container (no value set yet) is ResourceNotFoundException: not configured.
        if getattr(error, "response", {}).get("Error", {}).get("Code") == "ResourceNotFoundException":
            return ""
        raise
    _secret.update(value=value, until=now + SECRET_TTL_SECONDS)
    return value


def _response(status, body):
    return {"statusCode": status, "body": json.dumps(body),
            "headers": {"Content-Type": "application/json", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}}


def _headers(event):
    return {str(k).lower(): v for k, v in (event.get("headers") or {}).items() if isinstance(v, str)}


def _raw_body(event):
    from app import channels
    from app.errors import fail
    body = event.get("body")
    if body is None:
        return b""
    if not isinstance(body, str) or len(body) > channels.MAX_SIGNED_BODY * 2:
        fail(413, "CHANNEL_TOO_LARGE", "Channel payload exceeds its bound.")
    raw = base64.b64decode(body, validate=True) if event.get("isBase64Encoded") else body.encode("utf-8")
    if len(raw) > channels.MAX_SIGNED_BODY:
        fail(413, "CHANNEL_TOO_LARGE", "Channel payload exceeds its bound.")
    return raw


def _audit(revisions, outcome, entity_id=None, client_id=None):
    from app import audit
    try:
        if outcome == "SUCCESS" and revisions:
            audit.capture_revisions(revisions, "CHANNEL_SOURCE_INGESTED")
        elif outcome != "SUCCESS":
            audit.capture(SERVICE, "CHANNEL_SOURCE_INGESTED", "INTERACTION", entity_id or "whatsapp", outcome=outcome, client_id=client_id)
    except Exception:
        logging.getLogger("crm.audit").error("WhatsApp adapter audit unavailable; outcome preserved")


def handle(event, *, key_source=signing_key, now=None):
    from fastapi import HTTPException
    from app import channels, db, features, records
    if event.get("httpMethod") != "POST" or PATH not in (event.get("resource"), event.get("path")):
        return _response(404, {"detail": {"code": "NOT_FOUND", "message": "Not found."}})
    headers, verified, context = _headers(event), False, {"actor": SERVICE, "revisions": []}
    token = records.request_context.set(context)
    try:
        try:
            secret = key_source()
        except Exception as error:
            # Type and AWS error code only: never the message, which could echo request details.
            code = getattr(error, "response", {}).get("Error", {}).get("Code", "")
            logging.getLogger("crm.lambda").error("Channel signing key unavailable (%s%s)",
                                                  type(error).__name__, f" {code}" if code else "")
            secret = ""
        channels.require_secret(secret)
        stamp = headers.get("x-channel-timestamp", "")
        channels.check_timestamp(stamp, now)
        raw = _raw_body(event)
        channels.check_signature(secret, stamp, raw, headers.get("x-channel-signature", ""))
        verified = True
        body = features.signed_message(raw)
        records.actor_id.set(SERVICE["id"])
        with db.tx() as conn:
            result = features.ingest_whatsapp(conn, body, raw, ADAPTER, attachments_allowed=False)
    except HTTPException as error:
        # Before the signature is verified nothing is trusted enough to audit (as locally).
        if verified:
            _audit([], "DENIED" if error.status_code in {401, 403} else "CONFLICT" if error.status_code == 409 else "FAILED")
        return _response(error.status_code, {"detail": error.detail})
    except ValueError:
        return _response(400, {"detail": {"code": "INVALID_CHANNEL_PAYLOAD", "message": "Malformed channel request."}})
    finally:
        records.request_context.reset(token)
    _audit(context["revisions"], "SUCCESS")
    return _response(201, features.source_view(result))


def handler(event, context):
    if not (isinstance(event, dict) and isinstance(event.get("requestContext"), dict) and "httpMethod" in event):
        raise ValueError("Expected an API Gateway REST proxy event.")
    return handle(event)
