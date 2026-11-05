#!/usr/bin/env python3
"""Apply backend/migrations/*.sql to Aurora through the Data API (operator laptop, deploy role).

Default is a read-only plan. `--apply` is required to change the database.

* One transaction per file, serialized by the same advisory lock as local initialize().
* Statements are separated by a line that is exactly `-- statement`, never by splitting on ';'.
* SQL is hashed with LF endings; the exact legacy CRLF hash is also accepted. Other changes stop the run.

Uses the rds-data client directly, because app.aws.data_api.Transaction rejects DDL by design.
Needs AWS_ADAPTERS_ENABLED=1, AURORA_CLUSTER_ARN, AURORA_SECRET_ARN and AURORA_DATABASE. Any of the three
AURORA_* variables that is not set is read from `tofu -chdir=tofu output -json backend_env` (entry `core`), so
the foundation stack must be initialised and AWS credentials must be able to read its state. A variable that is
set always wins, which is how a different cluster is targeted.
"""
import argparse
import hashlib
import os
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "backend" / "migrations"
LOCK_KEY = 30120261017
NAME = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")


class MigrationError(RuntimeError):
    pass


def stack_env(root=ROOT):
    """The `core` entry of the foundation stack's backend_env output, or {} when it cannot be read."""
    try:
        done = subprocess.run(["tofu", f"-chdir={root / 'tofu'}", "output", "-json", "backend_env"],
                              capture_output=True, text=True, timeout=120, check=True)
        entry = json.loads(done.stdout)["core"]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        return {}
    return {k: entry[k] for k in ("AURORA_CLUSTER_ARN", "AURORA_SECRET_ARN", "AURORA_DATABASE") if isinstance(entry.get(k), str)}


def aurora_setting(name, from_stack):
    value = os.getenv(name, "").strip() or from_stack.get(name, "")
    if not value:
        raise MigrationError(f"{name} is not set and could not be read from the foundation output. "
                             "Export it, or run `tofu -chdir=tofu init -backend-config=backend.hcl` with working AWS credentials.")
    return value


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
        data = path.read_bytes().replace(b"\r\n", b"\n")
        files.append({"version": match.group(1), "name": path.name, "sha256": hashlib.sha256(data).hexdigest(),
                      "legacy_crlf_sha256": hashlib.sha256(data.replace(b"\n", b"\r\n")).hexdigest(),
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
            if digest not in {known[version]["sha256"], known[version]["legacy_crlf_sha256"]}:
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
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="apply pending migrations (default: plan only)")
    mode.add_argument("--list", action="store_true", help="list checkout migrations and hashes without contacting AWS")
    args = parser.parse_args(argv)
    files = discover()
    if args.list:
        for file in files:
            print(f"available: {file['name']} sha256={file['sha256']}")
        return 0
    sys.path.insert(0, str(ROOT / "backend"))
    from app.aws.common import make_client, require_sg_arn
    from app.aws.common import CloudConfigurationError
    from_stack = {} if all(os.getenv(n, "").strip() for n in ("AURORA_CLUSTER_ARN", "AURORA_SECRET_ARN", "AURORA_DATABASE")) else stack_env()
    try:
        cluster = require_sg_arn(aurora_setting("AURORA_CLUSTER_ARN", from_stack), "rds", "cluster:")
        secret = require_sg_arn(aurora_setting("AURORA_SECRET_ARN", from_stack), "secretsmanager", "secret:")
    except CloudConfigurationError as exc:
        raise MigrationError(f"{exc} Check AURORA_CLUSTER_ARN and AURORA_SECRET_ARN: no quotes, no '...' placeholder.") from None
    database = aurora_setting("AURORA_DATABASE", from_stack)
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,62}", database):
        raise MigrationError("Set AURORA_DATABASE to the cluster database name.")
    if os.getenv("AWS_ADAPTERS_ENABLED", "0") != "1":
        raise MigrationError("AWS calls are disabled. This script changes a real database, so opt in explicitly: "
                             "AWS_ADAPTERS_ENABLED=1 python scripts/migrate.py [--apply]")
    runner = Runner(make_client("rds-data", read_timeout=60), cluster, secret, database)
    pending = runner.plan(files)
    print("pending:", ", ".join(f["name"] for f in pending) or "none")
    if args.apply and pending:
        runner.apply(files)
    elif pending:
        print("Plan only. Re-run with --apply to change the database.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
