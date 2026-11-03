-- 0002 cloud identity, sessions, audit delivery receipts and publisher leases (core-audit slice).
-- Identifier columns are TEXT, timestamps BIGINT epoch seconds: the Data API sends Python
-- strings untyped, so UUID/TIMESTAMPTZ columns would fail with `uuid = varchar`.

-- statement
CREATE TABLE staff_identities (
    sub TEXT PRIMARY KEY, user_id TEXT NOT NULL UNIQUE, created_at BIGINT NOT NULL)

-- statement
-- id is the Cognito origin_jti: one row per sign-in, shared by its refreshed tokens.
CREATE TABLE cloud_sessions (
    id TEXT PRIMARY KEY, user_id TEXT NOT NULL, sub TEXT NOT NULL, public_id TEXT NOT NULL UNIQUE,
    created_at BIGINT NOT NULL, last_activity BIGINT NOT NULL, auth_time BIGINT NOT NULL,
    revoked_at BIGINT)

-- statement
CREATE INDEX cloud_sessions_user ON cloud_sessions(user_id)

-- statement
CREATE TABLE audit_deliveries (
    event_id TEXT PRIMARY KEY, bucket TEXT NOT NULL, object_key TEXT NOT NULL,
    version_id TEXT NOT NULL, sha256 TEXT NOT NULL, delivered_at BIGINT NOT NULL)

-- statement
ALTER TABLE outbox ADD COLUMN lease_until BIGINT

-- statement
ALTER TABLE outbox ADD COLUMN attempts INT NOT NULL DEFAULT 0

-- statement
CREATE INDEX outbox_pending ON outbox(status, created_at)
