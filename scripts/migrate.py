#!/usr/bin/env python3
"""Apply backend/migrations/*.sql to Aurora through the Data API (operator laptop, deploy role).

Default is a read-only plan. `--apply` is required to change the database.

* One transaction per file, serialized by the same advisory lock as local initialize().
* Statements are separated by a line that is exactly `-- statement`, never by splitting on ';'.
* A file already recorded with a different SHA-256 stops the run: migrations are append-only.

Uses the rds-data client directly, because app.aws.data_api.Transaction rejects DDL by design.
Needs AWS_ADAPTERS_ENABLED=1, AURORA_CLUSTER_ARN, AURORA_SECRET_ARN and AURORA_DATABASE.
"""
import argparse
import hashlib
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "backend" / "migrations"
LOCK_KEY = 30120261017
NAME = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")


class MigrationError(RuntimeError):
    pass


def statements(text):
    parts, current = [], []
    for line in text.splitlines():
        if line.strip() == "-- statement":
            parts.append("\n".join(current))
            current = []
        else:
            current.append(line)
    parts.append("\n".join(current))
    result = []
    for part in parts:
        code = "\n".join(l for l in part.splitlines() if not l.strip().startswith("--")).strip()
        if code:
            result.append(part.strip())
    return result


def discover(directory=MIGRATIONS):
    files = []
    for path in sorted(directory.glob("*.sql")):
        match = NAME.match(path.name)
        if not match:
            raise MigrationError(f"Unexpected migration file name: {path.name}")
        data = path.read_bytes()
        files.append({"version": match.group(1), "name": path.name, "sha256": hashlib.sha256(data).hexdigest(),
                      "statements": statements(data.decode("utf-8"))})
    versions = [f["version"] for f in files]
    if len(set(versions)) != len(versions):
        raise MigrationError("Duplicate migration version numbers.")
    return files


class Runner:
    def __init__(self, client, cluster_arn, secret_arn, database):
        self.client, self.base = client, {"resourceArn": cluster_arn, "secretArn": secret_arn}
        self.database = database

    def _sql(self, tx, sql, parameters=()):
        return self.client.execute_statement(**self.base, database=self.database, transactionId=tx, sql=sql,
                                             parameters=list(parameters), includeResultMetadata=False)

    def _begin(self):
        tx = self.client.begin_transaction(**self.base, database=self.database)["transactionId"]
        self._sql(tx, "SELECT pg_advisory_xact_lock(:k)", [{"name": "k", "value": {"longValue": LOCK_KEY}}])
        self._sql(tx, "CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, "
                      "name TEXT NOT NULL, sha256 TEXT NOT NULL, applied_at BIGINT NOT NULL)")
        return tx

    def _applied(self, tx):
        rows = self._sql(tx, "SELECT version, sha256 FROM schema_migrations ORDER BY version").get("records", [])
        return {r[0]["stringValue"]: r[1]["stringValue"] for r in rows}

    def _check(self, files, applied):
        known = {f["version"]: f for f in files}
        for version, digest in applied.items():
            if version not in known:
                raise MigrationError(f"Database has migration {version} that is missing from this checkout.")
            if known[version]["sha256"] != digest:
                raise MigrationError(f"Applied migration {known[version]['name']} was modified; add a new file instead.")
        return [f for f in files if f["version"] not in applied]

    def plan(self, files):
        tx = self._begin()
        try:
            return self._check(files, self._applied(tx))
        finally:
            self.client.rollback_transaction(**self.base, transactionId=tx)

    def apply(self, files, log=print):
        done = []
        for migration in files:
            tx = self._begin()
            try:
                pending = self._check(files, self._applied(tx))
                if migration not in pending:
                    self.client.rollback_transaction(**self.base, transactionId=tx)
                    continue
                for sql in migration["statements"]:
                    self._sql(tx, sql)
                self._sql(tx, "INSERT INTO schema_migrations(version,name,sha256,applied_at) VALUES(:v,:n,:s,:t)", [
                    {"name": "v", "value": {"stringValue": migration["version"]}},
                    {"name": "n", "value": {"stringValue": migration["name"]}},
                    {"name": "s", "value": {"stringValue": migration["sha256"]}},
                    {"name": "t", "value": {"longValue": int(time.time())}}])
            except BaseException:
                self.client.rollback_transaction(**self.base, transactionId=tx)
                raise
            # A lost commit acknowledgement is reported, never retried blindly: rerun without --apply to check.
            self.client.commit_transaction(**self.base, transactionId=tx)
            done.append(migration["name"])
            log(f"applied {migration['name']} ({len(migration['statements'])} statements)")
        return done


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="apply pending migrations (default: plan only)")
    args = parser.parse_args(argv)
    sys.path.insert(0, str(ROOT / "backend"))
    from app.aws.common import make_client, require_sg_arn
    cluster = require_sg_arn(os.getenv("AURORA_CLUSTER_ARN", ""), "rds", "cluster:")
    secret = require_sg_arn(os.getenv("AURORA_SECRET_ARN", ""), "secretsmanager", "secret:")
    database = os.getenv("AURORA_DATABASE", "")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,62}", database):
        raise MigrationError("Set AURORA_DATABASE to the cluster database name.")
    runner = Runner(make_client("rds-data", read_timeout=60), cluster, secret, database)
    files = discover()
    pending = runner.plan(files)
    print("pending:", ", ".join(f["name"] for f in pending) or "none")
    if args.apply and pending:
        runner.apply(files)
    elif pending:
        print("Plan only. Re-run with --apply to change the database.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
