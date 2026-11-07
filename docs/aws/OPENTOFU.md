# OpenTofu infrastructure: what is defined, what stays manual

**Transcribe increment, 5 November 2026 (PROPOSED):** [implementation and release gates](slices/transcribe/IMPLEMENTATION.md) add the `transcribe` selection alias and staged audio configuration. Preserve the current `core-audit,imports,channels` selections when adding it. An unbuilt backend now gets a complete workloads preview using the exact live Core digest, explicitly labeled as a planning placeholder; apply builds the new backend and presents a fresh plan with its real digest. Historical sections below retain their original dates and scope.

# Custom sign-in integration — 5 November 2026 (proposed)

The sign-in task branch integrates main `72832fc`'s PR plan gate, merge-to-main apply and SPA/infrastructure rollback modes. The custom UI uses `VITE_COGNITO_USER_POOL_ID` in addition to the public domain/client ID, and optional `VITE_COGNITO_SIGN_IN_UI=hosted` selects the old redirect flow. The shared `scripts/deploy.sh` SPA helper derives the public pool ID from the existing foundation output when unset, including SPA-only releases; it initializes that backend for a state read only and performs no extra plan/apply. The standalone release script requires the ID explicitly. The named `cognito-bundle` CI job retains its required-check identity and now receives a synthetic pool ID/custom mode. See [rollout, compatibility and limits](../auth/custom-sign-in/README.md). This task neither configures AWS/GitHub OIDC nor runs a deployment. A configured merge-to-main pipeline can deploy this PR when a human merges it.

**Status: merged and in use.** Merged through PR #3 at `ab50df0`, and the stacks are applied through the Deploy workflow; see the current [AWS status](AWS-STATUS-AND-NEXT-STEPS.md). The checks described in this file are offline (`tofu fmt`, `tofu validate`, `tofu test` with mock providers). They show that the configuration is internally consistent and matches the fixed manifest. They do not show that it deploys, that IAM works at runtime, what it costs, or that any provider behaves as assumed. `AGENTS.md` still requires an explicit later request and a reviewable resource/permission/cost plan before any deployment.

The allocation follows [the fixed resource manifest](../../architecture/Fixed-Resource-Manifest.md): 21 Lambda deployments, 11 buckets, 29 queues, 2 APIs, 10 schedules, one Aurora cluster (writer + reader), one Cognito pool, one CloudFront distribution + OAC, one WAF web ACL, one ECR repository, two ACM certificates. Counts are asserted by tests.

## Layout

| Path | Role |
|---|---|
| `tofu/modules/manifest` | Single source of truth: bucket, queue, function, schedule and permission data, plus derived names/ARNs. Both stacks read it. |
| `tofu/` (the existing starter, extended in place) | **foundation** stack: KMS, VPC + Aurora (Data API), Cognito, the 11 buckets, the 29 queues, ECR, Route 53/ACM/SES, Textract SNS, EventBridge rules, CloudTrail, alarms, budget. Emits `stack` and `backend_env` outputs. |
| `tofu/workloads/` | **workloads** stack: the 21 Lambdas and per-function roles, SQS triggers, 10 schedules, the CRM REST API and the source HTTP API, CloudFront + OAC + WAF, DNS aliases. Reads the foundation's outputs through remote state. |
| `tofu/modules/s3-bucket`, `sqs-work-queue`, `lambda-function` | Reusable building blocks: a private, encrypted, TLS-only bucket; a work queue with its own dead-letter queue; a digest-pinned image Lambda with its log group and optional provisioned concurrency. The stacks call them with `for_each` over the manifest. |
| `tofu/tests`, `tofu/workloads/tests`, `tofu/modules/*/tests` | Offline tests. Stack tests assert on module outputs (a test cannot see resources inside a child module); each module also has its own tests. |

Two stacks because a Lambda image must exist in ECR before the function can be created: foundation creates the repository, a release step pushes images, workloads references them by digest.

## Manual configuration (not OpenTofu)

Record the owner and the date next to each item as it is done.

