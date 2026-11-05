-- Private OCR orchestration metadata only. Originals remain in versioned private S3.
-- statement
CREATE TABLE document_provider_jobs (
    job_id TEXT PRIMARY KEY REFERENCES jobs(id), evidence_id TEXT NOT NULL, client_id TEXT NOT NULL,
    owner_id TEXT NOT NULL, evidence_version BIGINT NOT NULL, review_cycle BIGINT NOT NULL,
    original_bucket TEXT NOT NULL, original_key TEXT NOT NULL, original_version TEXT NOT NULL,
    original_sha256 TEXT NOT NULL, original_size BIGINT NOT NULL, original_mime TEXT NOT NULL,
    dimensions_json TEXT, request_json TEXT, request_token TEXT UNIQUE, provider_job_id TEXT UNIQUE,
    state TEXT NOT NULL CHECK (state IN ('PREPARING','STARTING','START_UNKNOWN','WAITING_PROVIDER','COLLECTING','COMPLETED','FAILED','SUPPRESSED')),
    enrollment_suppressed INTEGER NOT NULL DEFAULT 0, generation BIGINT NOT NULL DEFAULT 0,
    lease_until BIGINT, next_check_at BIGINT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
    last_error_code TEXT, created_at BIGINT NOT NULL, updated_at BIGINT NOT NULL)

-- statement
CREATE INDEX document_provider_due ON document_provider_jobs(state,next_check_at,job_id)
