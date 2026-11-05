-- Pending MFA setup metadata only. Cognito's private setup key is never persisted here.
-- One setup per staff user prevents two CRM sessions replacing each other's setup unnoticed.
-- statement
ALTER TABLE staff_identities ADD COLUMN security_changed_at BIGINT NOT NULL DEFAULT 0

-- statement
CREATE TABLE cloud_mfa_setups (
    user_id TEXT PRIMARY KEY, session_id TEXT NOT NULL, setup_id TEXT NOT NULL UNIQUE,
    expires_at BIGINT NOT NULL, attempts BIGINT NOT NULL DEFAULT 0)
