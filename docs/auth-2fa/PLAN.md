# Staff login and 2FA: research and implementation plan

17 October 2026 (Asia/Singapore). **Original planning snapshot.** Local implementation follows this investigation; see [implemented behavior and actual verification](IMPLEMENTATION.md). The original diagnosis and proposed policies below remain dated planning evidence, not a full repository audit or banking compliance assessment.

Recommended first delivery: staff email and password → server-bound MFA challenge → dedicated authenticator screen with six visual boxes → authenticated workspace. Implement the server challenge and abuse controls before replacing the current form. Add secure recovery, enrollment and session management as subsequent increments; keep the existing Cognito migration boundary.

## 1. Verified repository baseline and wiki limits

| Item | Verified state |
| --- | --- |
| App checkout | `C:/solarc/wiki/Scrooge-Bank-CRM` |
| App source | Fetched main `49dc6fa9fcfc8439d698089d5fac8fc751fd0a5e`, merge of PR #13, dated 17 October 2026 |
| Synchronization | Clean local main fast-forwarded from `b1948ca`; clean local srikar fast-forwarded from `2bc3830`; remote srikar pushed normally to `49dc6fa`. Remote main and srikar independently checked equal with `git ls-remote`. No main push or new merge commit. |
| Planning branch | `plan/auth-2fa-2026-10-17`, based on that main |
| Wiki checkout | `C:/solarc/wiki/CS301LLMWIKI`, clean main `4979f3b8761c7ad0641c2416895cf9d31276a5e7`; fetched and pulled with `--ff-only`, already current |
| Knowledge freshness | Wiki current-status still describes app PR #13 as pending and main as `b1948ca`. Fetched app Git history supersedes that dated publication claim. Wiki history was preserved. |
| Research | Primary guidance and official product documentation accessed 17 October 2026; links below |

Used the wiki's [scrooge-query procedure](https://github.com/kweeyf/CS301LLMWIKI/blob/4979f3b8761c7ad0641c2416895cf9d31276a5e7/.agents/skills/scrooge-query/SKILL.md), index, schema, current status, F1 staff, shared contracts, architecture, requirements, decisions/gaps and migration-security articles. These establish Python/TypeScript, one modular Python Core, mandatory staff MFA, synthetic-only local operation, current role/owner checks and planned Cognito identity. They do **not** establish approved lockout thresholds, idle timeout policy, authenticator recovery policy or deployed Cognito behavior.

