# Cloud Sign-in & security implementation

> **Status update, 6 November 2026 (checked at `main` `53750d6`):** merged through PR #4 at `1f7ad6b`. The text below keeps its original date and scope. Current deployment status: [AWS status](../../aws/AWS-STATUS-AND-NEXT-STEPS.md).


Security implementation: 4 November 2026; release automation: 5 November 2026. PROPOSED on course branch `keane/security-release`, based on main `ab50df000ce04b52d9795240c38b5b4bcc66c386`. Deployment has not been performed. This change concerns the signed-in Security page; hosted-login branding belongs to the separate teammate task.

## Cause and resulting behaviour

`App.tsx` selected the minimal `CognitoSecurityPage` for Cognito builds, and `auth_cloud.py` deliberately rejected the local password/MFA/session-management paths. The new cloud page offers password changes, verified authenticator replacement and own-CRM-session management through separate Cognito-backed operations. Local password/TOTP/cookie flows remain separate.

The test preview at `/tests/fixtures/cloud-security.html` uses page-memory synthetic responses, never AWS. It is not the deployed CRM. Its normal view has no test toolbar; `?qa=1` explicitly enables role/failure controls. Production builds do not use this HTML entry point.

## Implementation map

| File | Responsibility |
|---|---|
| `frontend/src/auth/CloudSecurityPage.tsx` | Forms, editable input, in-page confirmations, errors, session list and recovery guidance |
| `frontend/src/auth/CognitoPages.tsx` | Select cloud self-service; preserve the separate hosted-login entry and callback |
| `frontend/src/auth/cognito.ts` | Request the self-service scope; end the Cognito cookie session before a new PKCE reauthentication exchange |
| `backend/app/cloud_security.py` | Cloud-only own-account routes, recent-auth/scope checks and bounded setup state |
| `backend/app/aws/account_security.py` | Token-authorized ChangePassword/AssociateSoftwareToken/VerifySoftwareToken; bounded single-attempt calls and sanitized errors |
| `backend/app/auth_cloud.py` | Own-session listing/revocation and credential-change cutoff |
| `backend/migrations/0003_cloud_security.sql` | Add `security_changed_at` and pending MFA metadata; no plaintext setup key |
| `tofu/identity.tofu` | Allow `aws.cognito.signin.user.admin`; MFA remains required |

## API contract

| Route | Behaviour |
|---|---|
| `GET /api/v1/auth/sessions` | At most 100 active sessions of the authenticated staff member, using opaque public IDs |
| `DELETE /api/v1/auth/sessions/{id}` | Revoke only an owned CRM session; recent authentication required |
| `POST /api/v1/auth/sessions/revoke-others` | Revoke other owned CRM sessions; preserve current session |
| `POST /api/v1/auth/cloud/change-password` | `{currentPassword,newPassword}`; signed-in Cognito token, recent authentication and self-service scope |
| `POST /api/v1/auth/cloud/mfa/setup` | Start replacement; return setup ID/key/URI and a 180-second application deadline |
| `POST /api/v1/auth/cloud/mfa/confirm` | `{setupId,code}`; same staff/session/setup, maximum five attempts, six-digit code |
| `DELETE /api/v1/auth/cloud/mfa/setup/{setupId}` | Discard only the current staff/session's matching application setup |

Local credential endpoints stay blocked on cloud. The new cloud-only endpoints return 404 in local mode. Existing session routes branch to the appropriate implementation.

## Security and operational boundaries

- Active staff, current CRM session, origin, body-size, recent-auth and verified JWT scope checks stay server-side. JWT groups never supply CRM roles.
- Self-service Cognito APIs use the caller's access token, not new administrator IAM permissions. The scope name does not grant a CRM administrator role.
- Provider messages, access tokens, passwords, private setup keys and codes do not enter application errors/audit events. Setup keys are returned with no-store headers, kept in component memory, and discarded after completion/cancellation/navigation.
- Setup metadata is persisted because consecutive requests can reach different Lambda environments. One pending setup per staff user plus per-user SQL locks serializes replacement operations. The existing authenticator is replaced by Cognito only when the new code is successfully verified.
- Successful password/MFA changes revoke known CRM sessions and advance a per-user cutoff, rejecting pre-change tokens even if they had never opened a CRM session. Cognito device inventories/global sign-out are not represented as CRM session management.
- Uncertain provider password/verification outcomes revoke CRM access conservatively and are not retried automatically. A lost SQL commit after an external Cognito operation remains a distributed outcome that must be checked by signing in/inspecting the account; no atomic transaction across Cognito and Aurora is claimed.
- Classic hosted UI does not honour `prompt=login`. Reauthentication ends the hosted session, then resumes a fresh authorization-code/PKCE exchange. A stale in-flight refresh cannot restore tokens after local token clearing.
- Recovery text distinguishes password reset, lost authenticator and Root/operator recovery. This increment does not add a local-code MFA bypass or implement an administrator authenticator-reset workflow.
- No Lambda/bucket/queue/API/schedule is added. The database additions are additive; do not edit previously applied migration files.

## Verification

See [the verification record](VERIFICATION.md) for actual results and limits. Desktop and 320/390px standalone component views were inspected with synthetic responses; password rejection/clearing, rejected MFA code reset, MFA success, session confirmation, Escape/focus return and toolbar removal were exercised. These are not live Cognito/Aurora acceptance.

