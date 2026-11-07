"""Only authorized review details cross the existing source projection."""
import copy
import json

import pytest

from app import db, records
from app.features import source_view
from test_features import api


@pytest.mark.parametrize("adapter,origin", [("SES_EMAIL_ADAPTER", "RECEIVED_EMAIL"),
    ("STAFF_ENTERED", "STAFF_ENTERED"), ("LOCAL_MIME_ADAPTER", None), (None, None)])
def test_origin_is_server_derived_and_legacy_email_is_not_claimed_received(adapter, origin):
    internal = {"id": "source", "channel": "EMAIL", "intakeAdapter": adapter,
                "captureOrigin": "RECEIVED_EMAIL", "sourceMetadata": {
                    "timestamp": "2026-11-07T00:00:00Z", "sender": "client@example.test",
                    "recipient": "crm@inbox.example.test", "rawObject": {"key": "raw/private", "versionId": "v1"}}}
    before = copy.deepcopy(internal)
    public = source_view(internal)
    assert public.get("captureOrigin") == origin
    assert public["sourceMetadata"] == {"timestamp": "2026-11-07T00:00:00Z"}
    assert "intakeAdapter" not in public
    assert internal == before


def test_refusal_projection_is_bounded_and_drops_paths_controls_and_arbitrary_diagnostics():
    internal = {"id": "source", "attachmentIds": [], "attachmentNotice": "Some attachments were not accepted.",
        "attachmentRefusals": [{"fileName": "folder\\statement\x00.pdf", "code": "UNSUPPORTED_FORMAT", "error": "private error"},
            {"fileName": "../file.pdf", "code": "private provider error"}] * 4}
    public = source_view(internal)
    assert public["attachmentIds"] == []
    assert public["attachmentNotice"] == internal["attachmentNotice"]
    assert len(public["attachmentRefusals"]) == 5
    assert public["attachmentRefusals"][0] == {"fileName": "statement.pdf", "code": "UNSUPPORTED_FORMAT"}
    assert public["attachmentRefusals"][1] == {"fileName": "file.pdf", "code": "ATTACHMENT_REFUSED"}
    assert "private" not in json.dumps(public)


def test_all_refused_details_are_available_to_current_owner_only_without_auto_approval(api):
    with db.tx() as conn:
        records.save(conn, "source", {"id": "email-source", "clientId": "client-1", "channel": "EMAIL",
            "title": "Meeting documents", "rawContent": "Please review my attached document.",
            "sourceMetadata": {"timestamp": "2026-11-07T00:00:00Z", "rawObject": {"key": "raw/private"}},
            "intakeAdapter": "SES_EMAIL_ADAPTER", "aiStatus": "NONE", "version": 1,
            "attachmentIds": [], "attachmentRefusals": [{"fileName": "archive.zip", "code": "UNSUPPORTED_FORMAT"}]}, "client-1")
    path = "/api/v1/clients/client-1/interaction-sources/email-source"
    received = api.get(path)
    assert received.status_code == 200, received.text
    assert received.json()["captureOrigin"] == "RECEIVED_EMAIL"
    assert received.json()["attachmentRefusals"] == [{"fileName": "archive.zip", "code": "UNSUPPORTED_FORMAT"}]
    assert received.json()["aiStatus"] == "NONE"
    assert "rawObject" not in received.json()["sourceMetadata"]
    from app.auth import current_user
    for role, actor_id in [("AGENT", "agent-2"), ("ADMIN", "admin-1"), ("ROOT", "root-1")]:
        api.app.dependency_overrides[current_user] = lambda role=role, actor_id=actor_id: {
            "id": actor_id, "role": role, "status": "ACTIVE"}
        denied = api.get(path)
        assert denied.status_code in {403, 404}
        assert "archive.zip" not in denied.text
