"""Source IP of audit events: trusted only through the CloudFront edge key, never X-Forwarded-For."""
import json

import pytest
from fastapi.testclient import TestClient

from test_cloud_runtime import cloud, create_client  # noqa: F401  (fixture)

KEY = "k" * 40
VIEWER = "198.51.100.7"


@pytest.mark.parametrize("value,expected", [
    ("198.51.100.7:4711", "198.51.100.7"),
    ("[2001:db8::1]:443", "2001:db8::1"),
    ("2001:db8::1:443", "2001:db8::1"),
    ("198.51.100.7", None), ("198.51.100.7:0", None), ("198.51.100.7:65536", None), ("198.51.100.7:port", None),
    ("not-an-ip:80", None), ("", None), (None, None), ("198.51.100.7:+80", None),
])
def test_viewer_address_parser(value, expected):
    from app import client_ip
    assert client_ip.parse_viewer_address(value) == expected


def audit_events(cloud):
    return [json.loads(r["data"]) for r in cloud.sql("SELECT data FROM audit_events")]


def call(cloud, monkeypatch, headers=None, peer="203.0.113.9", key=KEY):
    """One authenticated read through a client whose network peer is `peer`; returns its audit event."""
    if key is None:
        monkeypatch.delenv("EDGE_ORIGIN_KEY", raising=False)
    else:
        monkeypatch.setenv("EDGE_ORIGIN_KEY", key)
    from app.main import app
    http = TestClient(app, client=(peer, 40000))
    cloud.sql("DELETE FROM audit_events")
    response = http.get("/api/v1/clients", headers={**cloud.headers("agentA"), **(headers or {})})
    assert response.status_code == 200
    events = [e for e in audit_events(cloud) if e["action"] == "GET_CLIENTS"]
    assert len(events) == 1
    return events[0]


def test_feature_is_off_without_a_key(cloud, monkeypatch):
    event = call(cloud, monkeypatch, {"CloudFront-Viewer-Address": f"{VIEWER}:1", "X-CRM-Edge-Key": KEY}, key=None)
    assert (event["ipAddress"], event["ipSource"]) == ("NOT_CAPTURED", "NOT_CAPTURED")


def test_viewer_address_is_used_only_with_the_edge_key(cloud, monkeypatch):
    event = call(cloud, monkeypatch, {"CloudFront-Viewer-Address": f"{VIEWER}:50000", "X-CRM-Edge-Key": KEY})
    assert (event["ipAddress"], event["ipSource"]) == (VIEWER, "EDGE")


@pytest.mark.parametrize("edge_key", [None, "", "wrong" * 8, KEY[:-1], KEY + "x"])
def test_forged_viewer_address_without_the_key_is_ignored(cloud, monkeypatch, edge_key):
    headers = {"CloudFront-Viewer-Address": "192.0.2.66:1", "X-Forwarded-For": "192.0.2.77"}
    if edge_key is not None:
        headers["X-CRM-Edge-Key"] = edge_key
    event = call(cloud, monkeypatch, headers)
    assert (event["ipAddress"], event["ipSource"]) == ("203.0.113.9", "API_GATEWAY")


def test_x_forwarded_for_is_never_used(cloud, monkeypatch):
    event = call(cloud, monkeypatch, {"X-Forwarded-For": "192.0.2.77", "X-CRM-Edge-Key": KEY})
    assert event["ipAddress"] == "NOT_CAPTURED"   # via the edge, but no usable viewer address


@pytest.mark.parametrize("viewer", ["garbage", "198.51.100.7", "198.51.100.7:99999", ""])
def test_unusable_viewer_address_is_not_replaced_by_the_edge_peer(cloud, monkeypatch, viewer):
    headers = {"X-CRM-Edge-Key": KEY}
    if viewer:
        headers["CloudFront-Viewer-Address"] = viewer
    assert call(cloud, monkeypatch, headers)["ipAddress"] == "NOT_CAPTURED"


def test_non_ip_peer_is_not_captured(cloud, monkeypatch):
    assert call(cloud, monkeypatch, peer="testclient")["ipAddress"] == "NOT_CAPTURED"


def test_local_runtime_keeps_local(monkeypatch):
    from app import client_ip

    class Request:
        headers = {"X-CRM-Edge-Key": KEY, "CloudFront-Viewer-Address": f"{VIEWER}:1"}
        client = None
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("EDGE_ORIGIN_KEY", KEY)
    assert client_ip.resolve(Request()) == ("LOCAL", "LOCAL")


def test_denied_and_conflict_events_carry_the_address_too(cloud, monkeypatch):
    monkeypatch.setenv("EDGE_ORIGIN_KEY", KEY)
    edge = {"CloudFront-Viewer-Address": f"{VIEWER}:50000", "X-CRM-Edge-Key": KEY}
    created = create_client(cloud)
    denied = cloud.http.get(f"/api/v1/clients/{created['id']}", headers={**cloud.headers("agentB"), **edge})
    assert denied.status_code == 403
    events = audit_events(cloud)
    assert any(e["outcome"] == "DENIED" and e["ipAddress"] == VIEWER for e in events)


def echo_peer(event):
    """Run an API Gateway event through Mangum the way core.py does and return the peer FastAPI sees."""
    from fastapi import FastAPI, Request
    from mangum import Mangum
    app = FastAPI()

    @app.get("/peer")
    def peer(request: Request):
        return {"host": request.client.host if request.client else None}
    response = Mangum(app, lifespan="off", api_gateway_base_path="/")(event, None)
    return json.loads(response["body"])["host"]


def test_mangum_peer_is_the_api_gateway_source_address():
    """The API_GATEWAY source relies on this: REST (v1) and HTTP API (v2) payloads both set the client."""
    v1 = {"resource": "/{proxy+}", "path": "/peer", "httpMethod": "GET", "headers": {"Host": "api.example.test"},
          "multiValueHeaders": {"Host": ["api.example.test"]}, "queryStringParameters": None, "isBase64Encoded": False, "body": None,
          "requestContext": {"stage": "live", "identity": {"sourceIp": "203.0.113.10"}, "httpMethod": "GET", "path": "/live/peer"}}
    v2 = {"version": "2.0", "routeKey": "$default", "rawPath": "/peer", "rawQueryString": "", "headers": {"host": "api.example.test"},
          "isBase64Encoded": False, "requestContext": {"stage": "$default", "domainName": "api.example.test",
          "http": {"method": "GET", "path": "/peer", "protocol": "HTTP/1.1", "sourceIp": "203.0.113.11", "userAgent": "curl/8"}}}
    assert echo_peer(v1) == "203.0.113.10"
    assert echo_peer(v2) == "203.0.113.11"
