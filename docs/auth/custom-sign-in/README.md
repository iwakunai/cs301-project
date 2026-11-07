# Custom staff sign-in and authenticator

> **Status update, 6 November 2026 (checked at `main` `53750d6`):** merged through PR #12 at `db682a9`. The text below keeps its original date and scope. Current deployment status: [AWS status](../../aws/AWS-STATUS-AND-NEXT-STEPS.md).


Prepared on 5 November 2026 on `keane/custom-sign-in-and-mfa`, originally based on course main `f42603e` and now integrated with main `72832fc`. The task branch is published for the user's PR; no PR was created or merged by this task. This is proposed code, not a deployment receipt. No AWS configuration, user, password, authenticator or production data was changed. Read the [main integration and deployment-workflow changes](Main-Sync-2026-11-05.md).

The cloud frontend now reuses the existing local sign-in design instead of immediately leaving for Cognito's default password and authenticator screens. Cognito remains the identity provider. The local Docker authentication implementation is unchanged.

## What a staff member sees

1. Enter staff email and password on the CRM's own screen.
2. Cognito verifies the password through the SDK's SRP flow. Incorrect details remain on the password screen.
3. Enter the authenticator code in the existing six-box input. Paste, leading zeroes, keyboard editing and OTP autofill work. A rejected code clears all boxes and restores focus.
4. A new staff member first changes their temporary password if required, then enrolls an authenticator using the QR code/manual key and verifies its code.
5. After successful MFA, the frontend sends Cognito's access token to `/api/v1/auth/session`. The backend must still accept the current active staff record, role and session state before opening the workspace. The browser never chooses its role.

```mermaid
flowchart TD
  A[Existing staff sign-in design] --> B[Cognito SDK: password / SRP]
  B -->|Rejected| A
  B -->|Accepted| C[Authenticator setup or six-digit verification]
  C -->|Wrong code: clear and retry| C
  C -->|Cognito issues tokens| D[CRM API: verify access token]
  D --> E[Current SQL staff / role / session checks]
  E -->|Allowed| F[Agent, Admin or Root workspace]
  E -->|Denied or unavailable| A
```

Help signing in requests Cognito password recovery through the account's established contact. The response avoids confirming whether an account exists. A password reset does not remove MFA. Lost-authenticator recovery goes through an authorized administrator; local recovery codes and Mailpit links are not presented as Cognito features. Existing accounts without a usable recovery contact need administrator assistance.

Pending sign-in is deliberately restarted after reload or three minutes on a challenge screen. Cancel/expiry removes displayed setup material. Passwords and codes are cleared on failures. An interrupted provider transition returns to a fresh sign-in rather than automatically replaying an uncertain challenge or security change.

## Implementation boundaries

| File | Responsibility |
|---|---|
| `frontend/src/auth/AuthShell.tsx` | Shared branded shell for custom cloud sign-in, hosted fallback and callback. |
| `frontend/src/auth/CognitoSignInPage.tsx` | Password, TOTP, enrollment, temporary-password and recovery screens. Reuses CodeInput and AuthenticatorSetup. |
| `frontend/src/auth/cognitoCustom.ts` | Pinned Amplify Auth v6.22.2 SRP/challenge calls, safe errors and temporary memory storage. No custom cryptography. |
| `frontend/src/auth/cognito.ts` | Existing access-token/refresh/logout boundary; adds direct API refresh/revocation and preserves OAuth/PKCE fallback. |
| `frontend/src/auth/CognitoPages.tsx` | Selects the custom page or operator-selected hosted fallback. |
| `tofu/identity.tofu` | Enables SRP on the existing public app client, retaining required TOTP and no client secret. |
| `tofu/workloads/apis.tofu` | Accepts hosted or SDK access-token scopes; includes the scope configuration in the API deployment hash. |
| `tofu/workloads/edge.tofu` | Permits the exact Singapore Cognito API endpoint in connect-src. |

Amplify is used as a frontend library only. No Amplify hosting, CDK stack, identity pool, browser IAM credentials, custom-auth Lambda or new user pool is introduced. This change adds no SQL migration or backend handler. The selected resource allocation is unchanged.

The SDK's temporary token store is installed **after** Amplify.configure, which otherwise resets its storage. It stays in memory and is cleared after token handoff. The pinned SDK's pending-sign-in metadata is also cleared after each transition/cancel, so this UI does not resume an old challenge after reload. A regression checks both the SDK storage-key integration and the absence of persistent access/ID tokens. Review these assumptions before upgrading the SDK.

The existing manager retains access tokens in memory and the refresh token in sessionStorage for this tab only, bounded by the existing one-hour Cognito lifetime. This continues the existing JavaScript-readable refresh-token trade-off, not an HttpOnly-cookie design. Passwords, TOTP codes and enrollment secrets are not placed in localStorage or sessionStorage. Native refresh uses REFRESH_TOKEN_AUTH; logout revokes the refresh token and also ends any older hosted-login cookie. Late refresh responses cannot restore a signed-out session or clear a newly authenticated one. Recent-auth checks still rely on the backend-verified auth_time, not a frontend timestamp reset.

