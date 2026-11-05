-- Additive private Transcribe bindings. No media or transcript bytes in this table.
-- statement
CREATE TABLE audio_provider_jobs (
    job_id TEXT PRIMARY KEY REFERENCES jobs(id), evidence_id TEXT NOT NULL,
    client_id TEXT NOT NULL, owner_id TEXT NOT NULL,
    source_version BIGINT NOT NULL, evidence_version BIGINT NOT NULL,
    original_bucket TEXT NOT NULL, original_key TEXT NOT NULL, original_version TEXT NOT NULL,
    original_sha256 TEXT NOT NULL, original_size BIGINT NOT NULL, original_mime TEXT NOT NULL,
    processing_key TEXT, processing_version TEXT, processing_sha256 TEXT,
    duration_seconds DOUBLE PRECISION, provider_job_name TEXT UNIQUE,
    output_bucket TEXT, output_key TEXT, output_version TEXT,
    language_code TEXT NOT NULL, request_json TEXT,
    state TEXT NOT NULL CHECK (state IN ('PREPARING','STARTING','START_UNKNOWN','WAITING_PROVIDER','COLLECTING','COMPLETED','FAILED','SUPPRESSED')),
    enrollment_suppressed INTEGER NOT NULL DEFAULT 0,
    generation BIGINT NOT NULL DEFAULT 0, lease_until BIGINT, next_check_at BIGINT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0, last_error_code TEXT,
    created_at BIGINT NOT NULL, updated_at BIGINT NOT NULL)

-- statement
CREATE INDEX audio_provider_due ON audio_provider_jobs(state,next_check_at,job_id)
