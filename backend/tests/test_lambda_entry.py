"""Lambda entry contract: envelope classified before any body; fixed Scheduler modes; disabled slices refuse."""
import importlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from test_cloud_runtime import cloud, cloud_env  # noqa: F401  (fixture)

BACKEND = Path(__file__).resolve().parents[1]
EVENTS = BACKEND / "tests" / "events"
DAY1 = {"core", "publisher", "capture", "audit_writer", "auth_worker"}
IMPORTS = {"manifest", "fetch", "processor"}
CHANNELS = {"email_adapter", "wa_adapter"}
REMINDERS_KYC_NOTIFY = {"reminder_due", "reminder_worker", "due_sweep", "kyc_worker", "notify_worker", "feedback_worker"}
IMPLEMENTED = DAY1 | IMPORTS | CHANNELS | {"audio_start", "audio_result"} | REMINDERS_KYC_NOTIFY | {"ai_worker", "doc_start", "doc_result"}
FUNCTIONS = DAY1 | {"manifest", "fetch", "processor", "email_adapter", "wa_adapter", "audio_start", "audio_result",
                    "doc_start", "doc_result", "ai_worker", "reminder_due", "reminder_worker", "due_sweep", "kyc_worker",
                    "notify_worker", "feedback_worker"}


def event(name):
    return json.loads((EVENTS / name).read_text())


def test_every_manifest_function_has_a_handler_module():
    present = {p.stem for p in (BACKEND / "app" / "lambda_handlers").glob("*.py") if not p.stem.startswith("_")}
    assert present == FUNCTIONS and len(FUNCTIONS) == 21


@pytest.mark.parametrize("name", sorted(FUNCTIONS - IMPLEMENTED))
def test_disabled_slices_refuse_every_event(name):
    module = importlib.import_module(f"app.lambda_handlers.{name}")
    with pytest.raises(NotImplementedError, match="slice not enabled"):
        module.handler({"mode": "SWEEP"}, None)


def test_api_gateway_event_is_served_by_fastapi(cloud):
    from app.lambda_handlers import core
    response = core.handler(event("apigw-health.json"), None)
    assert response["statusCode"] == 200 and json.loads(response["body"])["environment"] == "aws"


def test_mode_in_http_body_never_selects_scheduler_entry(cloud, monkeypatch):
    from app.lambda_handlers import core
    monkeypatch.setattr(core, "lifecycle_repair", lambda: pytest.fail("HTTP body selected a Scheduler mode"))
    response = core.handler(event("apigw-mode-in-body.json"), None)
    assert response["statusCode"] == 401   # an ordinary HTTP request without a bearer token


def test_exact_scheduler_payload_runs_lifecycle_repair(cloud):
    from app.lambda_handlers import core
    assert set(core.handler({"mode": "LIFECYCLE_REPAIR"}, None)) == {"prunedSessions", "identitiesDisabled", "identityFailures"}


@pytest.mark.parametrize("payload", [
    {"mode": "LIFECYCLE_REPAIR", "extra": 1}, {"mode": "lifecycle_repair"}, {"mode": "PUBLISH"}, {}, [], "LIFECYCLE_REPAIR",
    {"Records": []},
])
def test_unrecognised_core_events_are_refused(cloud, payload):
    from app.lambda_handlers import core
    with pytest.raises(ValueError, match="Unrecognised event"):
        core.handler(payload, None)


@pytest.mark.parametrize("module,mode", [("publisher", "PUBLISH"), ("capture", "REPAIR"), ("fetch", "DAILY_IMPORT"), ("doc_start", "REPAIR_START"), ("doc_result", "REPAIR_RESULT")])
def test_worker_modes_are_exact(cloud, module, mode):
    handler = importlib.import_module(f"app.lambda_handlers.{module}").handler
    for wrong in ({"mode": mode + "X"}, {"mode": mode, "x": 1}, event("apigw-health.json")):
        with pytest.raises(ValueError):
            handler(wrong, None)


def test_capture_repair_reconciles_missing_audit(cloud):
    from app.lambda_handlers import capture
    assert capture.handler({"mode": "REPAIR"}, None) == {"repaired": 0}


