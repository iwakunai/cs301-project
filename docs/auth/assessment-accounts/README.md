# Assessment accounts - implementation and operator handoff

> **Status update, 6 November 2026 (checked at `main` `53750d6`):** merged through PRs #21 to #24, ending at `bb7841f`. Manual Deploy runs followed on `8128117`, but this page does not yet record whether relink, provisioning or activation completed. The text below keeps its original date and scope. Current deployment status: [AWS status](../../aws/AWS-STATUS-AND-NEXT-STEPS.md).


PROPOSED on feat/assessment-accounts-2026-11-05, initially based on main 941e33b and integrated with main b2d901e (performance, Textract and CI tfvars-variable changes). Source changes are not a deployment receipt. Final commit is identified by the feature branch/PR history. The account operator reported creating admin@crm.com and agent1@crm.com in the existing g4t1-crm-prod pool with verified emails and FORCE_CHANGE_PASSWORD status. No passwords or raw screenshots are retained here. Those existing identities remain untouched. The user explicitly selected a separate assessment pool on 6 November Singapore time to preserve mandatory MFA for ordinary staff.

## Design and limits

The optional g4t1-crm-prod-assessment pool has MFA OFF, admin-only creation, no client secret, SRP/refresh auth, strong passwords, 15-minute access tokens and 1-hour refresh tokens. The existing staff pool remains MFA ON. A second app client is created; no additional Lambda, database, queue, S3 bucket, domain or Cognito trigger is added. The existing regional Cognito API origin supports the custom UI, so no additional CSP origin is needed. Assessment accounts use custom sign-in only; hosted fallback remains for ordinary staff.

A verified issuer selects one of two explicitly configured pool/client verifiers. Signature/issuer/client/token-type/time checks still apply. A SQL subject mapping must match the staff record's internal identityProvider field (staff by default; assessment only on operator-created assessment records). Only admin@crm.com/ADMIN and agent1@crm.com/AGENT are eligible in that provider. Neither email routing nor a browser provider flag grants a CRM role. The normal active-status, ownership, recent-authentication, security-cutoff and session checks remain authoritative on every request. An extra unmapped assessment-pool user is denied. Existing JSON staff records support this field without a schema migration; UserPatch cannot write it.

ASSESSMENT_ROLLOUT selects disabled (default; no assessment resources), staged (pool/client exist, CRM assessment access off), or active (API trusts the second pool and Core permits the two mapped identities). To stop access after resources exist, use staged, not disabled: disabled would propose deleting protected resources. The assessment pool has both deletion protection and prevent_destroy. No deployment/rollback should remove the existing staff pool or data stores.

## Changed paths

- backend/app/assessment.py: exact allowed email/role pairs and internal provider binding.
- backend/app/aws/identity.py and auth_cloud.py: two trusted identity providers, assessment gate and existing staff/session checks.
- backend/app/aws/cognito_admin.py and core.py: read pre-created grading identities without sending invitations; route disable/reconciliation to their actual pool. Root/Admin HTTP role boundaries are unchanged.
- backend/app/cloud_security.py: assessment accounts can manage password/sessions, with no unavailable MFA setup action.
- frontend/src/auth/cognitoCustom.ts, cognito.ts and CognitoSignInPage.tsx: route the two emails to the configured assessment pool, permit password-only completion only for that profile, and preserve refresh/revocation provider selection across reload. Clear old profile state on logout and retain staff authenticator-completion checks.
- scripts/provision-assessment.py: operator preview/apply for exactly two pre-created identities, fixed roles, atomic SQL mapping, duplicate/conflict refusal and independent SERVICE audit capture. No passwords are accepted, set, logged, or stored by this operation. No Root is created.
- tofu/assessment-identity.tofu, outputs and workload authorizer/environment/IAM: optional pool/client, exact trust, scoped existing lifecycle grants and a fatal authorizer precondition if active resources have not been staged.
- scripts/deploy.sh and existing Deploy workflow: reviewed staged/active rollout, public SPA identifiers from state, manual account-linking modes separated from infrastructure apply. The operator job shares the apply concurrency lock, requires main and binds its target/account to foundation output.

## Step 1: stage through the reviewed PR