| # | Item | Why it is manual | Owner / date |
|---|---|---|---|
| M1 | AWS account, root MFA, billing access; confirm the target account ID | The stack cannot create the account it lives in. The old starter's untracked local state mentions account `426909276917`; confirm the intended account and set `allowed_account_id`. | |
| M2 | Human deploy access | The identity that runs `tofu` must exist first. This account is an Organizations member account, so IAM Identity Center is not available: each developer signs in as their own IAM user and assumes the MFA-gated deploy role through a group. See [AWS-STATE-BUCKET-AND-DEPLOY-ROLE.md](AWS-STATE-BUCKET-AND-DEPLOY-ROLE.md). | |
| M3 | Remote state bucket (versioned, encrypted, public access blocked) | Chicken-and-egg. Backend is `s3` with `use_lockfile = true` (OpenTofu 1.10+, no DynamoDB). Copy `tofu/backend.hcl.example` to the git-ignored `backend.hcl`. | |
| M4 | Domain registration, and the Route 53 hosted zone | Registrar action. This account already has one public hosted zone, `itsag1t7.com`, which must survive any teardown. `hosted_zone_name = "itsag1t7.com"` is a required foundation variable: the stack only looks the zone up and adds and removes its own records in it (certificate validation, the SPA and API aliases). It never creates or deletes a hosted zone or a registered domain; no such resource exists in the code, `scripts/deploy.sh check` and CI fail if one is added, and `deploy.sh` refuses any plan that would change one. Do **not** `tofu import` the zone or the domain, which would put it in the stack's state where a `destroy` could delete it. `domain_name` must be the zone name or a subdomain of it. | |
| M5 | SES sandbox exit and sandbox recipient verification | Support request, not API-driven. The SES domain identity for `itsag1t7.com` and its three DKIM CNAMEs already exist outside OpenTofu and are never created or deleted by the stacks: the code only derives the identity ARN, `scripts/deploy.sh check` and CI fail if an `aws_sesv2_email_identity` resource is added, and `deploy.sh` refuses a plan that changes one. Do **not** `tofu import` the identity or its records. The stack owns only the SES configuration set `<project>-<environment>` and its event destination; the app passes the configuration set on every send. | |
| M6 | Bedrock first-use/Marketplace acceptance; confirm the chosen model is invokable in `ap-southeast-1`; quotas | Account-level, and model availability is an open gate. The workloads stack takes `bedrock_model_arn` (in-region ARN only) and grants nothing while it is empty. | |
| M7 | Service quota increases (Lambda concurrency, Textract, Transcribe) | Approval is human. A new account's low Lambda concurrency makes `reserved_concurrency` fail at apply, so it defaults to unset. | |
| M8 | Aurora application role, grants, schema migrations, synthetic seed | SQL, run through the Data API by a migration runner (not part of this change). D04 grants are an open gate. | |
| M9 | First Root administrator in Cognito (admin-create-user, TOTP) and the matching SQL staff row | Separate controlled bootstrap; credentials must never enter state. | |
| M10 | Secret values (WhatsApp/channel signing key) | OpenTofu creates only the empty secret container (with the channels slice). Set the value with the CLI, at least 32 characters ([aws-channels](slices/channels/README.md) operator step 2); `wa-adapter` answers 503 until it exists. | |
| M11 | Build and push Lambda images to ECR; supply digests as `image_digests` | Build output, not infrastructure. | |
| M12 | Upload the compiled SPA to B01 and invalidate CloudFront | `aws s3 sync` + `create-invalidation` in a release step. | |
| M13 | Confirm the SNS email subscription for alerts | Needs a click in the inbox; until then no alert is delivered. | |
| M14 | Teardown with Governance-lock bypass of B10, residual-charge inspection, AWS Calculator repricing | Needs explicit human approval. | |

## Order of operations (humans run these; nothing here is automated)