The client refuses to finish if the provider issues tokens without completing a TOTP/setup challenge. Required MFA in the user pool remains the server-side control; a frontend check alone cannot enforce authentication policy.

## Public build settings

| Variable | Meaning |
|---|---|
| `VITE_AUTH_MODE=cognito` | Cloud authentication; unset retains local Docker authentication. |
| `VITE_COGNITO_CLIENT_ID` | Existing public SPA app-client ID. |
| `VITE_COGNITO_USER_POOL_ID` | Existing Singapore pool ID, required for custom sign-in. |
| `VITE_COGNITO_DOMAIN` | Existing hosted domain, retained for OAuth fallback and ending its cookie session. |
| `VITE_COGNITO_SIGN_IN_UI=custom` | Default in Cognito builds. Set `hosted` to rebuild the previous redirect experience. |

These identifiers are public; do not supply access keys, secret access keys or a Cognito app-client secret. `scripts/deploy.sh` obtains the public pool ID from the existing foundation output when it is not supplied, for both a normal release and its SPA-only command. The latter initializes foundation's existing backend for the output read, without planning or applying infrastructure. Standalone `scripts/release-spa.sh` requires it explicitly for custom builds.

The team's main `72832fc` introduces a PR plan gate and automatic apply after merging main, including the SPA when frontend changes. This integration preserves that workflow and passes the optional public settings. Once its AWS/OIDC, environments and variables are configured, **merging this PR can deploy it without another approval prompt**. Opening a PR runs checks/planning, not apply; pushing this feature branch does not deploy. No GitHub/AWS environment or role configuration was changed by this task.

## Ordered future rollout — requires separate deployment authorization

1. Open/review the PR against current main; reconcile any intervening source/infrastructure changes. Confirm the existing account, state, pool/client, deployment baseline and committed deploy/slices.txt. Required CRM checks and the read-only plan gate must pass. Review before merging: a configured main workflow will deploy that merge. Do not reuse a historical saved plan.
2. Review a fresh foundation plan. Expected auth change: add ALLOW_USER_SRP_AUTH to the existing app client while keeping refresh, MFA ON, TOTP and token revocation. No pool replacement, user recreation or authenticator reset is expected.
3. Review a fresh workloads plan. Expected changes: compatible API method scopes, a new API deployment and the exact regional Cognito endpoint in the CloudFront CSP. Preserve the current image digests, enabled slices, queues and schedules.
4. Apply only the reviewed authorized infrastructure changes before releasing the custom SPA. The old hosted SPA remains compatible: API Gateway accepts a match to either openid or aws.cognito.signin.user.admin. Core still verifies the intended client ID and SQL authorization. The latter scope is user self-service, not the CRM Root role.
5. Build/release the custom Cognito SPA using the existing approved release process. This UI change needs no new backend image or database migration; the general deploy script may also propose pending changes from other commits, which must be reviewed separately.
6. Perform live checks with authorized synthetic staff: existing MFA, first-time password/enrollment, wrong/expired codes, password recovery, reload/refresh, idle/absolute expiry, logout, recent-auth return and all three current CRM roles. Confirm password/authenticator replacement and session cutoffs still work. Check actual API/CSP headers and provider throttling. Do not assume a mocked test proves these.
7. Record the actual authorized AWS changes, before/after settings, release commit, verification and remaining work in the team's deployment record.

Rollback: rebuild/release the SPA with VITE_COGNITO_SIGN_IN_UI=hosted. The old OAuth/PKCE implementation, callback and Cognito domain remain available. Keeping the compatible scopes/CSP during rollback avoids invalidating either client flow; do not disable MFA or replace the pool. No AWS operation was performed to prepare this branch.

## Run isolated checks locally

From frontend, in PowerShell:

```powershell
npm ci
npx playwright install chromium
npm run test:cloud-auth
$env:START_CLOUD_SIGNIN_SERVER = '1'
$env:FRONTEND_URL = 'http://127.0.0.1:3106'
npx playwright test tests/browser/cloud-signin.spec.ts
```

The test server supplies only synthetic public Cognito identifiers, uses the actual UI and SRP SDK, and replaces provider/CRM responses in the fixture. Unexpected requests are blocked; no existing demo account or record is changed. The synthetic unsigned JWTs cannot authenticate to AWS. Run the normal local-auth/security regressions in a separate shell without those environment overrides. See [verification and limitations](VERIFICATION.md).

## Rendered previews

These are synthetic local renders, not screenshots of deployed authentication.

![Existing design reused for custom cloud sign-in](screenshots/login-browser.png)

![Custom six-box authenticator screen](screenshots/mfa-browser.png)

[320px login](screenshots/login-320.png) · [390px authenticator](screenshots/mfa-390.png)

Sources: [AWS custom sign-in and challenge steps](https://docs.amplify.aws/react/frontend/auth/sign-in/), [Cognito authentication models and SDK scopes](https://docs.aws.amazon.com/cognito/latest/developerguide/authentication-flows-public-server-side.html), [API Gateway scope matching and redeployment](https://docs.aws.amazon.com/apigateway/latest/developerguide/apigateway-enable-cognito-user-pool.html).