Preserve the planned allocation of 21 functions, 11 buckets, 29 queues, two APIs and ten schedules. This plan requires no extra deployment unit. Any future resource addition needs an explicit architecture/cost decision. Original requirements and confirmed decisions continue to control. Relevant wiki references: [F1](https://github.com/kweeyf/CS301LLMWIKI/blob/4979f3b8761c7ad0641c2416895cf9d31276a5e7/.wiki/wiki/features/f1-staff.md), [architecture](https://github.com/kweeyf/CS301LLMWIKI/blob/4979f3b8761c7ad0641c2416895cf9d31276a5e7/.wiki/wiki/topics/architecture.md), [gaps](https://github.com/kweeyf/CS301LLMWIKI/blob/4979f3b8761c7ad0641c2416895cf9d31276a5e7/.wiki/wiki/features/decisions-and-gaps.md), [migration](https://github.com/kweeyf/CS301LLMWIKI/blob/4979f3b8761c7ad0641c2416895cf9d31276a5e7/.wiki/wiki/topics/migration-security.md).

## 2. Current behavior and gaps

These are source observations at the app commit above unless a test is explicitly named. Current source: [auth.py](../../backend/app/auth.py), [schema](../../backend/app/db.py), [staff recovery](../../backend/app/staff_recovery.py), [staff lifecycle](../../backend/app/core.py), [HTTP middleware](../../backend/app/main.py), [login/reset UI](../../frontend/src/auth/LoginPage.tsx), [auth context](../../frontend/src/auth/AuthContext.tsx), [HTTP client](../../frontend/src/api/httpClient.ts), [Cognito validator](../../backend/app/aws/identity.py).

| Area | Already present | Gap to address |
| --- | --- | --- |
| Login | Email, password and six-digit TOTP submitted together; password visibility toggle and autocomplete | No server-side password-first challenge; all three fields share one screen |
| Password verification | Salted PBKDF2-HMAC-SHA256, 310,000 iterations; constant-time digest comparison | Hash format has no algorithm/work-factor version; below current OWASP PBKDF2 recommendation; unknown-user path computes an additional dummy hash, creating timing discrepancy potential |
| Password policy | Reset accepts 12–128 characters and requires upper/lowercase and number | No breached/common-password blocklist observed; composition rule differs from current NIST guidance |
| TOTP | Six digits; 30-second step; previous/current/next step accepted; last accepted step stored | ±1 tolerance broadens acceptance beyond a single 30-second interval; no per-user enrollment/recovery UI; synthetic accounts share a fixture secret |
| Replay | Credential row locked in PostgreSQL; successful step stored in the same transaction as session creation | Existing replay test is sequential SQLite evidence, not concurrent PostgreSQL acceptance |
| Login failures | Counter key is SHA256(client host + normalized email); fifth failed submission sets a 60-second lock and returns 401; a request during that lock returns 429 | No separate account-wide or IP-wide policy; IP rotation changes the key. No observation window or progressive penalty; no Retry-After header emitted by current error handler. Actual client-host behavior behind proxies needs verification. |
| Sessions | Random token; only token digest stored; HttpOnly session cookie; SameSite=Strict; one-hour fixed expiry; CSRF token checked for protected writes | No idle timeout, recent-MFA timestamp, session inventory, remote sign-out or step-up flow. Local cookies explicitly use Secure=False. |
| Revocation | Logout deletes current session; staff departure and successful password reset delete that user's sessions; active staff loaded for each request | Password reset/disable must also revoke future pending challenges; cross-tab expiry UX needs work |
| Recovery | Authorized staff management can queue a single-use 15-minute reset link; reset still needs current TOTP and revokes sessions | This cannot recover a lost authenticator. No self-service forgot-password request or recovery codes observed. Reset OTP throttle is per reset-token digest; requesting a replacement creates a new scope. Issuance needs its own quota. |
| Audit | Minimized failed login/reset events and independent capture after operation outcome | New auth routes need explicit safe event coverage; no alerting/abuse dashboard acceptance established |
| Cloud | Cognito access-token validator library exists | No wired sign-in, MFA setup, subject→active staff binding, refresh/revocation or local-session replacement. AWS startup remains blocked. |

Eight existing isolated SQLite/HTTP tests were run during planning: anonymous/forged identity denial, password/TOTP requirement, sequential OTP replay rejection, session CSRF, single-use recovery/session revocation, Agent recovery denial, reset OTP throttle, minimized failed-login audit. **8 passed in 4.63 seconds.** This does not validate the proposed design, distributed guessing, concurrent PostgreSQL behavior or Cognito.

## 3. Industry examples and what to adopt

These are documented workflow examples, not assertions about every current product screenshot or their private attempt limits. Six boxes are a presentation choice, not an authentication requirement.

| Reference | Documented pattern | Scrooge recommendation |
| --- | --- | --- |
| [Google Accounts / Gmail](https://support.google.com/accounts/answer/185839) | Prompts, authenticator codes, passkeys/security keys and other methods; account verification varies by risk | Show the active method clearly and provide help. Plan phishing-resistant options; don't assume codes are Google's only/default flow. |
| [Google backup codes](https://support.google.com/accounts/answer/1187538) | Alternative sign-in with previously generated backup codes | Offer a separately implemented recovery-code route after secure enrollment, never a dummy fallback button. |
| [GitHub](https://docs.github.com/en/authentication/securing-your-account-with-two-factor-authentication-2fa/accessing-github-using-two-factor-authentication) | Password followed by second factor; sensitive operations can trigger verification; passkeys can satisfy sign-in | Separate the MFA step and plan recent-auth checks for privileged staff actions. |
| [Microsoft work/school](https://support.microsoft.com/en-us/accounts-billing/work-school/sign-in-using-two-step-verification-or-security-info) | Alternate method selection only when a method was previously configured; otherwise administrator help | Show only usable enrolled methods. Initially provide an honest staff-support route. |
| [Cognito TOTP](https://docs.aws.amazon.com/cognito/latest/developerguide/user-pool-settings-mfa-totp.html) | Username/password followed by an additional TOTP page; enrollment requires secret association and code verification | Align the local state machine with password, MFA setup and MFA challenge states. |
| [W3C accessible authentication](https://www.w3.org/WAI/WCAG22/Understanding/accessible-authentication-minimum.html) | Verification fields must support assistance such as paste and autofill | Six visual slots backed by one accessible text input; preserve leading zeroes and password-manager compatibility. |

## 4. Proposed UI and complete state flow

Use a dedicated second screen within the same branded sign-in layout. This works with refresh, phone keyboards and accessible focus more predictably than a mandatory popup. A modal is unnecessary for normal login; reserve confirmation dialogs for security-setting changes.

```mermaid
flowchart TD
  A[Staff email and password] --> B{Server verifies first factor}
  B -->|Invalid| A
  B -->|Temporary cooldown| C[Wait with server retry time]
  C --> A
  B -->|Valid| D[Bound pending MFA challenge]
  D --> E[Authenticator screen: six visual slots]
  E -->|Invalid code, budget remains| E
  E -->|Expired, cancelled or exhausted| A
  E -->|Supported recovery method| R[Separate governed recovery flow]
  E -->|Verified once| F[Create fresh authenticated session]
  F --> G[Current role and ownership checked on requests]
```

1. **Credentials:** heading “Sign in to your workspace”; staff email, password, show/hide, “Continue”, and “Need help signing in?”. Keep email and password on one screen initially. A separate email-only first page adds a request and enumeration risks without an existing federation-discovery need.
2. **Pending:** disable duplicate submission and announce progress. Before verified MFA, there is no authenticated CRM session or access to staff/client data. Clear the password from component state when the server accepts it; never carry it to the MFA page or persist it in storage.
3. **MFA:** heading “Verify it's you”; masked email and “Change account”; instruction “Enter the 6-digit code from your authenticator app”; six visual slots, “Verify and sign in”, short expiry notice, and “Can't use your authenticator?”. Initially that link explains the staff-support process; later it can offer implemented recovery methods.
4. **Input:** one labelled `type=text`, `inputmode=numeric`, `autocomplete=one-time-code` input, exposed to assistive technology, with six decorative slots hidden from it. Accept full-code paste/autofill, optional spaces in pasted codes, leading zeroes, normal caret/select/delete and Enter. Normalize to six ASCII digits before submission. Keep an explicit Verify button; do not submit automatically on digit six in the first delivery.
5. **Wrong code:** remain on MFA page; clear the rejected code and focus the input; “That code wasn't accepted. Check the account in your authenticator and try its current code.” Avoid disclosing which clock step or replay condition failed. Retain the challenge while its budget permits.
6. **Expired or exhausted:** clear pending state and require credentials again. Explain expiry separately from a wrong code. New challenges retain aggregate abuse counters.
7. **Throttled:** disable Verify until server retry time; visible countdown and polite status announcement only at useful milestones. Browser refresh/back/new tab cannot reset server limits. Never report a permanent account lock for a temporary cooldown.
8. **Change account/back:** cancel the old server challenge, clear code/password and return to credentials, optionally keeping the entered email editable. Browser history never contains secrets. Refresh can restore only the pending challenge from its cookie; an invalid challenge restarts safely.
9. **Network uncertainty:** do not automatically resubmit the OTP. Check `/auth/session`; if completed, use that session, otherwise check pending challenge status and ask for an explicit retry/current code. A lost completion response may still have set the session cookie.
10. **Success:** clear challenge cookie and local MFA state, rotate session/CSRF material, route Agent to dashboard and Admin/Root to staff area as today. Validate any future return destination against an internal allowlist.
11. **Accessibility/responsiveness:** visible labels, instructions and inline error linked with `aria-describedby`; heading/input focus on step changes; keyboard operation, useful live regions, visible focus, error text plus color, reduced motion, 200–400% zoom and 320px width. Do not announce a countdown every second. No clipboard read permission or clipboard blocking. [W3C guidance](https://www.w3.org/WAI/WCAG22/Understanding/accessible-authentication-minimum.html), [OTP input implementation guidance](https://web.dev/articles/sms-otp-form).

Keep two timers distinct: “Complete this sign-in in …” is the server challenge lifetime; the authenticator's own rotating code has a different lifetime. Do not show an exact code-expiry timer based only on the browser clock. TOTP has no “Resend code”; the authenticator generates the next one without the CRM sending anything.

## 5. Wrong codes, expiry and proposed numeric policy

[RFC 6238](https://www.rfc-editor.org/rfc/rfc6238) describes time-derived codes, a default 30-second step, bounded validation windows and rejection of a successfully used OTP. A mistyped submission does not tell the phone to rotate its secret or code. The proposed response is to count the failure; retain a still-live challenge for another attempt; destroy that challenge at its limit; consume a valid step atomically after success. A challenge can be killed independently of the authenticator secret.

The following numbers are **recommended Scrooge starting defaults**, not universal industry rules or approved bank policy. Benchmark and tune them with legitimate staff traffic and denial-of-service tests. Cognito's own controls remain provider-owned.

| Control | Proposed local policy | Meaning |
| --- | --- | --- |
| TOTP cadence/window | Keep 30 seconds and existing ±1-step tolerance initially; measure skew before narrowing | A code may remain acceptable across adjacent server steps; “expires exactly after 30 seconds” is inaccurate for this verifier. Monitor server clock synchronization. |
| Pending MFA | 3 minutes from successful password verification; no sliding renewal | Expiry forces fresh credentials. This aligns the UX with Cognito managed-login MFA duration, not the TOTP validity window. |
| Per-challenge OTP budget | 5 rejected code submissions | Fifth failure invalidates that challenge. Reject sixth even if correct; require a new first-factor check. |
| Account failure cooldown | At 5 consecutive password failures: 60 seconds; each failure after a cooldown doubles the penalty to a 15-minute cap | Account key independent of IP. Persist penalty stage; attempts during cooldown neither perform expensive verification nor extend the deadline. |
| Account OTP failures | 10 failures in a rolling 15-minute window across all challenges: 15-minute MFA cooldown | Restarting login cannot reset the limit. Password success alone must not clear OTP counters. |
| Challenge creation | 5 issued challenges/account/15 minutes | At most one active challenge per browser binding; new issuance cancels that browser's old one. Account quota spans browsers. |
| IP/network layer | Initial shared limit 30 auth submissions/minute, burst 10, plus service-wide overload protection | Apply to malformed inputs too; tune for shared office NAT, IPv6 and proxy topology. IP is an extra signal, not account identity. |
| Recovery issuance | 3 requests/account/hour plus 10/IP/hour initial ceiling | Enforce on authorized administrative issuance as well as any future public route; alert on repeated replacement requests. |
| Reset links | Retain single-use 15-minute validity; invalidate older links on replacement | TOTP and aggregate abuse controls remain required for password-only recovery. |
| Authenticated session | Retain 1-hour absolute expiry; add 15-minute inactivity expiry | Warn 2 minutes before idle expiry; user action can extend idle expiry only within the absolute lifetime. Background polling does not count as user activity. |
| Sensitive operation | Require full fresh verification if last strong authentication is older than 5 minutes | Bind verification to the current session and operation scope. Proposed for password/MFA/recovery/privileged staff changes. |

Use server time, atomic counters and accurate `Retry-After`; return safe `retryAt`/`expiresAt` metadata. Do not disclose account existence through different throttle responses. Keep longer-term abuse state separate from the short rolling window. [OWASP authentication](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html) recommends account-associated throttling and considering lockout denial of service.

[NIST SP 800-63B-4](https://pages.nist.gov/800-63-4/sp800-63b.html) distinguishes recommendations from requirements: its general 100-consecutive-failure bound is a ceiling, not a recommended UI retry allowance. If claiming that profile, implement actual authenticator disabling and governed rebinding at the ceiling, rather than endlessly resetting counters after cooldowns. AAL2 recommends overall reauthentication within 24 hours and inactivity within one hour; this plan's shorter timeouts are a product choice. AAL2 also requires offering a phishing-resistant option. TOTP-only delivery must not be labelled NIST AAL2 conformant.

## 6. Full control inventory for implementation and review

Priority: **P0** before shipping the new split flow; **P1** the next security/workflow increment; **P2** planned production capability. All are proposals unless marked existing in section 2.

### Credentials and abuse resistance

- [ ] P0 Generic invalid-credentials result for unknown email, wrong password and inactive staff before first-factor proof; use comparable work paths and benchmark timing rather than claiming constant-time HTTP behavior.
- [ ] P0 Layer account, challenge, IP/network and service-wide budgets; persist counters across processes/restarts; bound storage and expire obsolete records.
- [ ] P0 Atomic creation/update/check of attempt counters; handle simultaneous requests and missing-counter insertion races on PostgreSQL.
- [ ] P0 Bound request size, field sizes, verification CPU and concurrent password hashing; cheap abuse checks precede expensive verification.
- [ ] P0 Correct trusted-proxy configuration; never trust arbitrary forwarded-IP headers. Test the actual Nginx/API path and corporate shared-IP behavior.
- [ ] P1 Replace reset composition rules with a recommended 15–128-character passphrase policy, spaces, password managers/paste and a common/compromised-password blocklist; no scheduled password changes absent compromise. Preserve full password content and document Unicode normalization consistently on creation and verification. NIST allows a lower eight-character minimum when passwords are always part of MFA; 15 here is a project choice. [NIST password guidance](https://pages.nist.gov/800-63-4/sp800-63b/authenticators/).
- [ ] P1 If local custom hashing is retained, introduce a versioned format and rehash-on-login. Prefer benchmarked Argon2id; OWASP's minimum example is 19 MiB, two iterations, parallelism one. If retaining PBKDF2-HMAC-SHA256, benchmark at least 600,000 iterations and preserve legacy verification during migration. Production Cognito owns its password hashes. [OWASP storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html).
- [ ] P1 Graduated bot controls for suspicious traffic with accessible alternatives; no CAPTCHA as the sole defense. No automatic permanent account lock after ordinary typos.

### MFA, enrollment and recovery

- [ ] P0 Password verification creates only a restricted challenge, never a full session. No alternate old route may bypass equivalent limits.
- [ ] P0 Bind challenge to verified user, purpose, credential/security version, random browser secret, expiry and remaining attempts; never trust a browser-supplied role/user ID.
- [ ] P0 Consume challenge and accepted TOTP step atomically with final active-staff check and session creation. Replay through another challenge/browser, reset route or concurrent request must fail.
- [ ] P0 Distinguish invalid code, invalidated challenge, temporary cooldown, expiry and unknown network outcome internally; expose safe actionable messages.
- [ ] P1 Unique random authenticator secret per real user; protected storage, restricted backend access and no plaintext logs. TOTP secrets cannot simply be hashed because verification needs the secret.
- [ ] P1 Enrollment has QR and manual-key options, clear issuer/account label, and a verification code before enabling the factor. Keep new-factor enrollment restricted until verified.
- [ ] P1 Replacing/removing a factor requires recent strong authentication; verify the new factor before retiring the old one, notify the established contact, revoke affected sessions/challenges and record sanitized audit.
- [ ] P1 Recovery codes are cryptographically random, shown once, stored as resistant salted hashes where appropriate, individually single-use, with regeneration invalidating the previous set. Never log/download them automatically. [GitHub recovery-method example](https://docs.github.com/en/authentication/securing-your-account-with-two-factor-authentication-2fa/configuring-two-factor-authentication-recovery-methods).
- [ ] P1 Password recovery and lost-authenticator recovery remain distinct. Resetting a password must not disable MFA. Lost-factor assistance requires an authorized verified staff process, protected Root bootstrap/recovery and no knowledge-based security questions. Do not invent a support identity-proofing policy from code defaults. [OWASP MFA recovery](https://cheatsheetseries.owasp.org/cheatsheets/Multifactor_Authentication_Cheat_Sheet.html).
- [ ] P1 Recovery tokens use secure randomness, digest storage, purpose/user binding, expiry, single use and request quotas; use a configured HTTPS origin instead of a request Host header for links. No automatic login after reset. Revoke sessions/challenges after completion. [OWASP password recovery](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html).
- [ ] P2 Passkeys/security keys as phishing-resistant choices, with enrollment, device-loss, recovery and privileged-staff policy. TOTP remains phishable; six boxes do not improve phishing resistance.
- [ ] P2 If push is ever added, require explicit user intent, number matching, request context and prompt-flood limits. If SMS is added, assess SIM-swap risk and resend/replacement quotas; do not silently downgrade from TOTP.

### Session, browser and transport

- [ ] P0 No password/code/challenge secret in URL, browser storage, analytics, error logs or application audit. Exclude auth fields and recovery pages from session replay tooling.
- [ ] P0 Separate pending-challenge cookie from authenticated cookie; HttpOnly, SameSite, host-only scope; Secure on HTTPS. Apply origin protection to login/challenge endpoints as well as authenticated CSRF checks.
- [ ] P0 Fresh random session/CSRF material only after complete MFA; invalidate any replaced session to prevent fixation. Use exact expiry and server-authoritative revocation.
- [ ] P0 Keep current role, ACTIVE state, ownership and optimistic-version checks for every protected action; recheck after first factor and before final session issuance.
- [ ] P1 Server-enforced idle and absolute timeout, recent-auth timestamp and cross-tab logout/expiry signaling. Background requests cannot silently prolong idle sessions. Protect in-memory drafts on expiry without placing sensitive content in persistent browser storage.
- [ ] P1 Session list/revoke-other-sessions and explicit sign out; revoke all on compromise, password recovery, staff disable or authenticator reset. Define concurrent-session policy rather than imposing an unreviewed single-device rule.
- [ ] P1 HTTPS throughout production; Secure cookies, HSTS after deployment verification, clickjacking protection, reviewed CSP, XSS prevention and `Cache-Control: no-store` on sensitive auth responses. Keep local HTTP exceptions explicitly local. [OWASP session guidance](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html).
- [ ] P1 Allowlisted callback/return URLs, safe referrer policy, CSRF/OIDC state protection and no secrets in redirect destinations.
- [ ] P2 “Remember this device” only after a separate risk decision, with revocable protected device credentials and limits. It must never become a plain browser flag that skips MFA on a shared staff computer.

### Audit, operations and lifecycle

- [ ] P0 Add explicit start/challenge success/failure/exhaustion/cancel/expiry event handling; current middleware only special-cases existing login/reset failure paths.
- [ ] P0 Safe event fields: event type, time, request correlation, outcome, internal actor or privacy-preserving attempted-identity key and bounded reason category. Never include passwords, codes, seeds, tokens or recovery URLs.
- [ ] P0 Independent audit failure must not reverse a completed business outcome; limiter/challenge-store failure must fail closed for new authentication. Avoid claiming accepted audit capture guarantees eventual cloud delivery.
- [ ] P1 Detect password spraying, distributed account guessing, repeated MFA failures after correct password and recovery abuse; deduplicate notifications to avoid alert floods. Establish retention/access and incident unlock procedures.
- [ ] P1 Enforce existing Root→Admin→Agent staff lifecycle boundaries; preserve disabled-staff denial, reassignment and version checks. Security recovery cannot grant access to client data by changing roles.
- [ ] P1 Expire/remove old challenge/session/limiter rows with bounded cleanup using existing lifecycle mechanisms. Do not add a schedule/deployment without revising allocation.
- [ ] P2 Remove shared fixture passwords/TOTP seeds from any real identity environment; controlled invitation/first-password/MFA setup and explicit cloud-startup refusal if a local identity adapter remains.

## 7. Backend contract and architecture fit

Proposed local routes, all under existing `/api/v1/auth`:

| Route | Contract |
| --- | --- |
| `POST /login/start` | `{email,password}`; verify first factor, apply shared limiter; issue a random pending-challenge cookie; return `{nextStep:'TOTP', expiresAt, serverTime}` only after success |
| `GET /login/challenge` | Resolve cookie to safe pending state/expiry; never expose user records or extend expiry |
| `POST /login/verify` | `{code}` plus browser-bound challenge; full validation and atomic consume; return existing AuthSession shape and authenticated cookies on success |
| `POST /login/cancel` | Idempotently invalidate this browser's pending challenge; clear cookie |
| `GET /session`, `POST /logout` | Preserve existing semantics, later extend safe timing metadata for idle/absolute expiry |

Use structured error codes and 429 `Retry-After`, without echoing user inputs. Binding and origin protection apply before authentication. A public random challenge ID alone is not authorization. Never put challenge secrets into GET parameters.

Proposed data additions: `auth_challenges` (digest, browser binding, user, purpose, credential version, created/expires/consumed timestamps, failure count); bounded keyed limiter state (bucket key, window, attempts, penalty stage, locked-until); session issued/last-user-activity/recent-MFA timestamps; a credential security version for revoking outstanding challenges after sensitive changes. Keep secrets out of business `records`/revisions and public projections. Use explicit forward schema migration for existing volumes, not only CREATE TABLE on new databases.

One PostgreSQL transaction locks authoritative credential/challenge rows, checks account cooldown and active staff, consumes the step/challenge and creates the session. Define lock ordering across login/reset/factor change to avoid deadlocks. SQLite serialization is insufficient evidence for PostgreSQL races. Successful password alone cannot reset second-factor abuse state.

During transition either retire the combined `/login` with coordinated callers/tests or route it through exactly the same limiter and verification rules. A compatibility route with weaker policy is unacceptable. Keep UI and API rollout together; do not simulate a security boundary by hiding the OTP field while retaining the password in React state.

## 8. Cognito migration decision

Preserve the planned OAuth2/OIDC authorization-code + PKCE direction. Recommended production path is Cognito managed login plus callback integration; exact six-slot styling may remain a local UI choice because hosted rendering is provider-controlled. A custom Cognito challenge UI is a separate architecture decision, not a silent switch away from PKCE. The existing validator is only one part of integration.

Official [Cognito flow guidance](https://docs.aws.amazon.com/cognito/latest/developerguide/authentication-flow-things-to-know.html) currently documents password lockout after five failures, starting at one second and doubling to approximately 15 minutes; that is different from this local adapter. API challenge sessions default to three minutes; managed-login MFA uses three minutes. Do not promise custom local retry counts or timers are Cognito configuration knobs.

Verify actual TOTP error limits, enrollment, recovery and logout/token-revocation behavior with a synthetic pool before claiming parity. Plan PKCE/state/nonce handling as applicable, exact issuer/client/token-use/signature/expiry validation, key rotation, refresh-token protection and subject→current ACTIVE SQL staff binding. Decide token storage versus an HttpOnly server session deliberately. An unexpired JWT cannot override revoked SQL access.

Current [Cognito MFA guidance](https://docs.aws.amazon.com/cognito/latest/developerguide/user-pool-settings-mfa.html) includes verified-user passkeys as an MFA-satisfying first factor with `WebAuthnConfiguration.FactorConfiguration=MULTI_FACTOR_WITH_USER_VERIFICATION`. Do not repeat the older blanket claim that required MFA and passkeys cannot coexist. Validate SDK/service/region availability and supported flow before adopting it; passkeys are not a second factor appended to password in that documented configuration. Do not assume Cognito supplies the proposed recovery-code inventory.

No AWS credentials, deployment, billable configuration changes, new IAM policy or resource creation are part of this planning task. Keep the startup guard until a genuine cloud runtime replaces local identity/storage/provider seams. Update [AWS-MIGRATION.md](../AWS-MIGRATION.md) in the implementation change for every route/schema/config/identity-contract change.

## 9. Delivery sequence and acceptance

| Increment | Files / scope | Required evidence |
| --- | --- | --- |
| 1. Server challenge and abuse controls | auth.py, db.py/schema migration, errors/main middleware, focused auth tests | No session before MFA; atomic replay/exhaustion/expiry; counters across challenge restarts/IP changes/processes; precise throttle headers; active/revoked staff denial |
| 2. Split sign-in UI | LoginPage, AuthContext, auth types, httpClient, auth styles, browser tests | Six-slot paste/autofill/keyboard/mobile, focus/errors/back/refresh, retry/expired/network uncertainty and correct role routing |
| 3. Credential and session policy | Hash/policy migration, session metadata/idle warning/revocation, staff/reset seams | Legacy-hash compatibility, password manager use, blocklist, reset/factor/session revocation, idle versus absolute timeout |
| 4. Enrollment and safe recovery | Separate setup/recovery interfaces; security management and notification seams | Unique factor, verified setup, single-use recovery, protected factor replacement, governed lost-device/Root process and no privilege bypass |
| 5. Cloud identity and phishing resistance | Existing Cognito seam, PKCE/callback, runtime integration and migration contracts | Actual synthetic Cognito acceptance; subject mapping, revocation, auth flows, key rotation and adopted passkey configuration; separate authorized cloud task |

Focused acceptance matrix for increments 1–4:

1. Correct first factor, wrong password, unknown email and disabled staff; no account enumeration through body/status/obvious timing differences.
2. No challenge/no cookie, stolen identifier without browser binding, tampered purpose, cross-user code, expired/cancelled challenge and forged browser role.
3. Six-digit leading-zero code; wrong/short/long/non-ASCII/malformed codes; rate limiting also covers malformed requests.
4. Current/previous/future step boundaries and clock skew; no uncontrolled tolerance widening; successful replay denied in another browser, challenge and reset flow.
5. Concurrent valid-code submissions yield exactly one session; concurrent failures cannot undercount; PostgreSQL tests for new counter/challenge rows and reset/login ordering.
6. Fifth invalid OTP consumes challenge; sixth correct OTP rejected. New challenge/IP/browser/restart cannot erase aggregate counters. Cooldown does not extend on blocked probes.
7. Credential change, staff disable and recovery completion between the two steps invalidate pending authentication.
8. Refresh/back/cancel, multiple tabs and account change; no stale MFA response can sign a different pending account in.
9. Verification success with response lost, timeout before server receipt and 5xx ambiguity; no blind OTP resubmission or duplicate session creation.
10. Expiry warning, foreground interaction versus background polling, absolute limit, clock manipulation, logout and cross-tab invalidation; server remains authoritative.
11. Recovery expired/replaced/used tokens, quotas across reissuance, wrong TOTP, disabled staff, role denial and all-session revocation; password reset cannot remove MFA.
12. Protected cookie attributes on HTTPS, origin/CSRF rejection, no-store, open-redirect denial and auth/body/token log-redaction checks.
13. Keyboard-only and screen reader code entry; paste/autofill and caret editing; 320/390px and desktop, zoom, high contrast, reduced motion and inline error recovery. Inspect actual rendered screens.
14. Audit unavailable after successful authentication preserves the committed outcome; limiter/database unavailable denies new authentication; logs remain redacted.
15. Existing Agent/Admin/Root, ownership, versions, recovery and local-cloud refusal regressions stay green; no demo reset or fixture identity switching.

Run relevant backend checks and frontend TypeScript/build after implementation, plus actual browser checks for UI changes. Broaden only for affected contracts/failures. Current eight passes are baseline evidence; none of the new matrix is claimed passed.

For implementation publication: app code/tests/docs/AWS migration notes travel in one topic PR; directly affected wiki knowledge travels in a separate linked proposal, with exact app head and PROPOSED status until main merge is verified. Refresh F1/shared-contracts/migration/current-status and run wiki checks under its update workflow then. This planning document does not change shared implementation facts, so no empty wiki PR was created. No PR, commit or plan-branch push was performed in this planning task.

## 10. Decisions retained for implementation

- Adopt dedicated password → MFA screens, six visual slots, one accessible input and explicit Verify.
- Use server challenge state and the proposed local numeric defaults as the initial design; record them as product policy before implementation, not as an instructor/bank mandate.
- Keep existing local one-hour absolute session cap and propose 15-minute idle expiry; do not silently extend sessions to a full working day.
- Lost-authenticator support initially remains an honest assisted process; self-service recovery needs its own reviewed implementation and role/identity-proofing rules.
- Keep mandatory MFA and the Cognito/PKCE architecture; evaluate passkeys during cloud identity integration. No claim of production readiness, regulatory compliance or NIST assurance conformance follows from this plan.
