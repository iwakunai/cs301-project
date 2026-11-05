"""Real PostgreSQL admission/lease fences in a disposable schema. Explicit local DSN only."""
import os
import re
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest


@pytest.fixture
def postgres_audio(monkeypatch):
    dsn = os.getenv("TRANSCRIBE_TEST_POSTGRES_DSN")
    if not dsn:
        pytest.skip("Set TRANSCRIBE_TEST_POSTGRES_DSN to an isolated local PostgreSQL test database")
    import psycopg
    from psycopg import sql
    from app import db, records, storage
    # Never run this fixture against a remote database, including Aurora.
    from psycopg.conninfo import conninfo_to_dict
    from urllib.parse import quote
    settings = conninfo_to_dict(dsn)
    if not dsn.startswith(("postgresql://", "postgres://")) or settings.get("host") not in {"localhost", "127.0.0.1"} or settings.get("dbname") != "transcribe_test":
        pytest.fail("The concurrency test requires loopback and the disposable transcribe_test database")
    schema = "transcribe_" + uuid.uuid4().hex
    with psycopg.connect(dsn, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        admin.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
        for path in sorted((Path(__file__).parents[1] / "migrations").glob("*.sql")):
            for statement in re.split(r"(?m)^-- statement\s*$", path.read_text())[1:]:
                admin.execute(statement)
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("DATABASE_URL", dsn + ("&" if "?" in dsn else "?") + "options=" + quote("-csearch_path=" + schema))
    monkeypatch.setenv("AWS_BUCKET_AUDIO", "crm-audio")
    monkeypatch.setenv("AWS_KMS_KEY_ARN", "arn:aws:kms:ap-southeast-1:123456789012:key/00000000-0000-0000-0000-000000000000")
    monkeypatch.setenv("TRANSCRIBE_MAX_INFLIGHT", "2")
    monkeypatch.setenv("TRANSCRIBE_LANGUAGE_CODE", "en-GB")
    db.close_pool()
    actor = {"id": "synthetic-agent", "name": "Synthetic Agent", "role": "AGENT", "status": "ACTIVE"}
    ids = []
    try:
        with db.tx() as c:
            records.save(c, "user", actor)
            for i in range(3):
                client_id = str(uuid.uuid4())
                records.save(c, "client", {"id": client_id, "assignedAgentId": actor["id"], "status": "ACTIVE",
                    "email": f"audio-{i}@example.test", "phone": f"+659000000{i}"})
                registered = storage.register_upload(c, actor, client_id,
                    {"fileName": "synthetic.wav", "fileSizeBytes": 16, "mimeType": "audio/wav"}, "AUDIO")
                evidence_id, job_id = registered["evidenceId"], registered["jobId"]
                evidence = records.load(c, "evidence", evidence_id)
                evidence.update(uploadStatus="UPLOADED", sha256="a" * 64, s3Key="audio/" + evidence_id, acceptedVersion="test-version")
                records.save(c, "evidence", evidence, expected=evidence["version"])
                c.execute("UPDATE uploads SET accepted_path=?,digest=?,accepted_at=? WHERE id=?",
                    (f"s3://crm-audio/audio/{evidence_id}?versionId=test-version", "a" * 64, records.now(), evidence_id))
                records.save(c, "source", {"id": evidence_id, "clientId": client_id, "transcriptionJobId": job_id,
                    "transcriptionStatus": "PENDING", "aiStatus": "NONE", "version": 1})
                c.execute("UPDATE jobs SET status='PENDING' WHERE id=?", (job_id,))
                ids.append(job_id)
        yield ids
    finally:
        db.close_pool()
        # Only the schema created in this fixture is dropped; never public or app schemas.
        with psycopg.connect(dsn, autocommit=True) as admin:
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def test_distinct_clients_cannot_race_past_provider_admission(postgres_audio):
    from app import audio_provider_jobs as repository, db
    barrier = Barrier(3)
    def claim(job_id):
        barrier.wait(timeout=10)
        try:
            return repository.claim(job_id)
        except repository.ClaimHeld:
            return None
    with ThreadPoolExecutor(max_workers=3) as pool:
        claims = list(pool.map(claim, postgres_audio))
    assert sum(row is not None for row in claims) == 2
    with db.tx() as c:
        assert c.execute("SELECT COUNT(*) AS n FROM audio_provider_jobs").fetchone()["n"] == 2


def test_real_postgres_generation_and_active_lease_fence(postgres_audio):
    from app import audio_provider_jobs as repository
    now = int(time.time())
    first = repository.claim(postgres_audio[0], now=now)
    with pytest.raises(repository.ClaimHeld):
        repository.claim(postgres_audio[0], now=now)
    newer = repository.claim(postgres_audio[0], now=now + 151)
    assert newer["generation"] == first["generation"] + 1
    with pytest.raises(repository.ClaimHeld):
        repository.update(first, "STARTING")
