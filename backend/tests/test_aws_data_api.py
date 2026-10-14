"""Offline Data API contract checks; no Aurora/IAM/query-engine acceptance."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import boto3
from botocore.config import Config
from botocore.exceptions import ReadTimeoutError
from botocore.stub import Stubber
import pytest

from app.aws.common import CloudConfigurationError
from app.aws.data_api import CommitOutcomeUnknown, DataAPI, DataAPIError, identifier


CLUSTER = "arn:aws:rds:ap-southeast-1:123456789012:cluster:synthetic-crm"
SECRET = "arn:aws:secretsmanager:ap-southeast-1:123456789012:secret:synthetic-db-abcdef"
CREDENTIALS = {"resourceArn": CLUSTER, "secretArn": SECRET}
TX = {**CREDENTIALS, "transactionId": "synthetic-tx"}


@pytest.fixture(autouse=True)
def no_aws_network(monkeypatch):
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    monkeypatch.delenv("AWS_ADAPTERS_ENABLED", raising=False)

    def blocked(*args, **kwargs):
        raise AssertionError("Offline Data API tests must never access a service endpoint")

    monkeypatch.setattr("botocore.endpoint.Endpoint.make_request", blocked)


@pytest.fixture
def api():
    client = boto3.client("rds-data", region_name="ap-southeast-1",
                          aws_access_key_id="synthetic", aws_secret_access_key="synthetic",
                          config=Config(retries={"total_max_attempts": 1}))
    stub = Stubber(client)
    with stub:
        yield DataAPI(CLUSTER, SECRET, "crm", client=client), stub
        stub.assert_no_pending_responses()


def begin(stub):
    stub.add_response("begin_transaction", {"transactionId": "synthetic-tx"},
                      {**CREDENTIALS, "database": "crm"})


def commit(stub):
    stub.add_response("commit_transaction", {"transactionStatus": "Transaction Committed"}, TX)


def rollback(stub):
    stub.add_response("rollback_transaction", {"transactionStatus": "Rollback Complete"}, TX)


def request(sql, parameters=None):
    return {**TX, "database": "crm", "sql": sql, "parameters": parameters or [],
            "includeResultMetadata": True, "continueAfterTimeout": False,
            "resultSetOptions": {"decimalReturnType": "STRING", "longReturnType": "LONG"}}


def test_typed_values_exact_named_sdk_contract_and_metadata_cursor(api):
    adapter, stub = api
    begin(stub)
    sql = "INSERT INTO sample VALUES (:amount,:when,:day,:nothing,:flag,:count,:ratio,:blob,:json,:id) RETURNING amount"
    params = [
        {"name": "amount", "value": {"stringValue": "12345678901234567890.0100"}, "typeHint": "DECIMAL"},
        {"name": "when", "value": {"stringValue": "2026-12-14 01:02:03.456789"}, "typeHint": "TIMESTAMP"},
        {"name": "day", "value": {"stringValue": "2026-12-14"}, "typeHint": "DATE"},
        {"name": "nothing", "value": {"isNull": True}},
        {"name": "flag", "value": {"booleanValue": True}},
        {"name": "count", "value": {"longValue": 9}},
        {"name": "ratio", "value": {"doubleValue": 0.5}},
        {"name": "blob", "value": {"blobValue": b"synthetic"}},
        {"name": "json", "value": {"stringValue": '{"values":[1,null]}'}, "typeHint": "JSON"},
        {"name": "id", "value": {"stringValue": "00000000-0000-0000-0000-000000000001"}, "typeHint": "UUID"},
    ]
    stub.add_response("execute_statement", {
        "columnMetadata": [{"name": "amount", "typeName": "numeric"}],
        "records": [[{"stringValue": "12345678901234567890.0100"}]],
        "numberOfRecordsUpdated": 1}, request(sql, params))
    commit(stub)
    with adapter.transaction() as tx:
        result = tx.execute(sql, {
            "amount": Decimal("12345678901234567890.0100"),
            "when": datetime(2026, 12, 14, 9, 2, 3, 456789, timezone(timedelta(hours=8))),
            "day": date(2026, 12, 14), "nothing": None, "flag": True, "count": 9,
            "ratio": 0.5, "blob": b"synthetic", "json": {"values": [1, None]},
            "id": UUID(int=1),
        })
        assert result.columns == ("amount",)
        assert result.fetchone() == {"amount": Decimal("12345678901234567890.0100")}
        assert result.rowcount == 1
        assert result.fetchone() is None
        assert result.fetchall() == []
    assert tx.state == "COMMITTED"
    with pytest.raises(DataAPIError, match="not active"):
        tx.execute("SELECT 1 LIMIT 1")


def test_result_json_timestamp_null_blob_and_cursor_consumption(api):
    adapter, stub = api
    begin(stub)
    sql = "SELECT facts, stamp, day, secret, absent, flag FROM sample LIMIT 2"
    stub.add_response("execute_statement", {
        "columnMetadata": [
            {"name": "facts", "typeName": "jsonb"}, {"name": "stamp", "typeName": "timestamp"},
            {"name": "day", "typeName": "date"}, {"name": "secret", "typeName": "bytea"},
            {"name": "absent", "typeName": "text"}, {"name": "flag", "typeName": "bool"}],
        "records": [[{"stringValue": '{"money":1.01}'}, {"stringValue": "2026-12-14 01:02:03"},
                     {"stringValue": "2026-12-14"}, {"blobValue": b"bytes"},
                     {"isNull": True}, {"booleanValue": False}]]}, request(sql))
    commit(stub)
    with adapter.transaction() as tx:
        rows = tx.execute(sql).fetchall()
        assert rows == [{"facts": {"money": Decimal("1.01")},
                         "stamp": datetime(2026, 12, 14, 1, 2, 3, tzinfo=timezone.utc),
                         "day": date(2026, 12, 14), "secret": b"bytes", "absent": None, "flag": False}]


@pytest.mark.parametrize("sql,parameters", [
    ("SELECT data FROM records WHERE id=?", ("id",)),
    ("SELECT data FROM records WHERE id=%s", ("id",)),
    ("DELETE FROM records; SELECT 1", {}),
    ("CREATE TABLE unsafe (id INT)", {}),
    ("SELECT :id LIMIT 1", ("id",)),
    ("SELECT :id LIMIT 1", {"bad-name": 1}),
    ("SELECT :id LIMIT 1", {"id": datetime(2026, 12, 14)}),
    ("SELECT :id LIMIT 1", {"id": Decimal("NaN")}),
    ("SELECT :id LIMIT 1", {"id": float("inf")}),
    ("SELECT :id LIMIT 1", {"id": 2 ** 63}),
    ("SELECT :id LIMIT 1", {"id": {"unsupported": Decimal("1.00")}}),
    ("SELECT :id LIMIT 1", {"id": object()}),
    ("SELECT :id LIMIT 1", {"id": "x" * (512 * 1024)}),
])
def test_invalid_sql_and_parameters_fail_before_execute(api, sql, parameters):
    adapter, stub = api
    begin(stub)
    rollback(stub)
    with pytest.raises((DataAPIError, CloudConfigurationError)):
        with adapter.transaction() as tx:
            tx.execute(sql, parameters)
    assert tx.state == "ROLLED_BACK"


def test_statement_failure_rolls_back_and_is_not_retried(api):
    adapter, stub = api
    begin(stub)
    sql = "UPDATE sample SET status=:status WHERE id=:id"
    params = [{"name": "status", "value": {"stringValue": "READY"}},
              {"name": "id", "value": {"stringValue": "synthetic-job"}}]
    stub.add_client_error("execute_statement", "DatabaseErrorException", "PII-SENTINEL: SQL and values must not escape",
                          expected_params=request(sql, params))
    rollback(stub)
    with pytest.raises(DataAPIError) as error:
        with adapter.transaction() as tx:
            tx.execute(sql, {"status": "READY", "id": "synthetic-job"})
    assert error.value.code == "DatabaseErrorException"
    assert error.value.http_status == 400
    assert "PII-SENTINEL" not in str(error.value)
    assert error.value.__cause__ is None and error.value.__suppress_context__
    assert tx.state == "ROLLED_BACK"


def test_swallowed_statement_failure_cannot_commit(api):
    adapter, stub = api
    begin(stub)
    stub.add_client_error("execute_statement", "DatabaseErrorException", "Synthetic error",
                          expected_params=request("SELECT 1 LIMIT 1"))
    rollback(stub)
    with pytest.raises(DataAPIError, match="commit is forbidden"):
        with adapter.transaction() as tx:
            try:
                tx.execute("SELECT 1 LIMIT 1")
            except DataAPIError:
                pass
    assert tx.state == "ROLLED_BACK"


def test_original_business_error_survives_failed_rollback(api):
    adapter, stub = api
    begin(stub)
    stub.add_client_error("rollback_transaction", "ServiceUnavailableError", "Synthetic outage",
                          expected_params=TX)
    original = ValueError("Synthetic business failure")
    with pytest.raises(ValueError) as error:
        with adapter.transaction() as tx:
            raise original
    assert error.value is original
    assert tx.state == "UNKNOWN"
    assert "rollback failed" in error.value.__notes__[0]


def test_keyboard_interrupt_still_rolls_back(api):
    adapter, stub = api
    begin(stub)
    rollback(stub)
    with pytest.raises(KeyboardInterrupt):
        with adapter.transaction() as tx:
            raise KeyboardInterrupt()
    assert tx.state == "ROLLED_BACK"


def test_commit_error_is_unknown_with_no_retry_or_blind_rollback(api):
    adapter, stub = api
    begin(stub)
    stub.add_client_error("commit_transaction", "ServiceUnavailableError", "Synthetic outage",
                          expected_params=TX)
    with pytest.raises(CommitOutcomeUnknown) as error:
        with adapter.transaction() as tx:
            pass
    assert error.value.code == "ServiceUnavailableError"
    assert error.value.__cause__ is None and error.value.__suppress_context__
    assert tx.state == "UNKNOWN"
    with pytest.raises(DataAPIError):
        tx.rollback()


def test_lost_commit_response_is_unknown(api, monkeypatch):
    adapter, stub = api
    begin(stub)

    def timeout(**kwargs):
        assert kwargs == TX
        raise ReadTimeoutError(endpoint_url="https://rds-data.ap-southeast-1.amazonaws.com")

    monkeypatch.setattr(adapter.client, "commit_transaction", timeout)
    with pytest.raises(CommitOutcomeUnknown) as error:
        with adapter.transaction() as tx:
            pass
    assert error.value.code == "ReadTimeoutError"
    assert error.value.__cause__ is None and error.value.__suppress_context__
    assert tx.state == "UNKNOWN"


@pytest.mark.parametrize("response", [{}, {"transactionStatus": "Unknown"}])
def test_commit_without_explicit_success_is_unknown(api, response):
    adapter, stub = api
    begin(stub)
    stub.add_response("commit_transaction", response, TX)
    with pytest.raises(CommitOutcomeUnknown):
        with adapter.transaction() as tx:
            pass
    assert tx.state == "UNKNOWN"


@pytest.mark.parametrize("response,match", [
    ({"records": [[{"longValue": 1}], [{"longValue": 2}]],
      "columnMetadata": [{"name": "value"}]}, "row limit"),
    ({"records": [[{"stringValue": "x" * 2048}]],
      "columnMetadata": [{"name": "value"}]}, "byte limit"),
    ({"records": [[{"longValue": 1}, {"longValue": 2}]],
      "columnMetadata": [{"name": "value"}, {"name": "value"}]}, "distinct"),
    ({"records": [[{"longValue": 1}]], "columnMetadata": []}, "disagree"),
    ({"records": [[{"arrayValue": {"longValues": [1]}}]],
      "columnMetadata": [{"name": "value"}]}, "Unsupported"),
    ({"records": [[{"doubleValue": 1.01}]],
      "columnMetadata": [{"name": "value", "typeName": "numeric"}]}, "precise"),
])
def test_bounded_and_unambiguous_results_roll_back(api, response, match):
    adapter, stub = api
    adapter.max_rows, adapter.max_response_bytes = 1, 1024
    begin(stub)
    stub.add_response("execute_statement", response, request("SELECT value FROM sample LIMIT 2"))
    rollback(stub)
    with pytest.raises(DataAPIError, match=match):
        with adapter.transaction() as tx:
            tx.execute("SELECT value FROM sample LIMIT 2")
    assert tx.state == "ROLLED_BACK"


@pytest.mark.parametrize("cluster,secret,database", [
    (CLUSTER.replace("ap-southeast-1", "us-east-1"), SECRET, "crm"),
    (CLUSTER.replace("cluster:", "db:"), SECRET, "crm"),
    (CLUSTER, SECRET.replace("123456789012", "999999999999"), "crm"),
    (CLUSTER, SECRET, "crm;DROP TABLE records"),
    ("", "", ""),
])
def test_invalid_config_fails_before_sdk_creation(cluster, secret, database):
    with pytest.raises(CloudConfigurationError):
        DataAPI(cluster, secret, database)


def test_live_factory_requires_explicit_opt_in():
    with pytest.raises(CloudConfigurationError, match="disabled"):
        DataAPI(CLUSTER, SECRET, "crm")


def test_from_env_is_explicit_and_identifier_is_not_sql_interpolation(api, monkeypatch):
    adapter, _ = api
    monkeypatch.setenv("AURORA_CLUSTER_ARN", CLUSTER)
    monkeypatch.setenv("AURORA_SECRET_ARN", SECRET)
    monkeypatch.setenv("AURORA_DATABASE", "crm")
    configured = DataAPI.from_env(client=adapter.client)
    assert configured.database == "crm"
    assert identifier("records") == "records"
    with pytest.raises(CloudConfigurationError):
        identifier("public.records")
