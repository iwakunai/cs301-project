# Staff authentication implementation and verification

17 October 2026. Local implementation on `auth/staff-login-2fa-2026-10-17`, based on merged main `49dc6fa9fcfc8439d698089d5fac8fc751fd0a5e`. **PROPOSED for main until reviewed and merged.** [Research and original plan](PLAN.md).

## Implemented behavior

Staff enter email/password, then verify a server-bound MFA challenge on a dedicated screen with six visual slots. The slots share one accessible input supporting paste, autofill, leading zeroes, normal editing and explicit submission. Wrong-code, expiry, cooldown, refresh, cancel and lost-response states are distinct. Password-only state never authorizes CRM access.

Newly provisioned synthetic staff must enroll a unique authenticator before receiving a session. QR codes render locally; enrollment material never goes to an external QR service. Existing published fixture accounts keep their local seed for compatibility. Setup and replacement secrets are authenticated-encrypted using a persisted local Fernet key. Enrollment requires a valid code before activation and invalidates competing setup capabilities.

All roles can open **Sign-in & security** to reverify identity, change password, replace their authenticator, replace recovery codes and inspect/revoke sessions. Sensitive settings and staff provision/edit/deactivation/recovery require verification within five minutes. Root/Admin/Agent permissions remain server-enforced. Authenticator replacement revokes other sessions, pending challenges, older recovery codes and outstanding reset links. Password change/reset and staff deactivation revoke all sessions and pending capabilities.

New passwords accept 15–128-character passphrases without composition rules. Versioned PBKDF2-HMAC-SHA256 uses 600,000 iterations. Legacy hashes remain verifiable and upgrade after password verification. NFC normalization applies consistently to new hashes; legacy verification preserves old bytes. The offline common-password blocklist is deliberately small, not comprehensive breach screening.

## Enforced local defaults

| Control | Behavior |
| --- | --- |
| Challenge | 180 seconds, no renewal; five rejected codes exhaust it |
| TOTP | Six ASCII digits, 30-second cadence, ±1 adjacent-step tolerance; shared accepted-step watermark across routes; enrollment records the actual accepted step |
| Password guessing | Account-wide independent of IP; fifth failure starts 60-second cooldown; subsequent failures after cooldown double delay to 15-minute cap; blocked probes do not extend it |
| MFA guessing | Ten failures across challenges/entry points in 15 minutes cause a 15-minute account cooldown; deduplicated local security notice |
| Challenge issuance | Five/account/15 minutes |
| Recovery issuance | Three/account/hour and ten/transport-peer/hour |
| Ingress | Ten mutations/10 seconds, thirty/minute/transport peer, 300/minute/service; conservative local defaults, not measured production sizing |
| Input | 4 KiB auth bodies including chunked input, bounded input wait; malformed input encounters ingress limits |
| Session | Fifteen-minute idle and one-hour absolute deadline, server-enforced; only explicit foreground activity extends idle time; polling cannot |
| Recent verification | Five minutes; successful reverification rotates session/CSRF material |
| Password recovery | Single-use 15-minute link still requires existing TOTP; replacement does not reset aggregate guessing budgets |
| Recovery codes | Ten random 128-bit single-use codes, displayed once, stored as user-bound digests; regeneration invalidates the previous set |

429 responses include actual Retry-After headers. Account counters, credentials, user state and capability consumption share a consistent transaction lock order. Staff deactivation uses the same boundary. SQLite and PostgreSQL concurrency are tested separately. The compatibility combined `/auth/login` shares account/IP/service/MFA/replay controls and refuses staff needing enrollment. Updated browser helpers use the split UI; destructive scripts were not run.

## API, schema and runtime

New routes under existing `/api/v1/auth`:

- `POST login/start`, `GET login/challenge`, `POST login/setup`, `POST login/verify`, `POST login/cancel`.
- `POST activity`, `POST reauthenticate`, `GET sessions`, `DELETE sessions/{id}`, `POST sessions/revoke-others`.
- `POST change-password`, `POST mfa/setup`, `POST mfa/confirm`, `POST recovery-codes`, `POST forgot-password`.

Existing session/logout/reset-password and combined login remain. Pending authentication uses a separate random HttpOnly, SameSite=Strict cookie whose digest is stored server-side. Authenticated writes retain CSRF checks; cookies are Secure on HTTPS. Passwords, codes, setup material and recovery codes never enter local/session storage. Cross-tab lifecycle messages contain no secrets. Unknown verification results are reconciled with session status instead of blindly resubmitting codes.

Schema version 2 adds credential enrollment/security versions, session timing/public revocation handles and four private tables: auth_state, auth_challenges, auth_mfa_setup, auth_recovery_codes. Forward migration preserves domain data/credentials and original session absolute deadlines, starts an idle clock, and grants no retrospective recent-MFA credit. Startup is idempotent and PostgreSQL-serialized. Existing lifecycle work performs bounded cleanup; the reset script allowlist was updated but the script was not executed.

Compose persists AUTH_KEY_FILE at `/data/objects/.auth-key` on the existing private volume. Retain that key with encrypted local identity data, restrict host permissions and never share/commit it. Losing/replacing it makes enrolled secrets unreadable; the app fails closed. This is not cloud KMS or managed key-rotation acceptance. STAFF_APP_ORIGIN controls recovery links; request Host headers never choose their origin. AUTH_ALLOWED_ORIGINS is an exact comma-separated allowlist; defaults preserve existing localhost frontend/API origins.

