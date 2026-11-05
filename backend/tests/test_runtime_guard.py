"""Cloud startup refuses local adapters, fixture credentials and incomplete cloud config."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app import runtime

ACCOUNT = "123456789012"
GOOD = {"APP_ENV": "aws", "AWS_ADAPTERS_ENABLED": "1",
        "AURORA_CLUSTER_ARN": f"arn:aws:rds:ap-southeast-1:{ACCOUNT}:cluster:crm",
        "AURORA_SECRET_ARN": f"arn:aws:secretsmanager:ap-southeast-1:{ACCOUNT}:secret:crm",
        "AURORA_DATABASE": "crm", "COGNITO_USER_POOL_ID": "ap-southeast-1_DemoPool",
        "COGNITO_CLIENT_ID": "democlient", "AUTH_ALLOWED_ORIGINS": "https://crm.example.test",
        "AWS_LAMBDA_FUNCTION_NAME": "crm-dev-core"}


@pytest.fixture
def env(monkeypatch, tmp_path):
    for name in list(os.environ):
        if name in runtime.LOCAL_ONLY or name.startswith(("SMTP_", "AURORA_", "COGNITO_")) or name in GOOD:
            monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(runtime, "FIXTURES", tmp_path / "fixtures")
    for name, value in GOOD.items():
        monkeypatch.setenv(name, value)
    return monkeypatch


def test_clean_cloud_and_clean_local(env):
    assert runtime.assert_runtime("core") == "aws"
    env.setenv("APP_ENV", "local")
    env.delenv("AWS_LAMBDA_FUNCTION_NAME")
    assert runtime.assert_runtime("core") == "local"


def test_ai_worker_needs_its_model(env):
    env.delenv("BEDROCK_MODEL_ARN", raising=False)
    assert runtime.assert_runtime("worker") == "aws"
    with pytest.raises(runtime.UnsafeRuntime, match="BEDROCK_MODEL_ARN is required"):
        runtime.assert_runtime("ai")
    env.setenv("BEDROCK_MODEL_ARN", "arn:aws:bedrock:ap-southeast-1::foundation-model/example.model-v1:0")
    assert runtime.assert_runtime("ai") == "aws"


def test_workers_do_not_need_cognito(env):
    for name in ("COGNITO_USER_POOL_ID", "COGNITO_CLIENT_ID", "AUTH_ALLOWED_ORIGINS"):
        env.delenv(name)
    assert runtime.assert_runtime("worker") == "aws"
    with pytest.raises(runtime.UnsafeRuntime, match="COGNITO_USER_POOL_ID is required"):
        runtime.assert_runtime("core")


@pytest.mark.parametrize("name,value", [
    ("DATABASE_URL", "postgresql://crm:crm@postgres/crm"), ("SQLITE_PATH", "/tmp/crm.db"),
    ("OBJECT_ROOT", "/data/objects"), ("OLLAMA_URL", "http://ollama:11434"), ("AI_PROVIDER", "OLLAMA"),
    ("AUTH_KEY_FILE", "/data/auth.key"), ("SMTP_HOST", "mailpit"), ("SMTP_PORT", "1025"),
    ("CRM_DEMO_TOOLS_ENABLED", "1"), ("SEED_PROFILE", "demo"), ("LOCAL_CHANNEL_SECRET", "x"),
])
def test_local_adapters_are_refused(env, name, value):
    env.setenv(name, value)
    with pytest.raises(runtime.UnsafeRuntime, match=name):
        runtime.assert_runtime("core")


@pytest.mark.parametrize("name,value", [
    ("AWS_ADAPTERS_ENABLED", "0"), ("AURORA_CLUSTER_ARN", ""), ("AURORA_DATABASE", ""),
    ("AUTH_ALLOWED_ORIGINS", "http://crm.example.test"), ("AUTH_ALLOWED_ORIGINS", "https://a.test,http://localhost:3000"),
    ("AUTH_ALLOWED_ORIGINS", "https://crm.example.test/path"),
])
def test_incomplete_cloud_configuration_is_refused(env, name, value):
    env.setenv(name, value)
    with pytest.raises(runtime.UnsafeRuntime):
        runtime.assert_runtime("core")


def test_fixture_credentials_in_image_are_refused(env, tmp_path):
    (tmp_path / "fixtures").mkdir()
    (tmp_path / "fixtures" / "demo-seed.json").write_text("{}")
    with pytest.raises(runtime.UnsafeRuntime, match="fixture seed files"):
        runtime.assert_runtime("core")


@pytest.mark.parametrize("app_env", ["local", "staging", ""])
def test_lambda_without_aws_mode_is_refused(env, app_env):
    env.setenv("APP_ENV", app_env)
    with pytest.raises(runtime.UnsafeRuntime, match="Lambda requires APP_ENV=aws"):
        runtime.assert_runtime("core")


def test_error_text_names_settings_never_values(env):
    env.setenv("DATABASE_URL", "postgresql://user:SuperSecret@db/crm")
    with pytest.raises(runtime.UnsafeRuntime) as raised:
        runtime.assert_runtime("core")
    assert "SuperSecret" not in str(raised.value)


def test_main_import_refuses_unsafe_cloud_process():
    env = {**{k: v for k, v in os.environ.items() if k not in GOOD}, **GOOD, "DATABASE_URL": "postgresql://x/y"}
    result = subprocess.run([sys.executable, "-c", "import app.main"], env=env, capture_output=True, text=True,
                            cwd=Path(__file__).resolve().parents[1])
    assert result.returncode != 0 and "Cloud startup refused" in result.stderr and "DATABASE_URL" in result.stderr