1. M1-M4. Confirm the account and domain. Developers then sign in as their own IAM user and assume the deploy role (M2).
2. `tofu -chdir=tofu init -backend-config=backend.hcl`, then review `plan`, then (only when authorized) `apply` for **foundation**. Variables with no default: `environment`, `owner`, `allowed_account_id`, `domain_name`, `alert_email`. Put values in a git-ignored `*.tfvars`: start from `tofu/prod.tfvars.example` and `tofu/workloads/prod.tfvars.example` (plus `tofu/workloads/backend.hcl.example` for the workloads state key). Set `project` explicitly in both stacks; it must match (both default to `g4t1-crm`).
3. M5, M8, M9, M13.
4. M11: build images, push to the ECR repository from the foundation output `ecr_repository_url`, record digests.
5. **workloads** with `enabled_slices = []` first (deploys nothing), then enable one slice at a time, only after its handlers exist: `core-audit`, `imports`, `channels`, `documents-audio`, `ai`, `reminders-kyc-notify`. A slice creates its functions, roles, log groups, queue triggers and schedules. Triggers start disabled (`event_sources_enabled = false`) and schedules start `DISABLED` (`schedules_enabled = false`); switch them on separately after the slice's acceptance tests. `schedule_state_overrides` keeps one schedule in a chosen state regardless of `schedules_enabled` (e.g. `{ "lifecycle-repair" = false }` until staff disable is verified in the account). `enabled_job_kinds` (default `["AUDIT"]`) limits what the publisher sends.
6. M12.

## Open decisions and known gaps

- **Application gaps (not infrastructure).** PROPOSED on `aws/day1-core-audit` (3 November 2026, [record](slices/core-audit/README.md)): `backend/app/lambda_handlers` implements the core-audit slice (`core`, `publisher`, `capture`, `audit-writer`, `auth-worker`); the other 16 handlers refuse every event, so do not enable their slices. `app/runtime.py` replaces the old blanket guard: Lambda must run `APP_ENV=aws` with complete cloud configuration and no local adapter. The slice consumes `AURORA_*`, `COGNITO_*`, `AUTH_ALLOWED_ORIGINS`, `AWS_BUCKET_AUDIT_S3`, `AWS_QUEUE_URL_AUDIT_Q`, `AWS_KMS_KEY_ARN` and `ENABLED_JOB_KINDS`. Runbook scripts exist for M8 (`scripts/migrate-aurora.sh`, which runs `scripts/migrate.py`), M9 (`scripts/seed-cloud.sh --bootstrap-root`, which runs `scripts/seed-cloud.py`), M11 (`scripts/release-images.sh`) and M12 (`scripts/release-spa.sh`); none has been run. `S3PrivateObjects.from_env` reads one `AWS_PRIVATE_BUCKET` while the manifest has separate evidence, audio, transcript and audit buckets; the `AWS_BUCKET_*`, `AWS_QUEUE_URL_*`, `BEDROCK_MODEL_ARN`, `TEXTRACT_*`, `SES_*` and `CHANNEL_SIGNING_SECRET_NAME` variables are PROPOSED names with no consuming code yet. Lambda reserves `AWS_REGION`/`AWS_DEFAULT_REGION`, so they are not set.
- **Publisher destinations.** The manifest says six destination purposes; the job kinds imply eight. The role currently allows all eight (`ingestion, audio-q, doc-q, ai-q, notify-q, audit-q, reminder-q, kyc-q`). Confirm and narrow.
- **Standing cost.** Aurora Serverless v2 (minimum ACU variable, writer + reader), WAF rules, CloudFront, the Aurora managed secret, one KMS key. None is priced; the USD400 budget (Weeks 5-12, no credits) is not re-proven. A budget alert is not a spending cap.
- **KMS and secrets allocation.** One bucket key and one signing-key secret container are proposed; the older "four keys + three secrets" assumption was never approved.
- **WAF scope.** One web ACL, CLOUDFRONT scope, attached to the distribution. The managed common rule set's body-size rule is set to count because API JSON bodies can exceed 8 KB; tune after load tests. Direct requests to `api.<domain>` bypass the WAF (Cognito/Core checks still apply); restricting the API to CloudFront traffic is open.
- **Cognito authorizer.** API Gateway's authorizer is a second layer over Core's own token validation. Whether it accepts the access token with `authorization_scopes = ["openid"]` needs live testing; if not, drop the authorizer and rely on Core.
- **Unencrypted Textract topic.** Completion messages carry job and object identifiers only; the SNS topic is not KMS-encrypted so Textract can publish to it.
- **Channel transport (C11).** PROPOSED on `feat/channels-slice` at `71098ce` ([aws-channels](slices/channels/README.md)): email receipt is defined in `tofu/email_inbound.tofu` behind `inbound_email_enabled` (default false): MX for `inbox.<domain_name>`, the stack's own active receipt rule set and rule (S3 action to B05 `raw/`, scan on, KmsKeyArn unset), the B05 → `mime-q` notification and scoped B05, KMS and queue grants. SES allows one active receipt rule set per region; the account had none on 5 November. The S3-notification guard in `scripts/deploy.sh check` and CI allows exactly that notification. The WhatsApp route `/api/v1/channels/whatsapp` serves the signed test webhook (D-CH3); a real WhatsApp provider stays open.
- **Audit retention.** B10 enables Object Lock. A default retention exists only if `audit_default_retention_days > 0`, and it is always GOVERNANCE, never Compliance.
- **API Gateway access logs** need an account-level CloudWatch role and are not created.
- **Local starter state.** `tofu/terraform.tfstate*` from the starter are untracked and ignored; they list no resources. They are unused once the S3 backend is configured; decline any offer to migrate them.

