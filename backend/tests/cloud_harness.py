"""Offline APP_ENV=aws harness: the real Data API adapter over a fake rds-data client.

The fake client executes the adapter's named-parameter SQL on SQLite and answers
in Data API response shapes. It proves the shim/adapter/call-site contract, not
Aurora behaviour (types, locking, SKIP LOCKED, jsonb); see tests/live for that.
"""
import re
import sqlite3
import uuid
from pathlib import Path

ACCOUNT = "123456789012"
CLUSTER = f"arn:aws:rds:ap-southeast-1:{ACCOUNT}:cluster:crm"
SECRET = f"arn:aws:secretsmanager:ap-southeast-1:{ACCOUNT}:secret:crm-db"
MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"

_PG_ONLY = [
    (re.compile(r"CAST\(([A-Za-z_][A-Za-z0-9_.]*) AS jsonb\)"), r"\1"),   # jsonb cast -> JSON text
    (re.compile(r"\s+FOR UPDATE( OF \w+)?( SKIP LOCKED)?"), ""),             # SQLite serializes writers
    # KYC due sweep: jsonb array expansion -> json_each; SQLite's ->> returns JSON true as 1.
    (re.compile(r"jsonb_array_elements\(([^()]+)\) AS (\w+) WHERE \2->>'(\w+)'='true'"),
     r"json_each(\1) AS \2 WHERE \2.value->>'\3'=1"),
]


def sqlite_sql(sql):
    for pattern, replacement in _PG_ONLY:
        sql = pattern.sub(replacement, sql)
    return sql


def _field(value):
    if value is None:
        return {"isNull": True}
    if isinstance(value, bool):
        return {"booleanValue": value}
    if isinstance(value, int):
        return {"longValue": value}
    if isinstance(value, float):
        return {"doubleValue": value}
    return {"stringValue": str(value)}


def _param(item):
    value = item["value"]
    (key, raw), = value.items()
    return None if key == "isNull" else raw


class FakeRdsData:
    """Subset of boto3 rds-data used by app.aws.data_api and scripts/migrate.py."""

    def __init__(self, path):
        self.path, self.open, self.statements = str(path), {}, []
        self.fail_commit = False

    def begin_transaction(self, **kwargs):
        raw = sqlite3.connect(self.path, timeout=15, isolation_level=None)
        raw.execute("BEGIN IMMEDIATE")
        tx = uuid.uuid4().hex
        self.open[tx] = raw
        return {"transactionId": tx}

    def execute_statement(self, *, sql, transactionId, parameters=(), **kwargs):
        raw = self.open[transactionId]
        self.statements.append(sql)
        if sql in {"SELECT pg_advisory_xact_lock(3010401)", "SELECT pg_advisory_xact_lock(3010501)"}:
            # Explicit offline model only; BEGIN IMMEDIATE serializes this fake.
            # This is not evidence of PostgreSQL advisory-lock correctness.
            return {"records": []}
        cursor = raw.execute(sqlite_sql(sql), {p["name"]: _param(p) for p in parameters})
        if cursor.description is None:
            return {"numberOfRecordsUpdated": max(cursor.rowcount, 0), "records": []}
        names = [d[0] for d in cursor.description]
        rows = cursor.fetchall()
        return {"numberOfRecordsUpdated": 0, "columnMetadata": [{"label": n, "name": n, "typeName": "text"} for n in names],
                "records": [[_field(v) for v in row] for row in rows]}

    def commit_transaction(self, *, transactionId, **kwargs):
        raw = self.open.pop(transactionId)
        if self.fail_commit:
            raw.rollback()
            raw.close()
            raise TimeoutError("commit acknowledgement lost")
        raw.commit()
        raw.close()
        return {"transactionStatus": "Transaction Committed"}

    def rollback_transaction(self, *, transactionId, **kwargs):
        raw = self.open.pop(transactionId)
        raw.rollback()
        raw.close()
        return {"transactionStatus": "Rollback Complete"}


def migrate(path):
    """Apply backend/migrations to a SQLite file with the real runner and parser."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("migrate", Path(__file__).resolve().parents[2] / "scripts" / "migrate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    client = FakeRdsData(path)
    # SQLite has no advisory locks; the runner's first statement is the lock.
    original = client.execute_statement

    def execute(**kwargs):
        if kwargs["sql"].startswith("SELECT pg_advisory_xact_lock"):
            return {"records": []}
        return original(**kwargs)
    client.execute_statement = execute
    runner = module.Runner(client, CLUSTER, SECRET, "crm")
    return module, runner, runner.apply(module.discover(), log=lambda *_: None)
