-- What only the request knows, kept with the revision so Capture can write the audit event after the response:
-- the action name, the request ID and the source IP (and how it was determined). All nullable and additive;
-- revisions saved before this migration keep NULLs and are captured under the generic repair action.
-- statement
ALTER TABLE revision_context ADD COLUMN action TEXT

-- statement
ALTER TABLE revision_context ADD COLUMN request_id TEXT

-- statement
ALTER TABLE revision_context ADD COLUMN ip_address TEXT

-- statement
ALTER TABLE revision_context ADD COLUMN ip_source TEXT