![Desktop synthetic preview](01-desktop.jpg)

## Moving the change to AWS

Changing repository files does not update the live site. The operator must perform all three releases: Cognito configuration, database/backend and frontend. The existing Docker Compose environment is retained.

1. Review the branch, run CI and integrate it through the team's normal review process. Branch publication does not deploy it. This task creates no PR or cloud deployment.
2. In the existing deployment checkout, confirm the account/region and both remote-state backends. Retain the existing project/environment names, app client, pool, database and domain. Use the current production variables, not the synthetic examples.
3. Review the foundation plan for the added allowed OAuth scope. Stop if it proposes unrelated replacements/deletions. Apply only after explicit deployment approval. Do not rebuild the user pool or app client.
4. Migration 0003 must succeed BEFORE deploying the new Core image: its auth queries require the new column. The updated deployment script now runs migration planning and application after foundation and before images/workloads. It targets the existing foundation's database, ignores inherited `AURORA_*` overrides and stops on failure. Verify application SQL privileges on the new table. For a separately operated migration, the existing `scripts/migrate-aurora.sh` remains available.
5. Build/push the Lambda image with `scripts/release-images.sh <existing-Singapore-ECR-repository-URL>`. The defaults cover the five currently inspected core/audit functions. Preserve any additional enabled functions/slices if the deployment has advanced. Review/apply the workloads plan to select the new digest.
6. Build/release the Cognito-mode SPA with `scripts/release-spa.sh <existing-SPA-bucket> <existing-distribution-ID>` and the existing public `VITE_COGNITO_DOMAIN`/`VITE_COGNITO_CLIENT_ID`. Do this after backend routes and the app-client scope are ready. The script checks the bundle and invalidates the entry pages.
7. Sign out and sign in to obtain a token with the new scope; old refresh tokens do not automatically gain it. Run the acceptance checks below with dedicated synthetic staff. Password/MFA changes must be performed by the account owner; never use the shared Root account as an unattended credential-mutation test.

### Using GitHub Actions

After this branch is reviewed and merged, the Deploy workflow applies on merge to main. Review the pull request's plan summary, including the local migration filenames/checksums, before merging; there is no later approval wait. The SPA is released automatically, last, after a merge that changes `frontend/` (set the `VITE_COGNITO_*` variables first); to release or roll it back by hand use **Actions → Deploy → Run workflow** from `main` with mode `apply` and the SPA option, or `rollback-spa`. Keep `deploy/slices.txt` equal to the actual deployed slices (currently observed `core-audit`; `imports` is also deployed per its README). The workflow applies foundation, checks/applies pending SQL, releases the image/workloads and finally releases the SPA. A migration failure stops image/Lambda/SPA updates. A lost commit acknowledgement is a failure requiring a fresh migration plan, never an automatic retry.

The plan job uses no SQL connection; its migration inventory does not establish which files are already applied. Actual pending state and checksum mismatches are checked only during approved apply. Existing migrations are skipped by version/hash. An interactive operator receives a separate SQL confirmation; CI's `--yes` relies on the existing production approval gate.

SQL files are checked out with LF endings and new migration hashes use LF. An existing recorded hash for the exact CRLF representation of the same source is also accepted, allowing a Windows-operated database to move to Linux CI. Recorded hashes are not rewritten; any other content change still stops deployment. No previously applied migration file was edited in Git.

Before first use, confirm the GitHub OIDC roles ([setup](../../aws/AWS-STATE-BUCKET-AND-DEPLOY-ROLE.md#part-3-github-actions-roles-oidc)), the `plan-gate` ruleset check and the `production` environment's branch limit. The deploy role needs Data API transaction/statement permissions on the foundation cluster and access to its secret (plus KMS decrypt where needed); the database identity needs DDL privileges. Do not grant those to the normal Core runtime solely for migration. GitHub apply installs the existing pinned AWS dependencies; a local operator running `scripts/deploy.sh apply` needs Python 3 and `python3 -m pip install -r backend/requirements-aws.txt`. No credentials go in GitHub variables/source files. Current account grants and approval enforcement have not been verified by this task.

Once the Deploy workflow is merged, merging a pull request to main that touches the deploy paths applies it automatically after its plan gate passed, and it releases the SPA too when `frontend/` changed. Pushing this branch still runs CI only. Do not silently change deployed slices to match defaults. This release does not add new Lambdas or storage resources and does not implement privileged lost-authenticator recovery.

## AWS acceptance still required

Test fresh password+MFA reauthentication, wrong/correct current password, actual password-policy failures, authenticator replacement with wrong/correct code, cancellation, session revocation after refresh, pre-change-token rejection, all three roles and cross-user denial. Verify audit outcomes without secret values. Measure provider/SQL latency within Core's timeout and exercise Aurora locking/commit uncertainty. Test recovery-contact delivery separately. No real credentials were changed in this task.

Rollback: restore the prior backend image and SPA together if needed; keep the additive migration and its recorded checksum. Do not drop identity/session metadata or alter old migrations to simulate a rollback. Check security changes already accepted by Cognito before retrying them.
