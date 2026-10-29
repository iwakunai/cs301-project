"""Independent attack/regression checks for the expanded local boundary."""
import base64
from email.message import EmailMessage
import hashlib
import hmac
import json
import time

from fastapi.testclient import TestClient
from test_features import api
from test_security import security_api, login
from app import db, records


def counts_and_objects():
    from app import storage
    with db.tx() as conn:
        counts = {table: conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"] for table in ("uploads", "jobs", "outbox")}
    files = sorted(path.name for path in (storage.ROOT / "originals").glob("*") if path.is_file())
    return counts, files


def test_mock_signing_endpoint_rejects_unauthenticated_or_wrong_dispatch_key(monkeypatch):
    from app.source import app
    monkeypatch.setenv("LOCAL_MOCK_DISPATCH_KEY", "private-dispatch-test-key-with-at-least-32-characters")
    with TestClient(app) as source:
        for headers in ({}, {"X-Mock-Send-Key": "forged"}, {"Content-Type": "text/plain"}):
            response = source.post("/mock-whatsapp/send", content=b'{"clientId":"known-client"}', headers=headers)
            assert response.status_code == 403


def test_exact_mime_attachment_replay_preserves_original_jobs_and_lineage(api):
    message = EmailMessage()
    message["From"] = "synthetic@example.test"
    message["To"] = "agent@synthetic.example"
    message["Subject"] = "Synthetic private attachment"
    message["Message-ID"] = "<independent-mime-replay@synthetic.example>"
    message.set_content("Please review this synthetic evidence.")
    message.add_attachment(b"%PDF-1.4\nSynthetic domain-test bytes\n%%EOF", maintype="application", subtype="pdf", filename="synthetic.pdf")
    message.get_payload()[-1]["X-Document-Type"] = "PASSPORT"
    payload = {"mime": message.as_string()}
    path = "/api/v1/clients/client-1/email-intake"
    first = api.post(path, json=payload)
    assert first.status_code == 201, first.text
    before = counts_and_objects()
    second = api.post(path, json=payload)
    assert second.status_code == 201, second.text
    assert second.json()["id"] == first.json()["id"]
    assert second.json()["attachmentIds"] == first.json()["attachmentIds"]
    assert counts_and_objects() == before


def test_signed_channel_replay_and_claimed_client_binding(api, monkeypatch):
    secret = "independent-channel-signature-secret-at-least-32-characters"
    monkeypatch.setenv("LOCAL_CHANNEL_SECRET", secret)
    body = {"clientId": "client-1", "messageId": "independent-wa-attachment-replay",
            "sender": "+6581234567", "text": "Please review the attached synthetic identity.",
            "attachments": [{"fileName": "synthetic.pdf", "mimeType": "application/pdf", "documentType": "PASSPORT",
                              "dataBase64": base64.b64encode(b"%PDF-1.4\nSynthetic test bytes\n%%EOF").decode()}]}

    def signed(value, timestamp=None):
        raw = json.dumps(value).encode()
        stamp = timestamp or str(int(time.time()))
        headers = {"Content-Type": "application/json", "X-Channel-Timestamp": stamp,
                   "X-Channel-Signature": hmac.new(secret.encode(), stamp.encode() + b"." + raw, hashlib.sha256).hexdigest()}
        return api.post("/api/v1/channels/mock-whatsapp", content=raw, headers=headers)

    first = signed(body)
    assert first.status_code == 201, first.text
    before = counts_and_objects()
    second = signed(body)
    assert second.status_code == 201, second.text
    assert second.json()["attachmentIds"] == first.json()["attachmentIds"]
    assert counts_and_objects() == before
    assert signed({**body, "text": "Changed content with reused message identity"}).status_code == 409
    assert signed({**body, "clientId": "client-2", "messageId": "forged-client"}).status_code == 403
    assert signed({**body, "messageId": "stale-event"}, str(int(time.time()) - 600)).status_code == 401


def test_agent_cannot_request_any_staff_recovery(security_api):
    csrf = login(security_api, "AGENT")
    for target in ("usr-agent-01", "usr-agent-02", "usr-admin-01", "usr-root-01"):
        assert security_api.post(f"/api/v1/users/{target}/password-recovery", headers=csrf).status_code in {403, 404}
    with db.tx() as conn:
        assert conn.execute("SELECT COUNT(*) AS n FROM password_resets").fetchone()["n"] == 0


def test_staff_recovery_single_use_throttling_and_session_revocation(security_api):
    from app.auth import totp, verify_password
    csrf = login(security_api, "ADMIN")
    target = "usr-agent-01"
    assert security_api.post(f"/api/v1/users/{target}/password-recovery", headers=csrf).status_code == 200
    with db.tx() as conn:
        queued = next(json.loads(row["payload"]) for row in conn.execute("SELECT payload FROM jobs WHERE kind='STAFF_RECOVERY'").fetchall())
        conn.execute("INSERT INTO sessions(digest,user_id,csrf,expires_at) VALUES(?,?,?,?)", ("synthetic-retained-session", target, "synthetic-csrf", int(time.time()) + 300))
    reset = {"token": queued["token"], "password": "ChangedSynthetic!301", "totp": "not-an-otp"}
    # Shape rejection cannot consume a genuine capability.
    assert security_api.post("/api/v1/auth/reset-password", json=reset).status_code == 422
    reset["totp"] = totp()
    response = security_api.post("/api/v1/auth/reset-password", json=reset)
    assert response.status_code == 200, response.text
    assert security_api.post("/api/v1/auth/reset-password", json=reset).status_code == 400
    with db.tx() as conn:
        assert conn.execute("SELECT COUNT(*) AS n FROM sessions WHERE user_id=?", (target,)).fetchone()["n"] == 0
        stored = conn.execute("SELECT password_hash FROM credentials WHERE user_id=?", (target,)).fetchone()["password_hash"]
        assert verify_password(reset["password"], stored)
        assert not verify_password("LocalOnly!301", stored)
