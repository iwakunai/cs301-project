"""Synthetic directory/identity regressions; cloud harness is not Aurora acceptance."""
import asyncio
import json
import sqlite3
from types import SimpleNamespace

import pytest
from app import records, db
from app.aws.data_api import _safe_sdk_error, DuplicateKey
from test_cloud_runtime import cloud, create_client  # noqa: F401
from test_security import security_api, login, owned_client, profile  # noqa: F401


def test_cloud_directory_search_by_name_and_literal_wildcards(cloud):
    created = create_client(cloud)
    for query, expected in [("Ada", [created["id"]]), ("no-such-client", []), ("%", []), ("_", [])]:
        result = cloud.http.get("/api/v1/clients", params={"search": query}, headers=cloud.headers("agentA"))
        assert result.status_code == 200, result.text
        assert [row["id"] for row in result.json()["items"]] == expected


@pytest.mark.parametrize("field", ["email", "phone"])
@pytest.mark.parametrize("operation", ["create", "update"])
def test_duplicate_identity_reports_field_without_disclosing_retained_client(security_api, field, operation):
    headers = login(security_api)
    own = owned_client()
    duplicate = owned_client(other=operation == "update")
    if operation == "create":
        response = security_api.post("/api/v1/clients", json=profile(**{field: duplicate[field]}), headers=headers)
    else:
        response = security_api.patch(f"/api/v1/clients/{own['id']}",
            json={field: duplicate[field], "expectedVersion": own["version"]}, headers=headers)
    assert response.status_code == 409, response.text
    assert response.json()["detail"]["code"] == f"DUPLICATE_{field.upper()}"
    assert response.json()["detail"]["message"] == f"A retained client already uses this {field}."
    assert duplicate[field] not in response.text
    assert duplicate["id"] not in response.text
    with db.tx() as conn:
        current = records.load(conn, "client", own["id"])
        assert current[field] == own[field]
        assert current["version"] == own["version"]


@pytest.mark.parametrize("field", ["email", "phone"])
@pytest.mark.parametrize("engine", ["sqlite", "postgres", "data-api"])
def test_safe_duplicate_mapping_covers_driver_and_data_api_constraint_errors(field, engine):
    from app.main import duplicate_error
    constraint = f"client_identities_{field}_key"
    if engine == "sqlite":
        error = sqlite3.IntegrityError(f"UNIQUE constraint failed: client_identities.{field}")
    elif engine == "postgres":
        error = RuntimeError("sensitive@example.test")
        error.diag = SimpleNamespace(constraint_name=constraint)
    else:
        provider = RuntimeError()
        provider.response = {"Error": {"Code": "DatabaseErrorException", "Message":
            f'ERROR: duplicate key value violates unique constraint "{constraint}"; Key contains sensitive@example.test'}}
        error = _safe_sdk_error("Data API statement failed.", provider)
        assert isinstance(error, DuplicateKey)
        assert error.identity_field == field
        assert "sensitive@example.test" not in str(error)
    response = asyncio.run(duplicate_error(None, error))
    detail = json.loads(response.body)["detail"]
    assert detail["code"] == f"DUPLICATE_{field.upper()}"
    assert detail["fields"] == [field]
    assert "sensitive@example.test" not in response.body.decode()
    assert constraint not in response.body.decode()


def test_unrelated_unique_constraint_keeps_generic_error():
    from app.main import duplicate_error
    error = RuntimeError("sensitive@example.test")
    error.diag = SimpleNamespace(constraint_name="unrelated_email_key")
    response = asyncio.run(duplicate_error(None, error))
    assert json.loads(response.body)["detail"]["code"] == "DUPLICATE_IDENTITY"
