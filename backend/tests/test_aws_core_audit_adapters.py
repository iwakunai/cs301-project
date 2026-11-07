"""Offline Stubber checks for core-audit adapter additions: DuplicateKey, Cognito staff admin, migrations."""
import boto3
import pytest
from botocore.config import Config
from botocore.stub import ANY, Stubber

from app.aws.cognito_admin import CognitoStaffAdmin, StaffIdentityError
from app.aws.data_api import DataAPI, DataAPIError, DuplicateKey

CLUSTER = "arn:aws:rds:ap-southeast-1:123456789012:cluster:synthetic-crm"
SECRET = "arn:aws:secretsmanager:ap-southeast-1:123456789012:secret:synthetic-db-abcdef"
POOL = "ap-southeast-1_DemoPool"
SUB = "10d3fc24-9b11-42e0-b852-b9eab411e302"


def stubbed(service):
    client = boto3.client(service, region_name="ap-southeast-1", aws_access_key_id="synthetic",
                          aws_secret_access_key="synthetic", config=Config(retries={"total_max_attempts": 1}))
    return client, Stubber(client)


@pytest.mark.parametrize("message,expected", [
    ('ERROR: duplicate key value violates unique constraint "client_identities_email_key"', DuplicateKey),
    ("ERROR: relation does not exist", DataAPIError),
])
def test_unique_violation_is_classified_without_keeping_provider_text(message, expected):
    client, stub = stubbed("rds-data")
    stub.add_response("begin_transaction", {"transactionId": "tx"}, {"resourceArn": CLUSTER, "secretArn": SECRET, "database": "crm"})
    stub.add_client_error("execute_statement", "BadRequestException", message, 400)
    stub.add_response("rollback_transaction", {"transactionStatus": "Rollback Complete"},
                      {"resourceArn": CLUSTER, "secretArn": SECRET, "transactionId": "tx"})
    with stub:
        with pytest.raises(DataAPIError) as raised:
            with DataAPI(CLUSTER, SECRET, "crm", client=client).transaction() as tx:
                tx.execute("INSERT INTO t(a) VALUES(:a)", {"a": "x"})
    assert type(raised.value) is expected
    assert "client_identities" not in str(raised.value) and raised.value.code == "BadRequestException"
    assert raised.value.sqlstate_class == ("UNIQUE_VIOLATION" if expected is DuplicateKey else None)


@pytest.mark.parametrize("message,sqlstate", [
    ("ERROR: syntax error at or near \"x\"\n  Position: 8; SQLState: 42601", "42601"),
    ("ERROR: bad value SQLState: 99999 in row sensitive-client-value; SQLState: 22P02", "22P02"),
    ("ERROR: SQLState: 99999 quoted from a row, sensitive-client-value", None),
    ("Timeout waiting for the database", None),
])
def test_only_a_trailing_sqlstate_reaches_the_log(message, sqlstate, caplog):
    import asyncio
    from app.main import data_api_error
    client, stub = stubbed("rds-data")
    stub.add_response("begin_transaction", {"transactionId": "tx"}, {"resourceArn": CLUSTER, "secretArn": SECRET, "database": "crm"})
    stub.add_client_error("execute_statement", "DatabaseErrorException", message, 400)
    stub.add_response("rollback_transaction", {"transactionStatus": "Rollback Complete"},
                      {"resourceArn": CLUSTER, "secretArn": SECRET, "transactionId": "tx"})
    with stub:
        with pytest.raises(DataAPIError) as raised:
            with DataAPI(CLUSTER, SECRET, "crm", client=client).transaction() as tx:
                tx.execute("SELECT 1")
    assert raised.value.sqlstate == sqlstate
    with caplog.at_level("ERROR", logger="crm"):
        response = asyncio.run(data_api_error(None, raised.value))
    assert response.status_code == 500 and b"SQLState" not in response.body and b"sensitive" not in response.body
    assert f"Data API failure [DatabaseErrorException] sqlstate={sqlstate or 'none'}" in caplog.text
    assert "sensitive" not in caplog.text and "syntax error" not in caplog.text and "99999" not in caplog.text


def created_user(email):
    return {"User": {"Username": SUB, "Attributes": [{"Name": "sub", "Value": SUB}, {"Name": "email", "Value": email}]}}


def test_create_sends_temporary_password_by_email_and_returns_sub():
    client, stub = stubbed("cognito-idp")
    stub.add_response("admin_create_user", created_user("new.agent@example.test"), {
        "UserPoolId": POOL, "Username": "new.agent@example.test", "DesiredDeliveryMediums": ["EMAIL"],
        "UserAttributes": [{"Name": "email", "Value": "new.agent@example.test"},
                           {"Name": "email_verified", "Value": "true"}, {"Name": "name", "Value": "New Agent"}]})
    with stub:
        assert CognitoStaffAdmin(POOL, client=client).create(" New.Agent@example.test ", "New Agent") == SUB