1. GitHub repository -> Settings -> Secrets and variables -> Actions -> Variables -> New repository variable: ASSESSMENT_ROLLOUT = staged. Retain TRANSCRIBE_ROLLOUT and the complete deploy/slices.txt selection.
2. Open the feature PR against current main. Review CRM checks and both stack plans before another teammate merges. Expected identity additions: one assessment pool and one public client; primary pool MFA remains ON. Workloads may update the Core environment and existing policy resource scopes. The new backend image is shared by the selected functions, so apply may update their image digests; inspect that fresh plan. No data store removal, primary pool replacement, public registration or IAM wildcard grant is required.
3. On merge, the existing pipeline applies foundation, checks migrations, builds/releases the backend and updates workloads, then releases the changed SPA when public Cognito settings are configured. It does not create staff identities or SQL mappings. If a manual infrastructure run is needed: Actions -> Deploy -> Run workflow -> main, mode plan first; ref/slices blank, SPA unchecked, allow_destroy unchecked. After reviewing that plan, mode apply with SPA checked and allow_destroy unchecked.
4. Confirm the new assessment pool exists and that ordinary staff still sign in with MFA. Assessment access is intentionally unavailable while staged.

## Step 2: create users in the assessment pool

AWS Console -> Singapore -> Cognito -> User pools -> g4t1-crm-prod-assessment -> Users -> Create user.

Repeat for admin@crm.com and agent1@crm.com: Don't send an invitation; enter a strong temporary password privately; mark the synthetic email verified; create. A pool cannot directly move local users from the staff pool; these are separate identities with different subjects. Keep the earlier staff-pool entries untouched. Neither source code nor CI needs their passwords. Accounts may remain FORCE_CHANGE_PASSWORD until the operator completes the first sign-in later.

## Step 3: preview and link CRM roles without a Root login

Actions -> Deploy -> Run workflow -> branch main -> mode assessment-preview; ref/slices blank, SPA/allow_destroy unchecked. Review the output: exactly the two fixed email/role pairs, would-create or unchanged. This job reads account/pool/SQL metadata only and performs no infrastructure plan/apply or data writes.

Then run the same workflow with mode assessment-provision. Choosing this mode explicitly authorizes linking the two records. It checks the current AWS account, verifies both pool identities are enabled with verified matching emails and valid subjects/status, then links both in one transaction. Existing matching assessment rows are unchanged; conflicting records abort by default. Only the separate explicit relink option described below permits a matching ACTIVE staff record to move to the assessment provider. Preview is not an approval that bypasses apply-time checks. Roles are ADMIN and AGENT, never ROOT. The job does not change passwords, MFA preferences, clients, ownership, staff outside these two records, or the existing Root. Explicit relinking replaces only the selected grading identity mapping and revokes that user's CRM sessions.

The production OIDC role needs its existing Data API/secret-reference access and AdminGetUser on the new pool. Verify actual role scope before the manual job. If its pool scope is limited to the old pool, the IAM owner must review a narrow extension; no broad IAM permission should be added just to make the job pass. Core's existing lifecycle action set is extended only to the exact new pool ARN. For SDK-derived IAM review, an authorised operator can run the local analysis tool (no upload/apply flag):

    uvx iam-policy-autopilot@latest generate-policies <ABSOLUTE_APP>/backend/app/aws/cognito_admin.py <ABSOLUTE_APP>/backend/app/aws/data_api.py <ABSOLUTE_APP>/scripts/provision-assessment.py --region ap-southeast-1 --account 426909276917 --service-hints cognito-idp rds-data sts --tf-dir <ABSOLUTE_APP>/tofu --pretty

This command is proposed for policy review, not executed or used to upload a policy by this change. The browser-guided operator may run the existing GitHub workflow; assistant AWS CLI access is not required.

## Step 4: activate and finish passwords

