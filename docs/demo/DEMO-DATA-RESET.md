# Clean local demonstration data — 8 October 2026

The local runtime was wiped and restarted with four coherent synthetic clients, four existing staff fixture identities and two explicitly stale zero-balance demo accounts. Old client records, uploaded private objects, sessions, credentials, password-reset tokens, jobs, audit events, revisions and Mailpit messages were cleared. The same known staff logins were regenerated. Whisper/Ollama downloaded model volumes were preserved; no AWS resources or unrelated Docker projects were touched.

Compose now selects `SEED_PROFILE=demo`: `backend/fixtures/demo-seed.json` and `demo-source.json`. Historical `seed.json`/`source.json` remain solely as regression-test fixtures; they are not loaded by the running Compose demo. Onboarding, OCR, interactions, AI proposals, tasks and KYC decisions begin empty. Upload the supplied demo originals and perform the workflows to produce real local provider results and audit events.

| Client | Assigned Agent | Starting purpose |
|---|---|---|
| CL-2026-0204 Amelia Tan | Sarah Jenkins | Unverified profile; account import and fresh meeting/AI review |
| CL-2026-0205 Daniel Lim | Tan Wei Ming | Unverified profile; evidence, separate manual verification and KYC |
| CL-2026-0206 Priya Raman | Sarah Jenkins | Unverified; fresh onboarding/evidence/verification |
| CL-2026-0207 Lucas Wong | Tan Wei Ming | Unverified; contradiction and rejection examples |

All four clean-seed clients start UNVERIFIED/INACTIVE with risk awaiting review. Later genuine uploaded/approved rehearsal outcomes are retained until an explicit reset. The two seeded accounts become fresh only after a real local import. Imported money and transactions are synthetic source data, never bank data.

Run `python scripts/local/reset-demo-data.py` to print the verified target without resetting. Run `python scripts/local/reset-demo-data.py --execute-local-reset` to intentionally repeat this destructive LOCAL reset. It verifies the Compose project, local database URL, object root and known SQL table allowlist; stops writers; rebuilds the demo seed; clears only the private object root; removes Mailpit messages; reseeds and restarts. Close the browser or log out before resetting; old sessions become invalid and any existing browser screen needs refresh.

`Demo-Reset-Receipt.json` records actual before-worker counts and live Agent login/client-list/logout verification. Background schedules and later demo actions legitimately create new jobs/audits after the reset; zero initial counts are a point-in-time receipt, not a promise that workers leave the database empty.