## Teardown (runbook only; nothing here runs)

1. Set `schedules_enabled = false`, `event_sources_enabled = false`; stop ingress; drain or deliberately discard queues.
2. Disable protections explicitly: `db_deletion_protection = false`, `cognito_deletion_protection = false`, and `db_skip_final_snapshot = true` only if the no-retention decision applies. Buckets use `force_destroy = false`, so empty them first, including every object version and delete marker. B10 needs the approved Governance bypass (M14).
3. `tofu destroy` **workloads**, then **foundation**.
4. Inspect for residue: ECR images, log groups, buckets, snapshots, secrets (pending-deletion windows), KMS keys (deletion window), DNS records, certificates, queues. Stack deletion alone does not prove no residual charge.

## Growing and scaling the allocation

The 11 / 29 / 21 allocation is a design and cost baseline (`architecture/Fixed-Resource-Manifest.md`), asserted by `tofu/tests`. Adding a resource is deliberately small, and deliberately visible:

- **Bucket:** one line in `local.buckets` (`tofu/modules/manifest/main.tofu`: `sse`, `versioned`, `object_lock`, `browser_upload`). Bucket-specific policy statements go in `local.bucket_extra_statements` (`tofu/storage.tofu`). Then update the count in `tests/storage.tftest.hcl` and `tests/manifest.tftest.hcl`, the manifest document and `docs/aws/AWS-MIGRATION.md`.
- **Work queue:** one line in `local.work_queues` (consumer and `max_receive`). The module creates the DLQ and redrive wiring. Update `tests/queues.tftest.hcl`.
- **Function:** one entry in `local.functions`, a handler module under `backend/app/lambda_handlers`, and a role (permission fields drive it). Update `tests/manifest.tftest.hcl` and the workloads test.

Per-function scaling lives in the function, not in the image (all functions share one image):

| Setting | Where | Default |
|---|---|---|
| Memory, timeout | manifest entry (`memory_mb`, `timeout_seconds`); the queue visibility timeout is six times the timeout | per function |
| Reserved concurrency | `reserved_concurrency` (workloads variable). The total may not exceed `account_concurrency_limit` minus 100. | none |
| Provisioned concurrency (pre-warmed, bills while idle) | manifest default or `function_scaling` override | 0 |
| Cap on parallel invocations a queue may cause (2-1000) | manifest default or `function_scaling` override | none |
| Batch size | `batch_sizes` in `tofu/workloads/events.tofu` | 10 |

`function_scaling = { audit-writer = { max_queue_concurrency = 5 } }` in the workloads tfvars is the usual way to tune one function. The queue cap protects Aurora Data API and the provider rate limits from a backlog fanning out to the account limit.

All functions draw from one account-wide concurrency pool. A new account can start far below the default 1000 (M7).

