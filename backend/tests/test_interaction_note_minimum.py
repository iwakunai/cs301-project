"""Staff note word boundary; isolated HTTP/storage tests, no providers."""
import pytest

from app import db, records
from test_features import api


@pytest.mark.parametrize("content", ["   ", "one", "one two three four five six seven",
                                     "  one\ttwo\nthree four five six seven  "])
def test_short_note_rejected_without_source_or_job(api, content):
    with db.tx() as conn:
        before = conn.execute("SELECT count(*) AS n FROM jobs").fetchone()["n"]
    response = api.post("/api/v1/clients/client-1/interaction-sources", json={
        "channel": "INTERNAL_NOTE", "title": "Account review", "rawContent": content})
    assert response.status_code == 422
    if content.strip():
        assert response.json()["detail"]["code"] == "NOTE_TOO_SHORT"
    with db.tx() as conn:
        assert not records.list_records(conn, "source", "client-1")
        assert conn.execute("SELECT count(*) AS n FROM jobs").fetchone()["n"] == before


@pytest.mark.parametrize("channel", ["INTERNAL_NOTE", "IN_PERSON", "EMAIL", "WHATSAPP_MESSAGE"])
@pytest.mark.parametrize("content", ["Please review the account details before our meeting.",
                                     "  Please\treview\nthe account details before our meeting.  "])
def test_exactly_eight_words_saved_unapproved_with_original_internal_spacing(api, channel, content):
    response = api.post("/api/v1/clients/client-1/interaction-sources", json={
        "channel": channel, "title": "Account review", "rawContent": content})
    assert response.status_code == 201, response.text
    assert response.json()["rawContent"] == content.strip()
    assert response.json()["aiStatus"] == "NONE"
    with db.tx() as conn:
        assert not records.list_records(conn, "approved", "client-1")
        assert not records.list_records(conn, "task", "client-1")


def test_short_note_still_checks_client_ownership(api):
    response = api.post("/api/v1/clients/client-2/interaction-sources", json={
        "channel": "INTERNAL_NOTE", "title": "Account review", "rawContent": "Short note"})
    assert response.status_code == 403