1. Set repository variable ASSESSMENT_ROLLOUT = active.
2. Run Deploy/main/mode plan with ref/slices blank and destructive permission unchecked. Review the primary pool's unchanged MFA, second provider on the existing authorizer, API deployment snapshot, Core gate and any unrelated drift before applying.
3. Run Deploy/main/mode apply with SPA checked, ref/slices blank and allow_destroy unchecked. No account linking or password operation is automatic.
4. In a fresh browser, sign in as each grading identity. Enter its temporary password privately, respond to the new-password challenge with a different strong final password, then confirm the proper dashboard. No MFA setup should appear. The user should finish CONFIRMED. Hand over final passwords privately after testing; do not hand over temporary passwords or add them to the PR.
5. Sign out, sign back in, reload and verify refresh/logout work for both identities. Verify ordinary staff still require MFA. Agent1 needs an intentionally assigned synthetic client; create a fresh synthetic workspace as that Agent or use a separately approved reassignment. Existing teammate client ownership is not changed by provisioning.
6. Verify Agent1 cannot access user management or another Agent's client, and Admin cannot create Admins or use Root-only actions. No authoritative banking change is necessary for login acceptance.

## Recovery, verification and cost

Assessment password recovery uses the authorised operator because the prescribed addresses have no inbox. The security UI retains own-password and session controls and explains this recovery path. General user MFA enable/disable and staff reactivation remain separate features.

To stop grading access, set staged and review/apply with an SPA release; existing assessment tokens are rejected by Core on their next request even if previously mapped. Optionally disable the two assessment identities and revoke their sessions through a separately authorised operation. Retain audit and synthetic evidence. Do not delete the pool or edit applied migrations as a rollback shortcut.

This adds Cognito usage and ordinary API/Lambda/SQL/storage usage when exercised; it adds no always-on compute or new spending cap. A valid Cognito login is not proof of correct CRM ownership or full provider acceptance. Local verification receipts are in docs/project/TEST-EVIDENCE.md. Live plan/apply, role permissions, two-pool Cognito authentication, password completion and grading-account data acceptance remain pending until the operator follows these steps.

## Final local receipt - 6 November 2026

Integrated main b2d901e. Full backend1121 passed/56 skipped, one existing warning; foundation45 and workloads66 mocked runs passed. Frontend build and authentication contracts passed after integration, and cloud-security/Textract browser checks14 passed. Active-assessment Cognito build/bundle credential check passed before the main integration; the authentication files were unchanged by that integration. Workflow YAML, shell syntax, diff and publication guards passed. These are local checks, not actual assessment-pool creation, operator-role validation, password completion or live grading acceptance. No supplied password, private external reference, raw session or runtime database is included in the branch.

## Staged-plan review correction - 6 November 2026

The supplied first PR plan showed foundation2 additions (the assessment pool/client) and workloads1 addition/1 change/1 destruction for a create-before-destroy API deployment snapshot and its stage pointer. No staff pool, database, bucket or function was proposed for deletion. Core assessment access was0 and Transcribe remained active. These actions fit staging, but the plan exposed active="false" as a string: OpenTofu unified the optional empty-map/object conditional into a map of strings. Python truthiness would therefore enable the assessment login build flag too early; Core would still reject staged assessment sessions.

The correction makes disabled assessment identity metadata null and preserves the enabled metadata's object/boolean types in both foundation outputs. The SPA release flag now requires both ASSESSMENT_ROLLOUT=active and a real JSON boolean true; it rejects the string false and remains off during staging even if state still reports active. Six new real-shell regression cases reproduced the incorrect flag before the fix. Root infrastructure assertions now check false/true output types explicitly. This is a source correction only, not an AWS apply. PR21 merged at d4268e8 during review. The correction is a follow-up based on that exact merged tree; its own CI/plan must pass before another teammate reviews and merges it. The previous passing preview does not validate this correction.

The fetched merged main d4268e8 has the identical tree to the tested original head c8771c8. Focused correction validation: all38 release tests,45 foundation mock checks and66 workloads mock checks passed, including the six flag regressions and typed staged/active assertions. No AWS calls or apply were made by these checks.

## Operator preview correction - 6 November 2026

The operator supplied the staged apply completion for merged main9c50b16: workloads1 added/23 changed/1 destroyed, including the routine API deployment replacement and Core assessment access0. The new backend digest was sha256:176d62531f1dfb582c3c9d3dabb9034bd193165caca816b5685b4921c0a0d6ad. The excerpt does not include the preceding foundation apply or SPA release. The operator separately confirmed both synthetic users were created and verified in the separate assessment pool; passwords and raw runtime exports are not retained. Live assessment login and CRM linkage remain unverified.

