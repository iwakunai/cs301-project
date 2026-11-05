"""Startup guard: one explicit runtime, never a mix of local and cloud adapters.

APP_ENV=local (and not inside Lambda) keeps the Compose/SQLite behaviour.
APP_ENV=aws requires the cloud adapters' configuration and refuses to start if any
local adapter, local provider or seeded fixture credential is present. Every other
combination (for example a Lambda with APP_ENV=local) is refused.
"""
import os
from pathlib import Path
from urllib.parse import urlsplit

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"

# Local adapters/providers that must never be configured on cloud.
LOCAL_ONLY = ("DATABASE_URL", "SQLITE_PATH", "OBJECT_ROOT", "OLLAMA_URL", "OLLAMA_MODEL", "AI_PROVIDER",
              "AUTH_KEY_FILE", "SOURCE_URL", "SOURCE_PUBLIC_URL", "WHISPER_MODEL", "MODEL_CACHE",
              "TEST_DATABASE_URL", "SEED_PROFILE", "LOCAL_MOCK_DISPATCH_KEY", "LOCAL_CHANNEL_SECRET",
              "CRM_INGRESS_URL", "PG_POOL_SIZE")
COMMON_REQUIRED = ("AURORA_CLUSTER_ARN", "AURORA_SECRET_ARN", "AURORA_DATABASE")
CORE_REQUIRED = ("COGNITO_USER_POOL_ID", "COGNITO_CLIENT_ID", "AUTH_ALLOWED_ORIGINS")


class UnsafeRuntime(RuntimeError):
    """Configuration names only; never values."""


def mode():
    return os.getenv("APP_ENV", "local")


def is_cloud():
    return mode() == "aws"


def _https_origins(value):
    origins = [o.strip() for o in value.split(",") if o.strip()]
    if not origins:
        return False
    for origin in origins:
        parts = urlsplit(origin)
        if parts.scheme != "https" or not parts.netloc or parts.path not in {"", "/"} or parts.query or parts.fragment:
            return False
    return True


def assert_runtime(role="core"):
    """Raise UnsafeRuntime unless the process is cleanly local or cleanly cloud."""
    env, in_lambda = mode(), bool(os.getenv("AWS_LAMBDA_FUNCTION_NAME"))
    if env == "local" and not in_lambda:
        return "local"
    if env != "aws":
        raise UnsafeRuntime("Lambda requires APP_ENV=aws; local fixture identity/storage/providers cannot launch on AWS.")
    problems = []
    if os.getenv("AWS_ADAPTERS_ENABLED") != "1":
        problems.append("AWS_ADAPTERS_ENABLED must be 1")
    # "source" is the Manifest Lambda: the mock bank's export side, with no CRM database (Flow C).
    required = () if role == "source" else COMMON_REQUIRED + (CORE_REQUIRED if role == "core" else ())
    if role == "source":
        problems += [f"{name} must not reach the source function" for name in COMMON_REQUIRED if os.getenv(name)]
    problems += [f"{name} is required" for name in required if not os.getenv(name)]
    # The AI worker's model; whether it is approved is checked per job against the code allowlist
    # (app.aws.providers.APPROVED_BEDROCK_MODELS), so a bad model fails the job and frees its source.
    if role == "ai" and not os.getenv("BEDROCK_MODEL_ARN"):
        problems.append("BEDROCK_MODEL_ARN is required")
    if role == "core" and os.getenv("AUTH_ALLOWED_ORIGINS") and not _https_origins(os.getenv("AUTH_ALLOWED_ORIGINS")):
        problems.append("AUTH_ALLOWED_ORIGINS must list https:// origins only")
    problems += [f"{name} is a local adapter setting" for name in LOCAL_ONLY if os.getenv(name)]
    problems += [f"{name} is a local mail setting" for name in sorted(os.environ) if name.startswith("SMTP_")]
    if os.getenv("CRM_DEMO_TOOLS_ENABLED", "0") == "1":
        problems.append("CRM_DEMO_TOOLS_ENABLED must not be enabled on cloud")
    if FIXTURES.exists() and any(FIXTURES.glob("*seed*.json")):
        problems.append("fixture seed files (local credentials) are present in the image")
    if problems:
        raise UnsafeRuntime("Cloud startup refused: " + "; ".join(problems) + ".")
    return "aws"
