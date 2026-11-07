"""Exercise real pg_dump/pg_restore and object recovery in an isolated schema.

Does not stop/delete the live CRM or PostgreSQL container. Uses the app's actual
table schema and a synthetic client, original binding, durable job and outbox.
Temporary backup files are removed; this is not Aurora PITR/Multi-AZ acceptance.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlparse
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))


def snapshot(conn):
    # Only relevant test entities; no live record/credential data is read.
    result = {}
    for table in ("records", "revisions", "client_identities", "uploads", "jobs", "outbox"):
        rows = conn.execute(f"SELECT row_to_json(row)::text FROM {table} AS row").fetchall()
        result[table] = hashlib.sha256("\n".join(sorted(row[0] for row in rows)).encode()).hexdigest()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", default=os.getenv("TEST_DATABASE_URL"), required=not os.getenv("TEST_DATABASE_URL"))
    parser.add_argument("--container", default="scrooge-bank-crm-local-postgres-1")
    parser.add_argument("--output", type=Path, default=ROOT / "docs" / "archive" / "receipts" / "Local-Recovery-Receipt.json")
    args = parser.parse_args()
    if urlparse(args.database_url).hostname not in {"localhost", "127.0.0.1", "::1"}:
        parser.error("Only loopback PostgreSQL is permitted.")
    import psycopg
    from psycopg import sql
    from app import db, jobs, records
    schema = "crm_restore_" + uuid.uuid4().hex
    directory = Path(tempfile.mkdtemp(prefix="crm-recovery-"))
    original = directory / "objects" / "originals" / "synthetic-original"
    backup_original = directory / "saved-original"
    dump = directory / "database.dump"
    receipt = {"scope": "actual app SQL schema + synthetic registered original/job/outbox backup and restore",
               "awsCalls": False, "auroraPitrAcceptance": False, "multiAzAcceptance": False, "passed": False}
    try:
        with psycopg.connect(args.database_url, autocommit=True) as conn:
            conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        with psycopg.connect(args.database_url, options="-c search_path=" + schema) as raw:
            conn = db.Connection(raw, True)
            for statement in db.SCHEMA:
                conn.execute(statement)
            records.save(conn, "client", {"id": "recovery-client", "version": 1,
                         "assignedAgentId": "synthetic-agent", "email": "restore@synthetic.example",
                         "phone": "+650000000000", "status": "ACTIVE", "firstName": "Synthetic", "lastName": "Client"})
            original.parent.mkdir(parents=True)
            contents = b"Synthetic private original used only for backup/integrity exercise."
            original.write_bytes(contents)
            digest = hashlib.sha256(contents).hexdigest()
            job = jobs.enqueue(conn, "DOCUMENT", "recovery-client", {"evidenceId": "recovery-evidence", "ownerId": "synthetic-agent"})
            conn.execute("INSERT INTO uploads(id,client_id,actor_id,kind,token_hash,expires_at,expected_size,mime,job_id,accepted_path,digest,accepted_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                         ("recovery-evidence", "recovery-client", "synthetic-agent", "DOCUMENT", "synthetic-unused-capability-digest",
                          0, len(contents), "application/octet-stream", job["jobId"], str(original), digest, records.now()))
            records.save(conn, "evidence", {"id": "recovery-evidence", "clientId": "recovery-client", "version": 1,
                         "uploadStatus": "UPLOADED", "sha256": digest, "acceptedVersion": 1}, client_id="recovery-client")
            raw.commit()
            before = snapshot(raw)
        shutil.copyfile(original, backup_original)
        with dump.open("wb") as output:
            command = subprocess.run(["docker", "exec", args.container, "pg_dump", "-U", "crm", "-d", "crm",
                                      "--schema", schema, "--format=custom", "--no-owner", "--no-acl"],
                                     stdout=output, stderr=subprocess.PIPE, timeout=30)
        if command.returncode:
            raise RuntimeError("Scoped PostgreSQL dump failed.")
        # Lose only the UUID schema created by this test, never the live schema.
        with psycopg.connect(args.database_url, autocommit=True) as conn:
            conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
        original.write_bytes(b"Corrupted synthetic bytes")
        receipt["corruptionDetected"] = hashlib.sha256(original.read_bytes()).hexdigest() != digest
        original.unlink()
        started = time.perf_counter()
        with dump.open("rb") as source:
            command = subprocess.run(["docker", "exec", "-i", args.container, "pg_restore", "-U", "crm", "-d", "crm",
                                      "--no-owner", "--no-acl"], stdin=source, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.PIPE, timeout=30)
        if command.returncode:
            raise RuntimeError("Scoped PostgreSQL restore failed.")
        shutil.copyfile(backup_original, original)
        with psycopg.connect(args.database_url, options="-c search_path=" + schema) as raw:
            after = snapshot(raw)
            restored_job = raw.execute("SELECT status FROM jobs WHERE id=%s", (job["jobId"],)).fetchone()[0]
            restored_outbox = raw.execute("SELECT status FROM outbox WHERE job_id=%s", (job["jobId"],)).fetchone()[0]
        receipt.update(sqlSnapshotMatches=before == after, originalSha256Matches=hashlib.sha256(original.read_bytes()).hexdigest() == digest,
                       restoredJobStatus=restored_job, restoredOutboxStatus=restored_outbox,
                       restoreSeconds=round(time.perf_counter() - started, 3), dumpBytes=dump.stat().st_size,
                       passed=before == after and hashlib.sha256(original.read_bytes()).hexdigest() == digest and receipt["corruptionDetected"],
                       notice="Only isolated synthetic entities were restored. No live service outage, full production restore, provider resumption, RPO/RTO guarantee or AWS failover is implied.")
    finally:
        with psycopg.connect(args.database_url, autocommit=True) as conn:
            conn.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema)))
        if directory.resolve().parent == Path(tempfile.gettempdir()).resolve() and directory.name.startswith("crm-recovery-"):
            shutil.rmtree(directory)
        receipt["disposableSchemaAndBackupsRemoved"] = True
        receipt["finishedAtEpochSeconds"] = int(time.time())
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