The subsequent assessment-preview failed with a generic error. Offline reproduction through the real script entrypoint identified a deterministic source bug: the account check calls make_client("sts"), but the shared service allowlist omitted STS. It failed locally before the Cognito lookup or SQL transaction. The correction explicitly permits the bounded Singapore STS client while retaining opt-in, region, endpoint and retry guards. It keeps account matching mandatory and does not add IAM permissions or bypass identity/role checks.

Operator failures now identify a fixed stage (foundation-output, aws-account, cognito-client, cognito-admin, cognito-agent or database-link) and an allowlisted error code. Raw exception messages, SDK responses, credentials, SQL values, configuration and stack traces remain hidden. An unacknowledged provision commit still requires outcome reconciliation before retry; nothing automatically retries writes.

The two new complete-entrypoint success cases reproduced the STS refusal before correction. After correction117 focused tests passed across assessment accounts, AWS messaging/client boundaries, cloud runtime and release orchestration. They include both preview/apply through the real client factory, cross-account refusal before identity/database access, existing role/transaction guards, and diagnostic redaction. SDKs and SQL are offline doubles: these checks do not establish live IAM, Aurora advisory-lock or Cognito acceptance. No AWS configuration or data was changed by this source correction.

After teammate review/merge, start a NEW Deploy/main run in assessment-preview mode; re-running an older job retains its old checkout. Keep ASSESSMENT_ROLLOUT=staged and keep both created identities. If the next error identifies a Cognito permission denial, review AdminGetUser on the exact assessment pool for the production workflow role. Do not broaden IAM based on the original generic failure. Only after a clean preview should the operator run assessment-provision, then review activation with an SPA release.

## Existing grading staff relink - 6 November 2026 (PROPOSED)

A subsequent operator preview reached database-link and refused an existing record. The operator's targeted read-only query confirmed admin@crm.com is already ACTIVE/ADMIN with identityProvider=staff and a mapping; no agent1@crm.com record was returned. This is a deliberate conflict guard, not another Cognito/IAM failure. Do not delete the Admin record or directly replace subjects with console SQL.

The follow-up, based on merged main8796872, adds an opt-in relink to the existing manual workflow. The default remains strict. `assessment_relink_existing_staff` defaults false; in assessment-preview it passes `--relink-existing-staff` and remains read-only. In assessment-provision, checking it also passes the separate `--confirm-relink relink-assessment-staff` acknowledgement. CLI apply with the relink flag refuses to read configuration/providers unless both normal provisioning and relink confirmations are present. Merging the code alone never relinks an account.

Only the two fixed emails with their expected ACTIVE roles and a single existing staff mapping are eligible. Duplicate emails, disabled users, role mismatches/ROOT, missing mappings, an unexpected assessment provider or a new subject already owned elsewhere remain conflicts. The existing user row and old mapping are locked inside the operator transaction. Relinking preserves the CRM ID, role, status, display fields, creation time and ownership references; updates provider/version/time; replaces the old subject; revokes existing CRM sessions; and sets a security cutoff rejecting pre-change assessment tokens. Both grading accounts are processed in the same transaction, so a second-account conflict rolls back the first relink and its session revocations. Repeating a completed run reports unchanged. Independent post-commit SERVICE audit distinguishes ASSESSMENT_RELINK from initial provisioning. No Cognito identity is deleted, disabled or modified, and no new IAM scope or schema migration is required.

After reviewed merge, leave ASSESSMENT_ROLLOUT=staged. Start a NEW Deploy/main run in assessment-preview mode, check assessment_relink_existing_staff, and leave ref/slices blank and SPA/allow_destroy unchecked. Expected actions for the reported state: admin@crm.com/ADMIN/would-relink; agent1@crm.com/AGENT/would-create. Review that output before running assessment-provision with the same checkbox. That explicit action ends the old staff identity's CRM access; the new grading login stays unavailable until the later reviewed active rollout and SPA release. Existing synthetic account data remains attached to the preserved CRM user ID. Do not claim the relink or live login is complete from the source merge or local tests.

Local validation for this follow-up:133 focused checks passed across assessment accounts, AWS client boundaries, cloud runtime and release orchestration; workflow YAML parsed and diff checks passed. Runtime SQL/SDK calls were offline doubles; actual PostgreSQL locking, live relinking and password-only login remain pending. The existing cloud policy change and targeted SELECT were operator actions; this source correction performs no AWS changes.