Uvicorn disables forwarded-header interpretation and Nginx strips forwarded client-IP input. Rate limits use the transport peer, which can be the shared local proxy. Real trusted-proxy/client-IP configuration and office-NAT sizing require deployment validation. Nginx adds CSP/framing protection while allowing current blob media/PDF previews and local QR rendering. HTTPS/HSTS/CDN policy remains a production gate.

The existing general worker handles STAFF_SECURITY_NOTICE using existing jobs/outbox resources and the local Mailpit seam. Notices contain fixed event categories, not credentials. Auth audit actions are explicit, minimized and request-correlated; heartbeat/status polling avoids audit spam. Independent audit failure cannot reverse a completed authentication result. SMTP acceptance is not final delivery.

## Verification

Tests use temporary SQLite files, fresh UUID PostgreSQL schemas and an isolated API/UI on ports 8107/3106. Shared demo tables/records/objects/provider caches were not reset. The opt-in real browser test rejects normal port3000 and requires explicit isolated-QA flags. Retained screenshots exclude or mask enrollment keys, QR payloads and recovery codes.

| Check | Result |
| --- | --- |
| Complete backend suite with both auth stores | **554 passed, 1 skipped in169.71 seconds** (Windows native OCR requires Tesseract); subsequent focused final-migration/audit/alert checks: **8 passed in10.05 seconds** |
| New auth plus shared feedback/brand/staff/demo browser checks | **45 passed, 49.5 seconds**, including16 new auth cases |
| Opt-in actual API browser test | **1 passed, 4.6 seconds**; Root sign-in, authorized staff creation, unique QR/manual enrollment, one-time codes, recovery-code reverification, password change/session revocation and new-password sign-in; no page errors |
| TypeScript/Vite release build | Passed |
| Normal release excludes demo simulator | Passed |
| Upload/review contracts | Eight upload and eight review cases passed |
| Repository/Compose/image checks | Passed: tracked-file guard (718 paths), four guard tests, Compose, frontend/backend image builds, Nginx syntax and isolated Linux/Python3.12 HTTP/MFA/encrypted-enrollment smoke |

The first broader run (507 passes/42 skips) was preliminary. The final PostgreSQL-enabled run below supersedes it. No cloud, provider, physical-device, representative load or regulatory acceptance follows from these local checks.

An independent boundary investigator, backend test author, frontend implementer/tester and fresh candidate reviewer were used, with the primary agent integrating. These are scoped assistant checks, not seventeen independent reviewers or teammate approval. Test development found a competing first-enrollment capability flaw; the candidate reviewer found surviving reset links after factor replacement and stale recovery-method state carrying into another account's enrollment. All three were fixed with regressions.

## All-role coverage and skills

Selected current responsibility/check sections from all A–Q dossiers were read. Historical no-code/deployment claims were not adopted; current wiki feature cards and source controlled implementation. Responsibilities were grouped across the actual workstreams above.

| Roles | Applied evidence/scope |
| --- | --- |
| A requirements | Mandatory staff MFA, synthetic-only data, role boundaries; numeric policies remain product defaults |
| B architecture, C security | Existing Core/Cognito boundary and resource allocation; cookie/origin/proxy/replay/secret controls; live AWS gate retained |
| D API, E data | Shared enforcement, atomic counters/replay/lifecycle, forward migration and PostgreSQL races |
| F UI, O visual | Actual desktop/phone renders, accessible code entry, focus/errors, safe setup/recovery presentation |
| G AI, H documents, I KYC | Domain/provider behavior unchanged; regressions preserve ownership, source lineage, explicit human decisions and contact/response distinction |
| J integration | Callers, recovery/notification seams and unknown-outcome handling |
| K audit | Explicit minimized events/correlation, secret exclusion, independent post-outcome capture |
| L reliability/cost | Bounded input/KDF/cleanup/rate work, persisted key, no new paid resource; sizing/cost remains unmeasured |
| M tests, P adversarial | Both SQL stores, real/mock browser checks, races/failures and fresh independent candidate review |
| N diagram | Existing drawing/allocation preserved; no deployment component added or new diagram acceptance fabricated |
| Q integration | Reconciled evidence, source review and coordinated app/wiki proposals |

Relevant skills actually applied: Scrooge query/change-impact/wiki-update, Playwright, Codex Security fix-finding. Unrelated installed skills were not invoked merely to claim coverage.

## Remaining production gates

The plan's cloud increment remains a separate authorized deployment task: real Cognito PKCE/session/subject mapping, refresh/revocation, managed MFA/recovery and phishing-resistant passkeys/security keys need live synthetic acceptance. Existing token validation is not a deployed identity system. Required MFA and documented Cognito passkey constraints remain. No custom push/SMS, remembered-device bypass or unsupported fallback was added.

All-factor loss requires a governed staff-support/identity-proofing process; this change does not add a password-only or administrator-toggle MFA bypass. Organizational Root recovery, incident/unlock procedures, retention, production alerting and comprehensive breach screening remain explicit gates, along with office-proxy sizing, key rotation, HTTPS/CDN policy, physical-device/assistive-technology checks and representative load. No NIST assurance conformance, regulatory compliance or bank production readiness is claimed.

Selected actual screenshots: [desktop MFA](mfa-1440.png), [320px MFA](mfa-320.png), [masked real enrollment](real-setup-redacted.png), [real security settings](real-security.png). QA credentials and generated capabilities are not included in these images.