## Automated deploy

`scripts/deploy.sh` runs the order of operations above in one command; `.github/workflows/deploy.yml` runs the same script from GitHub Actions. Both plan first and never run `destroy`; the script asks for typed approval, and the workflow's approval is a merged pull request whose plan passed. Proposed 5 November security release: approved apply now checks/applies database migrations after foundation and before any Lambda image update. Failure stops the remaining release. Plan-only mode lists local migration filenames/checksums without SQL access. [Security release prerequisites, approval and rollback](../auth/cloud-security/README.md#using-github-actions) supersede the earlier manual-only M8 note for this release path. Existing manual migration/bootstrap scripts remain available.

```sh
scripts/deploy.sh check                      # offline: fmt, validate, test for both stacks and every module
scripts/deploy.sh plan                        # checks the AWS account, plans foundation and workloads
scripts/deploy.sh apply                       # plan, type 'apply', apply; builds the image if backend/ changed
scripts/deploy.sh apply --spa                 # also releases the SPA (needs VITE_COGNITO_DOMAIN / VITE_COGNITO_CLIENT_ID)
```

Both commands use `deploy/slices.txt` by default, as the pipeline does. `--slices a,b` replaces that list for one run, so it must name every deployed slice: one left out is planned for removal. It expects the git-ignored files `tofu/backend.hcl`, `tofu/prod.tfvars`, `tofu/workloads/backend.hcl` and `tofu/workloads/prod.tfvars`, refuses uncommitted tracked changes, and refuses credentials for any account other than `allowed_account_id`. It applies the saved plan it showed you, not a fresh one. A stack with no changes is skipped.

**Image change detection.** All functions share one image, and a new digest rolls every deployed function. The script tags the pushed image `backend-<hash of backend/>` and reuses it while `backend/` is unchanged, so a docs-only commit rolls nothing. ECR is the record, so it works from any machine or pipeline run. Default slices are the list in `deploy/slices.txt`: `core-audit`, `imports`, `channels`, `transcribe`, `reminders-kyc-notify`, `ai` and `textract`. All 21 functions have handlers. Keep the list equal to what is deployed: a slice left out is planned for removal.

