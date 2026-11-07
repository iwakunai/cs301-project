# Test honestly and protect source data

[TEST-EVIDENCE.md](../docs/project/TEST-EVIDENCE.md) contains dated verification. The latest whole-backend receipt there is 1121 passed, 56 skipped (`b2d901e`). The earlier handoff run reported **359 passed, one native-OCR test skipped** on Windows; frontend build, eight upload contracts, four repository-guard tests, 607-file guard and Compose validation passed. Scoped browser checks covered date prefill/edit/save/dismiss/Undo and 390px layout. The final receipt binds exact source commits and any subsequent CI result. Do not add historical counts or infer complete acceptance from these scopes.

Use Python 3.12 in an isolated environment and Node 22.12+. Install backend/requirements-dev.txt, then from backend run `python -m pytest tests -q`. From frontend run `npm ci`, `npm run lint`, `npm run build`, `npm run test:uploads`. From repository root run `python scripts/check-repository.py`, `python scripts/test-repository-check.py` and `docker compose config --quiet`.

Tests use isolated synthetic state. Never point TEST_DATABASE_URL at a shared runtime. Inspect scripts before execution. Browser tests submitting approvals/resets need an isolated rehearsal or explicit decision; coordinate shared Docker rebuilds. Native OCR can skip without Tesseract; Linux CI installs it. Inspect the integrated branch's actual run before claiming its Linux success.

AWS tests inject clients/Stubber responses, dummy credentials and network refusal. They establish tested contracts, not live IAM/MFA/KMS/Object Lock/provider quality, end-to-end AWS workflow, performance or cost. Current cloud startup still refuses local identity/providers.

## Preserve these controls

- Server checks active staff, exclusive role, current owner and expected version; UI visibility alone is not authorization.
- Reauthorize idempotent cached responses; preserve source versions and conditional decisions.
- Keep originals private and hash/version-bound. OCR/AI produce candidates; only explicit human decisions commit authoritative changes.
- Keep durable intents, leases and duplicate handling: at-least-once SQS is not exactly-once SQL.
- Audit capture/delivery is independent after the business outcome; capture outage must not roll back business success.
- Browser payloads cannot select privileged Scheduler/recovery behavior.

## PII and secrets

Use synthetic clients/documents/recordings only. Apply realistic access/retention controls anyway. Text masking/minimized AI prompts reduce exposure but do not detect all PII or anonymize original voice. Originals and transcripts need separate access controls, encryption/IAM in AWS and short-lived capabilities.

Exclude credentials, local sessions/databases, runtime uploads, browser profiles/raw logs, model weights and IaC state from Git and instruction ZIPs. Frontend environment variables are public. Ignore rules do not fix tracked secrets: remove, revoke/rotate and assess history. Common-key scanning is not comprehensive PII/security/dependency certification.

Remaining gates include all-role workflows/failures, source fencing, actual provider completion, client response/HOLD, mixed browser-rendered workload, replay/timeouts, Aurora failover/PITR, original recovery, notification UNKNOWN and audit outages. Planning targets include 1,000 monthly Agents, 100 concurrent users, 30,000–40,000 clients and an approximately 100-rps bounded stress case. Check exact requirement/measurement scope before claiming compliance; a short read-only check does not prove the whole target.