@pytest.mark.parametrize("email,unmapped,reused", [
    ("new.agent@example.test", True, True),      # retry after SQL commit failed: reuse
    ("new.agent@example.test", False, False),    # already mapped to staff: duplicate
    ("other@example.test", True, False),         # different email on the existing user: duplicate
])
def test_existing_username_is_reused_only_when_unmapped_and_matching(email, unmapped, reused):
    client, stub = stubbed("cognito-idp")
    stub.add_client_error("admin_create_user", "UsernameExistsException", "exists", 400)
    stub.add_response("admin_get_user", {"Username": SUB, "UserAttributes": [{"Name": "sub", "Value": SUB},
                                                                           {"Name": "email", "Value": email}]},
                      {"UserPoolId": POOL, "Username": "new.agent@example.test"})
    admin = CognitoStaffAdmin(POOL, client=client)
    with stub:
        if reused:
            assert admin.create("new.agent@example.test", "New Agent", reuse_unmapped=lambda s: unmapped) == SUB
        else:
            with pytest.raises(StaffIdentityError) as raised:
                admin.create("new.agent@example.test", "New Agent", reuse_unmapped=lambda s: unmapped)
            assert raised.value.code == "UsernameExistsException"


def test_disable_also_signs_out_globally_and_errors_are_generic():
    client, stub = stubbed("cognito-idp")
    stub.add_response("admin_disable_user", {}, {"UserPoolId": POOL, "Username": SUB})
    stub.add_response("admin_user_global_sign_out", {}, {"UserPoolId": POOL, "Username": SUB})
    stub.add_client_error("admin_disable_user", "InternalErrorException", "provider detail: secret", 500)
    admin = CognitoStaffAdmin(POOL, client=client)
    with stub:
        admin.disable(SUB)
        with pytest.raises(StaffIdentityError) as raised:
            admin.disable(SUB)
    assert raised.value.code == "InternalErrorException" and "secret" not in str(raised.value)


def test_pool_configuration_is_validated():
    for pool in ("", "us-east-1_X", "ap-southeast-1_bad!"):
        with pytest.raises(ValueError):
            CognitoStaffAdmin(pool, client=object())


def test_migration_files_parse_and_apply_in_order(tmp_path):
    from cloud_harness import migrate
    module, runner, applied = migrate(tmp_path / "m.db")
    assert applied == ["0001_baseline.sql", "0002_cloud_identity.sql", "0003_cloud_security.sql", "0004_transcribe_jobs.sql",
                       "0005_perf_indexes.sql", "0006_textract_jobs.sql", "0007_revision_audit_context.sql"]
    files = module.discover()
    assert runner.plan(files) == []                      # idempotent
    assert all("-- statement" not in s for f in files for s in f["statements"])


def test_modified_applied_migration_is_refused(tmp_path):
    from cloud_harness import migrate
    module, runner, _ = migrate(tmp_path / "m.db")
    files = module.discover()
    files[0] = {**files[0], "sha256": "0" * 64}
    with pytest.raises(module.MigrationError, match="was modified"):
        runner.plan(files)


def test_statement_split_ignores_semicolons_and_comment_only_parts():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("migrate", Path(__file__).resolve().parents[2] / "scripts" / "migrate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    text = "-- header only\n-- statement\nSELECT ';' AS a;\n-- statement\n-- just a note\n-- statement\nSELECT 2"
    assert module.statements(text) == ["SELECT ';' AS a;", "SELECT 2"]


def test_migrate_settings_prefer_environment_and_fall_back_to_the_stack_output(tmp_path, monkeypatch):
    from cloud_harness import CLUSTER, SECRET, migrate
    module, _, _ = migrate(tmp_path / "m.db")
    stack = {"AURORA_CLUSTER_ARN": CLUSTER, "AURORA_SECRET_ARN": SECRET, "AURORA_DATABASE": "crm"}
    for name in stack:
        monkeypatch.delenv(name, raising=False)
    assert module.aurora_setting("AURORA_DATABASE", stack) == "crm"
    monkeypatch.setenv("AURORA_DATABASE", "other")
    assert module.aurora_setting("AURORA_DATABASE", stack) == "other"
    monkeypatch.setenv("AURORA_DATABASE", "  ")
    assert module.aurora_setting("AURORA_DATABASE", stack) == "crm"


def test_migrate_names_the_missing_setting_when_nothing_supplies_it(tmp_path, monkeypatch):
    from cloud_harness import migrate
    module, _, _ = migrate(tmp_path / "m.db")
    monkeypatch.delenv("AURORA_CLUSTER_ARN", raising=False)
    with pytest.raises(module.MigrationError, match="AURORA_CLUSTER_ARN is not set"):
        module.aurora_setting("AURORA_CLUSTER_ARN", {})


def test_migrate_stack_env_is_empty_when_tofu_is_unavailable(tmp_path, monkeypatch):
    from cloud_harness import migrate
    module, _, _ = migrate(tmp_path / "m.db")
    monkeypatch.setenv("PATH", str(tmp_path))
    assert module.stack_env() == {}