def test_auth_worker_acknowledges_without_capturing(cloud):
    from app.lambda_handlers import auth_worker
    assert auth_worker.handler({"Records": [{"messageId": "m1"}]}, None) == {"batchItemFailures": []}
    with pytest.raises(ValueError):
        auth_worker.handler({"mode": "REPAIR"}, None)


def test_audit_writer_rejects_http_and_foreign_queue_events(cloud, monkeypatch):
    from app.lambda_handlers import audit_writer
    monkeypatch.setenv("AWS_QUEUE_URL_AUDIT_Q", "https://sqs.ap-southeast-1.amazonaws.com/123456789012/crm-dev-audit-q")
    with pytest.raises(ValueError):
        audit_writer.handler(event("apigw-health.json"), None)
    foreign = {"Records": [{"messageId": "m1", "eventSource": "aws:sqs", "body": json.dumps({"schemaVersion": 1, "kind": "AUDIT", "jobId": "j1"}),
                            "eventSourceARN": "arn:aws:sqs:ap-southeast-1:123456789012:other-q"}]}
    assert audit_writer.handler(foreign, None) == {"batchItemFailures": [{"itemIdentifier": "m1"}]}


def test_lambda_image_imports_without_local_heavy_dependencies(tmp_path):
    """requirements-lambda.txt omits these; app.lambda_handlers.core must still import."""
    script = (
        "import sys, importlib.abc\n"
        "blocked={'PIL','pypdfium2','faster_whisper','psycopg','psycopg_pool','uvicorn'}\n"
        "class B(importlib.abc.MetaPathFinder):\n"
        "    def find_spec(self, name, path, target=None):\n"
        "        if name.split('.')[0] in blocked: raise ImportError(name)\n"
        "sys.meta_path.insert(0, B())\n"
        "from app import runtime\n"
        f"runtime.FIXTURES = __import__('pathlib').Path({str(tmp_path)!r})\n"
        "import app.lambda_handlers.{modules}\n"
        "print('ok')\n")
    keep = {k: v for k, v in os.environ.items() if k not in {"DATABASE_URL", "SQLITE_PATH", "OBJECT_ROOT"}}
    database = {"AURORA_CLUSTER_ARN", "AURORA_SECRET_ARN", "AURORA_DATABASE"}
    # The Manifest Lambda gets no Aurora settings (foundation backend_env no_database), so it loads on its own.
    for modules, env in (("core, app.lambda_handlers.publisher, app.lambda_handlers.audit_writer, "
                          "app.lambda_handlers.fetch, app.lambda_handlers.processor, app.lambda_handlers.email_adapter, "
                          "app.lambda_handlers.wa_adapter, app.features", cloud_env()),
                         ("manifest", {k: v for k, v in cloud_env().items() if k not in database}),
                         ("ai_worker", {**cloud_env(), "BEDROCK_MODEL_ARN": "arn:aws:bedrock:ap-southeast-1::foundation-model/example.model-v1:0"})):
        result = subprocess.run([sys.executable, "-c", script.replace("{modules}", modules)], env={**keep, **env},
                                cwd=BACKEND, capture_output=True, text=True)
        assert result.returncode == 0 and result.stdout.strip() == "ok", result.stderr[-2000:]


def test_channel_adapters_reject_foreign_envelopes(cloud, monkeypatch):
    from app.lambda_handlers import email_adapter, wa_adapter
    monkeypatch.setenv("AWS_QUEUE_URL_MIME_Q", "https://sqs.ap-southeast-1.amazonaws.com/123456789012/crm-prod-mime-q")
    monkeypatch.setenv("AWS_BUCKET_MIME", "crm-prod-mime")
    for payload in ({"mode": "SWEEP"}, event("apigw-health.json")):
        with pytest.raises(ValueError):
            email_adapter.handler(payload, None)
    foreign = {"Records": [{"messageId": "m1", "eventSource": "aws:sqs", "body": "{}",
                            "eventSourceARN": "arn:aws:sqs:ap-southeast-1:123456789012:other-q"}]}
    assert email_adapter.handler(foreign, None) == {"batchItemFailures": [{"itemIdentifier": "m1"}]}
    for payload in ({"mode": "SWEEP"}, {"Records": []}):
        with pytest.raises(ValueError):
            wa_adapter.handler(payload, None)
