"""Actual PostgreSQL locking tests in the existing disposable loopback-only fixture."""
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from test_transcribe_postgres import postgres_audio  # noqa: F401


@pytest.fixture
def postgres_documents(postgres_audio, monkeypatch):
    from app import db, jobs, records, storage
    monkeypatch.setenv("AWS_BUCKET_EVIDENCE", "crm-evidence")
    monkeypatch.setenv("TEXTRACT_MAX_INFLIGHT", "2")
    actor = {"id": "synthetic-agent", "role": "AGENT", "status": "ACTIVE"}
    ids = []
    with db.tx() as c:
        for audio_id in postgres_audio:
            client_id = jobs.get(c, audio_id)["client_id"]
            registered = storage.register_upload(c, actor, client_id, {"fileName": "synthetic.png",
                "fileSizeBytes": 16, "mimeType": "image/png", "documentType": "PASSPORT"}, "DOCUMENT")
            ev = records.load(c, "evidence", registered["evidenceId"])
            ev.update(uploadStatus="UPLOADED", sha256="a" * 64, s3Key="originals/"+ev["id"], acceptedVersion="test-version")
            records.save(c, "evidence", ev, expected=ev["version"])
            c.execute("UPDATE uploads SET accepted_path=?,digest=?,accepted_at=? WHERE id=?",
                (f"s3://crm-evidence/originals/{ev['id']}?versionId=test-version", "a"*64, records.now(), ev["id"]))
            c.execute("UPDATE jobs SET status='PENDING' WHERE id=?", (registered["jobId"],))
            ids.append(registered["jobId"])
    return ids


def test_real_postgres_caps_outstanding_document_jobs_across_clients(postgres_documents):
    from app import document_provider_jobs as repo, db
    barrier = Barrier(3)
    def claim(job_id):
        barrier.wait(timeout=10)
        try:
            return repo.claim(job_id)
        except repo.ClaimHeld:
            return None
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(claim, postgres_documents))
    assert sum(row is not None for row in results) == 2
    with db.tx() as c:
        assert c.execute("SELECT count(*) AS n FROM document_provider_jobs").fetchone()["n"] == 2


def test_real_postgres_document_generation_rejects_late_writers(postgres_documents):
    from app import document_provider_jobs as repo
    now = int(time.time())
    first = repo.claim(postgres_documents[0], now=now)
    with pytest.raises(repo.ClaimHeld):
        repo.claim(postgres_documents[0], now=now)
    newer = repo.claim(postgres_documents[0], now=now+211)
    assert newer["generation"] == first["generation"]+1
    with pytest.raises(repo.ClaimHeld):
        repo.finish(first, error="SYNTHETIC")
