-- 0001 baseline: PostgreSQL equal to app.db.SCHEMA + migrate_auth (local schema_version 2).
-- Local-auth tables (credentials, sessions, auth_*, password_resets) are created EMPTY and never
-- seeded on cloud. One statement per '-- statement' marker; never split on ';'.

-- statement
CREATE TABLE IF NOT EXISTS password_resets (
    id TEXT PRIMARY KEY, user_id TEXT NOT NULL, token_digest TEXT NOT NULL UNIQUE,
    expires_at BIGINT NOT NULL, used_at BIGINT, created_at TEXT NOT NULL)

-- statement
CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY)

-- statement
INSERT INTO schema_version(version) VALUES (1) ON CONFLICT DO NOTHING

-- statement
CREATE TABLE IF NOT EXISTS records (
    kind TEXT NOT NULL, id TEXT NOT NULL, client_id TEXT, owner_id TEXT,
    version INTEGER NOT NULL, data TEXT NOT NULL, PRIMARY KEY(kind,id))

-- statement
CREATE INDEX IF NOT EXISTS records_scope ON records(kind,client_id,owner_id)

-- statement
CREATE TABLE IF NOT EXISTS client_identities (id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE, phone TEXT NOT NULL UNIQUE)

-- statement
CREATE TABLE IF NOT EXISTS revisions (
    id TEXT PRIMARY KEY, kind TEXT NOT NULL, entity_id TEXT NOT NULL,
    actor_id TEXT, created_at TEXT NOT NULL, before_data TEXT, after_data TEXT NOT NULL)

-- statement
CREATE TABLE IF NOT EXISTS revision_context (id TEXT PRIMARY KEY, actor_data TEXT NOT NULL)

-- statement
CREATE TABLE IF NOT EXISTS execution_results (id TEXT PRIMARY KEY, result TEXT NOT NULL)

-- statement
CREATE TABLE IF NOT EXISTS credentials (
    user_id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL, totp_secret TEXT NOT NULL, last_totp_step BIGINT NOT NULL DEFAULT -1,
    security_version BIGINT NOT NULL DEFAULT 1, mfa_enrolled INTEGER NOT NULL DEFAULT 1)

-- statement
CREATE TABLE IF NOT EXISTS sessions (
    digest TEXT PRIMARY KEY, user_id TEXT NOT NULL, csrf TEXT NOT NULL, expires_at BIGINT NOT NULL,
    public_id TEXT, created_at BIGINT NOT NULL DEFAULT 0, last_activity BIGINT NOT NULL DEFAULT 0, mfa_at BIGINT NOT NULL DEFAULT 0)

-- statement
CREATE TABLE IF NOT EXISTS login_attempts (
    id TEXT PRIMARY KEY, attempts INTEGER NOT NULL, locked_until BIGINT NOT NULL)

-- statement
CREATE TABLE IF NOT EXISTS auth_state (
    id TEXT PRIMARY KEY, state TEXT NOT NULL, updated_at BIGINT NOT NULL)

-- statement
CREATE TABLE IF NOT EXISTS auth_challenges (
    digest TEXT PRIMARY KEY, user_id TEXT NOT NULL, security_version BIGINT NOT NULL,
    purpose TEXT NOT NULL, expires_at BIGINT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
    consumed_at BIGINT, setup_secret TEXT)

-- statement
CREATE INDEX IF NOT EXISTS auth_challenges_user ON auth_challenges(user_id)

-- statement
CREATE TABLE IF NOT EXISTS auth_mfa_setup (
    session_digest TEXT PRIMARY KEY, user_id TEXT NOT NULL, security_version BIGINT NOT NULL,
    secret TEXT NOT NULL, expires_at BIGINT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0)

-- statement
CREATE TABLE IF NOT EXISTS auth_recovery_codes (
    digest TEXT PRIMARY KEY, user_id TEXT NOT NULL, used_at BIGINT)

-- statement
CREATE INDEX IF NOT EXISTS auth_recovery_user ON auth_recovery_codes(user_id)

-- statement
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY, kind TEXT NOT NULL, client_id TEXT, payload TEXT NOT NULL,
    status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
    available_at BIGINT NOT NULL, lease_until BIGINT, result TEXT, error TEXT,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL)

-- statement
CREATE INDEX IF NOT EXISTS jobs_ready ON jobs(status,available_at,lease_until)

-- statement
CREATE TABLE IF NOT EXISTS outbox (
    id TEXT PRIMARY KEY, job_id TEXT NOT NULL UNIQUE, status TEXT NOT NULL,
    created_at TEXT NOT NULL, published_at TEXT)

-- statement
CREATE TABLE IF NOT EXISTS audit_events (
    id TEXT PRIMARY KEY, data TEXT NOT NULL, timestamp TEXT NOT NULL,
    actor_id TEXT NOT NULL, entity_id TEXT NOT NULL, outcome TEXT NOT NULL)

-- statement
CREATE TABLE IF NOT EXISTS idempotency (
    id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, response TEXT NOT NULL)

-- statement
CREATE TABLE IF NOT EXISTS uploads (
    id TEXT PRIMARY KEY, client_id TEXT NOT NULL, actor_id TEXT NOT NULL,
    kind TEXT NOT NULL, token_hash TEXT NOT NULL, expires_at BIGINT NOT NULL,
    expected_size BIGINT NOT NULL, mime TEXT NOT NULL, accepted_path TEXT,
    digest TEXT, accepted_at TEXT, job_id TEXT NOT NULL)

-- statement
CREATE UNIQUE INDEX IF NOT EXISTS sessions_public_id ON sessions(public_id)

-- statement
CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id,expires_at)

-- statement
INSERT INTO schema_version(version) VALUES (2) ON CONFLICT DO NOTHING
