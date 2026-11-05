# Custom sign-in verification — 5 November 2026

This records the original a1288cf preparation checks. Its Verification.json hashes pin that original snapshot, not subsequent merged source. See [the main integration record](Main-Sync-2026-11-05.md) and Main-Sync-Verification.json for the latest integration checks and source hashes.

Local proposed working tree on keane/custom-sign-in-and-mfa, based on f42603e. Prepared as a local commit only; no push/PR/main merge or AWS operation is part of this preparation. Source hashes and screenshot hashes are in Verification.json. Review was performed by the primary assistant; no independent multi-agent sign-off is claimed.

| Check | Evidence / scope |
|---|---|
| New custom sign-in browser tests | Real React components and pinned SRP SDK, with synthetic provider and CRM responses. Agent/Admin/Root success, password rejection, wrong-code clear/refocus/retry, enrollment, temporary password, no-MFA rejection, inactive staff, expiry, recovery, return to security and keyboard/axe/responsive cases. **16 passed in 15.3s**, recorded in Verification.json. |
| Existing browser regressions | 26 passed: 16 local two-step login/security cases and 10 cloud-security UI cases. |
| Token boundary checks | Existing hosted PKCE/state/fresh-auth checks plus custom refresh/revoke, memory/tab storage, refresh deduplication, stale success/failure and replacement-session guards passed. |
| Backend identity/security/release | 66 passed in 11.56s: cloud-security HTTP harness, JWT identity, own-account provider adapters and fake-tool release tests. No AWS/SQL production connection. |
| Build / bundle | Local, hosted rollback and custom Cognito TypeScript/Vite modes checked; cloud bundles exclude local fixture credentials and local credential/recovery UI. Final custom build passed; recorded in Verification.json. |
| Production dependencies | npm audit --omit=dev: zero known advisories reported; existing dependency versions unchanged. |
| Repository / scripts | Four guard regressions, changed/new-file pattern scan, diff whitespace check and both release-shell syntax checks passed. |
| Other frontend contracts | 8 upload/selection and 8 review-model checks passed. |
| OpenTofu | Backend-disabled separate caches; validate and mock-provider tests passed: foundation42 and workloads43. Format check passed. No real plan/apply/state access. |
| Visual inspection | Actual desktop sign-in/MFA and 320/390px images inspected. Six slots, labels and controls remain readable without horizontal overflow. Setup/recovery phone previews are included where generated. |

An initial browser runner lacked its matching Chromium binary; the official matching browser was installed locally. The first test guard also blocked the source module named src/api and was narrowed to actual /api/v1 paths. A real SDK storage-order bug was caught and corrected before acceptance: configure first, then install the memory-only token store. The stricter fixture exercises SRP_A and PASSWORD_CLAIM_SIGNATURE instead of skipping the SRP proof stage. An initial sandbox backend run stalled; it was stopped and the isolated suite passed outside that sandbox. None of these checks used real credentials, AWS operations or the running demo.

The fixture validates client handling of realistic provider transitions; it does not validate Cognito's server-side cryptography, signed JWTs, actual staff mappings, email delivery, pool configuration, IAM, live scope acceptance, browser CSP headers, throttling, Aurora performance, load, failover or deployed account-security changes. Those remain future authorized live checks. The selected API scope and CSP changes are prepared, not applied. No production-ready or whole-project-final claim is made.

The temporary SDK token-store integration uses the pinned SDK's refresh-token key suffix and pending-sign-in key namespace. Regression tests exercise these with the real package; revalidate both before upgrading. Refresh-token rotation/remembered-device configuration is not introduced: the existing REFRESH_TOKEN_AUTH and no-remembered-device setup is retained. Do not enable a different refresh/device policy without updating the adapter and live tests.
