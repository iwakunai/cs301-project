"""Trusted release policy with disposable HTTP state; no provider calls."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app import channel_demo
from app.auth import current_user
from app.capabilities import demo_tools_allowed, session_policy
from test_security import security_api, login


@pytest.mark.parametrize("setting", [None, "0", "true", "unknown", ""])
def test_missing_unknown_or_disabled_policy_fails_closed(monkeypatch, setting):
    if setting is None:
        monkeypatch.delenv("CRM_DEMO_TOOLS_ENABLED", raising=False)
    else:
        monkeypatch.setenv("CRM_DEMO_TOOLS_ENABLED", setting)
    assert not demo_tools_allowed({"role": "AGENT"})


@pytest.mark.parametrize("role,allowed", [("AGENT", True), ("ADMIN", False), ("ROOT", False), (None, False)])
def test_explicit_release_opt_in_still_requires_agent(monkeypatch, role, allowed):
    monkeypatch.setenv("CRM_DEMO_TOOLS_ENABLED", "1")
    assert session_policy({"role": role}) == {"capabilities": {"demoTools": allowed, "emailIntake": {"enabled": False}}, "environment": {"syntheticDataOnly": True}}


def test_disabled_endpoint_cannot_be_enabled_by_browser(monkeypatch):
    monkeypatch.setenv("CRM_DEMO_TOOLS_ENABLED", "0")
    app = FastAPI()
    app.include_router(channel_demo.router)
    app.dependency_overrides[current_user] = lambda: {"id": "agent-test", "role": "AGENT"}
    def forbidden(*args, **kwargs):
        raise AssertionError("Disabled demo endpoint must not access clients or providers")
    monkeypatch.setattr(channel_demo, "authorize_client", forbidden)
    with TestClient(app) as client:
        response = client.post("/api/v1/clients/test/channel-demo?demoTools=true", headers={"X-Demo-Tools": "1"},
                               json={"channel": "EMAIL", "title": "Synthetic", "text": "Synthetic message"})
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "DEMO_TOOLS_DISABLED"


def test_session_reports_current_server_policy(security_api, monkeypatch):
    monkeypatch.setenv("CRM_DEMO_TOOLS_ENABLED", "1")
    login(security_api)
    assert security_api.get("/api/v1/auth/session").json()["capabilities"] == {"demoTools": True, "emailIntake": {"enabled": False}}
    monkeypatch.setenv("CRM_DEMO_TOOLS_ENABLED", "0")
    result = security_api.get("/api/v1/auth/session", headers={"X-Demo-Tools": "1"}).json()
    assert result["capabilities"] == {"demoTools": False, "emailIntake": {"enabled": False}}
    assert result["environment"] == {"syntheticDataOnly": True}