**GitHub Actions.** Every pull request into main runs `plan` with a read-only role, and the `plan-gate` check fails unless that plan succeeded. Make `plan-gate` a required status check in the Main ruleset so a failing or missing plan blocks the merge (the ruleset's strict policy also makes the pull request current with main before it merges). There is no path filter, because a required check must report on every pull request. A pull request from a fork is not planned (GitHub gives forks no OIDC token), so its gate fails: push the branch to this repository. Merging to main then runs `apply` automatically when `tofu/`, `backend/`, `deploy/` or the deploy scripts changed. There is no approval wait: the reviewed, planned pull request is the approval. The apply job plans again from the merge commit and applies that fresh plan, so a change that landed in AWS since the pull request's plan shows in its run summary. When the merge changes `frontend/` (or `scripts/release-spa.sh`) the SPA is released as well, last, after infrastructure, migrations and the API, so it never runs ahead of them. That needs `VITE_COGNITO_DOMAIN` and `VITE_COGNITO_CLIENT_ID` in the `production` environment; if they are unset the release is skipped with a notice and the run still succeeds. `release-spa.sh` builds in Cognito mode and refuses a bundle that contains local fixture credentials or local-only authentication paths before it uploads anything, and the `cognito-bundle` CI check runs the same build and check on every pull request.

**Destroy guard.** An unattended apply (a merge, or any run with `--yes`) refuses a plan that destroys or replaces any resource, before it applies that stack, and lists what it would remove. Replacing an API Gateway deployment is the one exemption: it is a snapshot of the routes, replaced create-before-destroy whenever a route changes, so it is shown but neither counted nor blocked (deleting one outright still is). A manual run from `main` can set `allow_destroy` (`deploy.sh --allow-destroy`) when a removal is intended, after someone has read the plan. A pull request's plan lists the same resources in its run summary. While no image exists for the current `backend/`, the PR plan previews workloads with the live Core image digest (the images step of `scripts/deploy.sh`), so function code shows as unchanged there; the apply builds the new image and plans again, and the guard on that apply is the backstop. The typed confirmation used by an operator shows the plan and is not blocked. This guard exists because a slice missing from `deploy/slices.txt` once planned 15 destroys on a merge.

**Provider cache.** The Deploy and CRM checks jobs that run OpenTofu point `TF_PLUGIN_CACHE_DIR` at `~/.tofu-plugin-cache` and restore it with `actions/cache`, keyed on the runner OS and architecture plus a hash of the tracked `.terraform.lock.hcl` files. A warm `tofu init` reuses the AWS provider instead of downloading it from the OpenTofu registry (locally: about 16 s cold, under 1 s warm; the provider is roughly 700 MB unpacked). Registry lookups for provider metadata still happen, `init` still checks each cached provider against the hashes in the lock file, and the lock files are not modified. A cache is saved only when its job succeeds, and a cache created on a pull request is visible only to that pull request, so an unreviewed branch cannot seed the cache `main` restores. A new provider version changes the lock files, so it starts a fresh cache (the previous one is used as a fallback and will carry the old version too until GitHub evicts it).

**Choosing slices.** `deploy/slices.txt` lists the deployed slices, and `scripts/deploy.sh` and the workflow both read it. A pull request that edits it shows the effect in its plan, and merging applies it. List exactly the deployed slices: leaving one out removes its functions, and adding one deploys it. **A pull request that adds a slice's handlers must add the slice to this file before the pull request is opened**, so its plan (the `plan-gate` check) covers the new functions and the merge deploys them; follow the slice's runbook for when to turn on its job kinds, queues and schedules. A manual run can override the list with its `slices` input.

**Manual runs** (Actions → Deploy → Run workflow): `plan`; `apply` re-applies main, optionally with `spa` to release the SPA (run it from `main`, which is the only branch `production` accepts); `rollback` and `rollback-spa` are below. Plans are per ref and a newer pull request update cancels the older plan; applies never overlap and are never cancelled. The plan role also needs `ecr:DescribeImages`: when no image is tagged for the current `backend/`, the workloads plan is skipped with a warning and only `apply` builds the image.

**Rollback.** Run the workflow from `main` with `mode: rollback` and `ref` set to the full 40-character SHA of the earlier commit on `main` to return to (the commit of the last good apply run, or `git log`). Optional `slices` overrides that commit's `deploy/slices.txt`. It redeploys that commit's infrastructure, slices and Lambda image with no approval wait, and the apply summary shows the plan. The run refuses a target that is not on `main`, that predates `--rollback` support in `scripts/deploy.sh`, or whose image has left ECR (the 30 most recent images are kept), and `deploy.sh` refuses any plan that deletes or replaces a database, bucket, KMS key, user pool, image repository or secret. **The database is not rolled back.** Migrations are forward-only and `scripts/migrate.py` stops when the database holds a migration the checkout lacks, so a rollback skips them. It is only safe while the newer migrations are backward compatible with the older code; if a migration is the problem, roll forward with a fix pull request. A rollback does not change `main`: the next merge deploys main's code again, so revert or fix on `main` promptly.

**SPA rollback.** `rollback` never touches the SPA. Run the workflow from `main` with `mode: rollback-spa` and `ref` set to the full SHA of an earlier commit on `main` (it must already contain the `spa` command in `scripts/deploy.sh`). It rebuilds that commit's SPA from source, runs the bundle check and uploads it, with no infrastructure, migration or image change, so it is the safe choice for a frontend regression. It rebuilds rather than restoring the previous upload, so it needs the same `VITE_*` variables and the older commit's `npm ci` to still resolve. Release uses `aws s3 sync --delete`, so a tab left open across a release can fail to load an old chunk until it is refreshed. For a full rollback run `rollback` and `rollback-spa`.

One-time setup, by hand (M1-M3 first):

1. IAM OIDC identity provider for `token.actions.githubusercontent.com`.
2. Two roles. `plan`: read-only on state, the resources in the stacks and ECR; trust `sub` = `<sub prefix>:environment:plan` (the prefix is `repo:<org>/<repo>` for a classic repository but `repo:<org>@<org id>/<repo>@<repo id>` when immutable subject claims are on; read it from `gh api repos/<org>/<repo>/actions/oidc/customization/sub`). `deploy`: what `apply` needs, including `ecr:DescribeImages`, `ecr:BatchGetImage`, `ecr:PutImage`; trust `sub` = `<sub prefix>:environment:production` and the deploy branch only.
3. GitHub environments `plan` and `production`. `production` accepts deployments from `main` only and has no required reviewers, because the merge gate replaces them.
4. Variables. `AWS_PLAN_ROLE_ARN` must be a **repository** variable: the plan job is skipped while it is unset, and that test cannot see environment variables. `FOUNDATION_TFVARS` and `WORKLOADS_TFVARS` (the file contents) are environment variables like the backend files: they hold the account ID, domain and alert email, which are identifiers, not credentials. GitHub does not mask variables, so the plan output on every pull request shows those values in plaintext to anyone who can read the repository's Actions logs. Keep the repository private and use a team alias for `alert_email`. Never put a credential in a tfvars file. The `FOUNDATION_*` and `WORKLOADS_*` entries (the two `*_TFVARS` and the two `*_BACKEND`) are needed by both the `plan` and `production` environments. The rest are environment variables: `AWS_DEPLOY_ROLE_ARN`, `FOUNDATION_BACKEND`, `WORKLOADS_BACKEND` (the file contents; identifiers) and `VITE_COGNITO_DOMAIN`, `VITE_COGNITO_CLIENT_ID` (public build values for the SPA release: automatic on a frontend merge, or a manual `apply` with `spa` or `rollback-spa`).

4a. Secret `EDGE_ORIGIN_KEY` (optional, PROPOSED). A random 32 to 128 character string from `A-Z a-z 0-9 . _ ~ + / = -` (for example `openssl rand -hex 32`). It is the value CloudFront sends to the API origin as `X-CRM-Edge-Key`, so Core can trust `CloudFront-Viewer-Address` for the audit source IP. Unlike the tfvars variables it is a real secret, so store it as an **environment secret in both `plan` and `production`**, and the workflow passes it as `TF_VAR_edge_origin_key`. While it is unset, the audit IP stays `NOT_CAPTURED`. Setting it in only one environment makes the other's plan show the key being added or removed. Rotating it is an apply that changes the CloudFront origin and Core's environment together. It sits in OpenTofu state and Core's configuration; a leak only lets a caller with a valid Cognito token fake the IP shown in the audit row.
5. Merge gate. In the Main ruleset, add `plan-gate`, `checks`, `opentofu` and `cognito-bundle` (the last three come from `crm-checks.yml`) under required status checks. Do this only after steps 1-4 work: until `AWS_PLAN_ROLE_ARN` is set the plan and apply jobs are skipped and `plan-gate` fails, so requiring it earlier blocks every merge. Consider also requiring at least one approving review: merging now deploys, and the ruleset currently requires none.

The workflow has run against the account: it has planned and applied through its OIDC roles on each merge to `main` since PR #8 on 5 November, and has been used manually for plan, apply and the assessment modes. Most merge applies succeeded; #8 and #11 failed, #21 and #32 were cancelled, and since PR #25 two failed and were recovered: PR #31 (6 November) on an S3 state-lock conflict, and PR #37 on a missing `ses:CreateReceiptRuleSet` permission for the deploy role. Job names in the run history do not show the mode used, so whether a rollback has ever run is not recorded. See [AWS status](AWS-STATUS-AND-NEXT-STEPS.md) for the run history.

## Checks

```sh
scripts/deploy.sh check
# or by hand:
cd tofu && tofu fmt -check -recursive && tofu init -backend=false && tofu validate && tofu test
cd workloads && tofu init -backend=false && tofu validate && tofu test
cd ../modules/<module> && tofu init -backend=false && tofu validate && tofu test
```

Never run `apply`/`destroy` for validation. Run with no AWS credentials in the environment.
