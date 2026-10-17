"""Minimal upload responses preserve server-side original and integrity binding."""
import hashlib
from app import db, records
from test_features import api


def test_registration_receipt_and_original_access_omit_storage_diagnostics(api):
    raw = b'%PDF-1.4\nsynthetic receipt test'
    registered = api.post('/api/v1/clients/client-1/evidence-uploads', json={
        'fileName': 'synthetic.pdf', 'mimeType': 'application/pdf',
        'fileSizeBytes': len(raw), 'documentType': 'BANK_STATEMENT'})
    assert registered.status_code == 202, registered.text
    registration = registered.json()
    assert set(registration) == {'evidenceId', 'jobId', 'directUploadUrl', 'requiredHeaders', 'expiresInSeconds'}
    uploaded = api.put(registration['directUploadUrl'], content=raw, headers={'Content-Type': 'application/pdf'})
    assert uploaded.status_code == 200, uploaded.text
    assert set(uploaded.json()) == {'id', 'uploadStatus', 'uploadedAt'}
    assert uploaded.json()['uploadStatus'] == 'UPLOADED'
    access = api.get(f"/api/v1/evidence/{registration['evidenceId']}/access")
    assert set(access.json()) == {'accessUrl', 'expiresInSeconds'}
    assert api.get(access.json()['accessUrl']).content == raw
    with db.tx() as conn:
        evidence = records.load(conn, 'evidence', registration['evidenceId'])
        assert evidence['sha256'] == hashlib.sha256(raw).hexdigest()
        assert evidence['acceptedVersion'] == 1
        assert evidence['s3Key']
    assert api.put(registration['directUploadUrl'], content=raw, headers={'Content-Type': 'application/pdf'}).status_code == 409
