-- Indexes for the audit viewer (newest first, per actor) and the staff list's last sign-in lookup. No data change.
-- CREATE INDEX blocks writes to audit_events while it builds; the table is small at this stage.
-- statement
CREATE INDEX IF NOT EXISTS audit_events_recent ON audit_events(timestamp DESC, id DESC)

-- statement
CREATE INDEX IF NOT EXISTS audit_events_actor ON audit_events(actor_id)

-- statement
CREATE INDEX IF NOT EXISTS audit_events_action_actor ON audit_events((CAST(data AS jsonb)->>'action'), actor_id, timestamp)
