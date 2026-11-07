# OpenTofu AWS Integration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Define the fixed AWS resource allocation (21 functions, 11 buckets, 29 queues, 2 APIs, 10 schedules, Aurora, Cognito, CloudFront/WAF) as reviewable OpenTofu code, and document which pieces stay manual.

**Architecture:** Two OpenTofu root stacks in `tofu/`. `foundation` holds stateful, slow-changing resources and is the existing `tofu/` starter extended in place. `workloads` holds Lambdas, APIs, event sources, schedules and the edge, and consumes the foundation's outputs. Splitting them solves Lambda's need for an image in ECR before the function exists. All resource counts come from one `manifest` data file, and offline `tofu test` suites (mock provider, no credentials) assert the counts and the security invariants. Humans run `tofu apply`; CI never gets AWS credentials.

**Tech Stack:** OpenTofu >= 1.12 (starter pin; native S3 locking needs >= 1.10), `hashicorp/aws ~> 6.66`, S3 backend with `use_lockfile`, Route 53, GitHub Actions (fmt/validate/test only).

**Spec:** `docs/aws/AWS-MIGRATION.md` (stages 3-8), `architecture/Fixed-Resource-Manifest.md`, `docs/aws/AWS-ADAPTERS.md`, `AGENTS.md`. Checked out at `/Users/kaekae/Desktop/Coding Projects/project-2026-27T1-g4-t1`, branch `keane-and-srikar`, commit `724f4b2bdc1b5c6fe86fad7894eedca6cb569db0`, working tree clean. Unavailable: the original course Word/Excel brief, the live AWS account state, and the draw.io tabs (not parsed; the markdown manifest was used).

## Global Constraints

- Region `ap-southeast-1` only. The one exception is `us-east-1` through a provider alias, for the CloudFront ACM certificate and any CLOUDFRONT-scope WAF.
- One environment: 21 Lambda deployments, 11 S3 buckets, 29 SQS queues (13 work + 13 consumer DLQ + 3 delivery-failure), 1 Aurora cluster (1 writer + 1 reader, 2 private AZ subnets), 2 API Gateway APIs (1 REST CRM + 1 HTTP mock-source), 10 schedules, 1 Cognito pool, 1 CloudFront distribution + 1 OAC, 1 WAF web ACL, 1 ECR repo, 2 ACM certs, 1 Textract SNS topic, 1 EventBridge default-bus rule set.
- Lambdas run **outside** the VPC (Data API, no NAT). Only the Aurora subnets are in the VPC.
- Per-function IAM roles, least privilege. No `Action: "*"` with `Resource: "*"`. No static AWS keys anywhere.
- `AGENTS.md`: no deployment, `tofu init -backend` against real state, `apply` or `destroy` as ordinary setup or CI. This plan produces reviewable code. The first real `plan` or `apply` needs an explicit later user request.
- **Branch:** all work happens on a new branch `infra/opentofu-aws-2026-10-29`, created from the current `keane-and-srikar` (commit `724f4b2`). Nothing is committed to `keane-and-srikar` or `main`. No push and no pull request unless the user explicitly asks.
- **`tofu apply` and `tofu destroy` are never run, for validation or anything else.** Validation is offline only: `tofu fmt -check`, `tofu init -backend=false`, `tofu validate` and `tofu test` with mock providers. No `tofu plan` against real AWS, no real backend init, and no AWS credentials in the environment while these run.
- Never commit state, `*.tfvars`, plans or secret values (`.gitignore` already covers them). Secrets are created as empty containers and filled by hand.
- The startup guard in `backend/app/main.py:12-13` stays. No function may be enabled until a real Lambda handler and cloud adapters exist.
- All resources carry tags `Project`, `Environment`, `Owner`, `ManagedBy=opentofu`. Buckets use `force_destroy = false` and no Compliance-mode retention.
- Changes to resources, permissions or configuration update `docs/aws/AWS-MIGRATION.md` (actual map, worklist, dated change log) in the same change.
- The USD400 budget (Weeks 5-12, no credits) is not re-proven by this work. Standing-cost choices are flagged as variables, not silently fixed.

## Manual vs OpenTofu

### Configure manually (not OpenTofu)

| # | Item | Why it stays manual |
|---|---|---|
| M1 | AWS account, root MFA, billing access, confirming the target account ID | Cannot be created by the stack that lives inside it. The starter's untracked local state shows account `426909276917`, so confirm it is the intended one and pin `allowed_account_ids`. |
| M2 | Human deploy access (IAM Identity Center or IAM users/groups) | The identity that runs `tofu` must exist first. The starter once created and destroyed an IAM group `devs`; decide the real mechanism. |
| M3 | Remote state bucket (versioned, SSE, public access blocked) | Chicken-and-egg. Use the `s3` backend with `use_lockfile = true`, so no DynamoDB table. Not a resource of the stack it stores. |
| M4 | Domain registration, and NS delegation if registered outside Route 53 | A registrar action. The hosted zone and every record in it are OpenTofu. If registered via Route 53, `tofu import` the auto-created zone instead of creating one. |
| M5 | SES sandbox exit (support request) and sandbox recipient verification | Not API-driven. Domain identity, DKIM and MX records are OpenTofu. |
| M6 | Bedrock: first-use/Marketplace acceptance, verify the chosen model is invokable in `ap-southeast-1`, quota requests | Account-level, and availability is an open gate in the docs. The code takes the model ARN as a variable and scopes IAM to it. Sources: [in-region Singapore post](https://aws.amazon.com/blogs/machine-learning/introducing-anthropic-models-on-amazon-bedrock-for-in-region-inference-in-seoul-and-singapore/); cross-region profiles are rejected by `AWS-ADAPTERS.md`. |
| M7 | Service quota increases (Lambda concurrent executions, Textract, Transcribe) | Approval is human. New accounts often have a low Lambda account concurrency, which makes `reserved_concurrent_executions` fail at apply. Check before Task 9. |
| M8 | Aurora app role, grants and schema migrations, synthetic seed | SQL, not infrastructure. Run through the Data API with a migration runner (separate from this plan). D04 grants are an open gate. |
| M9 | First Root administrator in Cognito (admin-create-user, TOTP enrollment) and the matching SQL staff row | The docs call it a separate controlled bootstrap. Credentials must never enter state. |
| M10 | Secret values (channel HMAC key, WhatsApp transport credentials) | OpenTofu creates empty `aws_secretsmanager_secret` containers. Values go in with the CLI. WhatsApp transport (C11) is still undecided. |
| M11 | Lambda image build and push to ECR, and the digest handed to `workloads` | Build output, not infrastructure. The ECR repo is OpenTofu. |
| M12 | SPA build upload to B01 and CloudFront invalidation | `aws s3 sync` and `create-invalidation` from a release step. Buckets and distribution are OpenTofu. |
| M13 | SNS email-subscription confirmation for budget and alarm alerts | Needs a click in the inbox. |
| M14 | Teardown with Governance-lock bypass of B10, residual-charge inspection, AWS Calculator repricing | Needs explicit human approval and judgment. Runbook only. |

### Provision with OpenTofu

- **`foundation` (the existing `tofu/` root):** KMS keys, VPC + 2 private DB subnets + SG, Aurora cluster + 2 instances with the Data API HTTP endpoint on and an RDS-managed master secret, Cognito pool/client/domain with TOTP MFA required, the 11 buckets (policies, versioning, SSE-KMS, public-access block, B10 Object Lock Governance, lifecycle), the 29 queues with redrive, ECR, Route 53 zone, ACM certs, SES domain identity and configuration set, the Textract SNS topic, EventBridge rules, CloudTrail into B09, budgets, alarms and log groups.
- **`workloads` (`tofu/workloads/`):** 21 Lambdas with per-function roles, SQS event-source mappings, the 2 API Gateways, 10 Scheduler schedules, CloudFront + OAC + WAF, DNS aliases.

## File Structure

- Modify: `tofu/main.tofu` (starter: provider only; add the `us_east_1` alias and `allowed_account_ids`)
- Modify: `tofu/versions.tofu` (keep `>= 1.12` and `~> 6.66`; add the `backend "s3"` partial block)
- Preserve: `tofu/.terraform.lock.hcl`
- Create: `tofu/manifest.tofu`: single data source for bucket, queue, function and schedule definitions (locals)
- Create: `tofu/{network,database,kms,storage,queues,identity,dns_email,providers,observability,outputs}.tofu`
- Create: `tofu/tests/*.tftest.hcl`
- Create: `tofu/workloads/{main,versions,functions,iam,events,schedules,apis,edge,outputs}.tofu`
- Create: `tofu/workloads/tests/*.tftest.hcl`
- Create: `tofu/backend.hcl.example`, which holds no real bucket name
- Create: `docs/aws/OPENTOFU.md`: runbook, manual checklist, apply order, teardown
- Modify: `docs/aws/AWS-MIGRATION.md` (§4 and the stage 3 row: OpenTofu is the chosen IaC owner, replacing the SAM recommendation; add a change-log entry), `docs/project/TEAM-DEVELOPMENT.md` (last section), `docs/aws/AWS-ADAPTERS.md` (step 7 wording), `AGENTS.md` (the "final IaC owner" sentence; needs user sign-off), `.github/workflows/crm-checks.yml`
- On plan approval, copy this file to `docs/archive/plans/2026-10-29-opentofu-aws-integration.md`.

## Review Focus

1. **Lambda concurrency quota.** A new account's low default concurrency makes the plan apply but fails on `reserved_concurrent_executions`. Expected: a documented precheck (M7), and reserved concurrency set from a variable, defaulting to unset. Pinned in Task 9.
2. **Crash loop on a guarded image.** The current image refuses to start when `AWS_LAMBDA_FUNCTION_NAME` is set. Expected: schedules default to `DISABLED`, event-source mappings default to `enabled = false`, and slices turn on only after their handler exists. Pinned in Task 9.
3. **Secrets in state or Git.** The Aurora master password and Cognito users must not land in state or tfvars. Expected: `manage_master_user_password = true`, secret containers with no version resource, no `password` or `secret` literals in `.tofu` files. Pinned in Task 2 and Task 10.
4. **Failed or unsafe teardown.** Object Lock Governance and versioned buckets block `destroy`, while a casual `force_destroy` or skipped final snapshot silently loses data. Expected: `force_destroy = false`, `deletion_protection = true` by default, with both overridable only through explicit variables and documented in the teardown runbook. Pinned in Task 2, Task 3 and Task 10.
5. **B06 processing-prefix write path and event loops.** Browser and adapter roles must not write `processing/`, and no bucket notification may match its own output prefix. Expected: an explicit deny on `processing/` for every role except Audio Start, and no S3-notification-to-Lambda loops. Pinned in Task 3 and Task 8.

---

### Task 0: Scaffolding, test harness and CI

**Files:**
- Modify: `tofu/versions.tofu`, `tofu/main.tofu`, `.github/workflows/crm-checks.yml`
- Create: `tofu/backend.hcl.example`, `tofu/tests/scaffold.tftest.hcl`

**Interfaces:**
- Produces: variables `project` (default `"g4t1-crm"`), `environment`, `owner`, `allowed_account_id`, and `local.tags`. The AWS providers are the default (`ap-southeast-1`) and `aws.us_east_1`.

- [ ] **Step 0: Create the working branch.** Run `git status` and confirm the tree is clean (it was at `724f4b2`), then `git switch -c infra/opentofu-aws-2026-10-29` from `keane-and-srikar`. Copy this plan to `docs/archive/plans/2026-10-29-opentofu-aws-integration.md` and commit it as the branch's first commit. Run `env | grep -i '^AWS_'` and expect no credentials; if any are set, unset them in the shell used for the tofu checks.
- [ ] **Step 1: Write the failing test.** `scaffold.tftest.hcl` uses `mock_provider "aws" {}` and `mock_provider "aws" { alias = "us_east_1" }` with `command = plan`. Assert `local.tags` has the keys `Project`, `Environment`, `Owner`, `ManagedBy`, and that the default region is `ap-southeast-1`.
- [ ] **Step 2:** Run `cd tofu && tofu init -backend=false && tofu test`. Expected: FAIL (variables and locals undefined).
- [ ] **Step 3:** Add the variables, `locals.tags`, the aliased provider, and `default_tags`. In `versions.tofu`, add `backend "s3" {}` as a partial block with no values, so `-backend=false` still validates. Do not touch the lock file. The starter's empty local `terraform.tfstate` stays untracked and ignored. Move it aside rather than migrating it.
- [ ] **Step 4:** Rerun `tofu test`. Expected: PASS. Also run `tofu fmt -check -recursive` and `tofu validate`.
- [ ] **Step 5:** Add a CI job to `crm-checks.yml` that runs `tofu fmt -check -recursive`, `tofu init -backend=false`, `tofu validate`, `tofu test` in `tofu/` and `tofu/workloads/`. It gets no AWS credentials and uses `permissions: contents: read`. Pin the setup action by commit SHA, as the other steps do. Look the SHA up at implementation time, never from memory.
- [ ] **Step 6:** Run `python scripts/check-repository.py` and confirm it still passes and flags no `tofu/` file. Commit `chore(tofu): scaffold stack, test harness and CI checks`.

### Task 1: Resource manifest as data, with count assertions

**Files:**
- Create: `tofu/manifest.tofu`, `tofu/tests/manifest.tftest.hcl`

**Interfaces:**
- Produces: `local.buckets` (map keyed by diagram ID: `spa, source-s3, raw, quarantine, mime, audio, transcript, evidence, trail-s3, audit-s3, artifacts`), `local.work_queues` (13 keys), `local.delivery_failure_queues` (3), `local.functions` (21 keys: `core, publisher, capture, manifest, fetch, processor, email-adapter, wa-adapter, audio-start, audio-result, ai-worker, reminder-due, reminder-worker, doc-start, doc-result, due-sweep, kyc-worker, notify-worker, feedback-worker, auth-worker, audit-writer`), `local.schedules` (10 entries mapping to the function table in `Fixed-Resource-Manifest.md`).

- [ ] **Step 1:** Test `manifest_counts`: `length(local.buckets) == 11`, `length(local.work_queues) == 13`, `length(local.delivery_failure_queues) == 3`, `length(local.functions) == 21`, `length(local.schedules) == 10`. Test `schedule_targets_exist`: every schedule target is a key of `local.functions`.
- [ ] **Step 2:** Run `tofu test -filter=tests/manifest.tftest.hcl`. Expected: FAIL.
- [ ] **Step 3:** Write the locals, copying the names and IDs from `Fixed-Resource-Manifest.md` verbatim. Bucket names are `${project}-${environment}-${id}-${account_id}` (S3 names are global).
- [ ] **Step 4:** Rerun the tests. Expected: PASS.
- [ ] **Step 5:** Commit `feat(tofu): fixed resource manifest as testable data`.

### Task 2: Network and Aurora with Data API

**Files:**
- Create: `tofu/network.tofu`, `tofu/database.tofu`, `tofu/tests/database.tftest.hcl`

**Interfaces:**
- Consumes: `local.tags`.
- Produces: outputs `aurora_cluster_arn`, `aurora_secret_arn` (the RDS-managed secret), `aurora_database` (`"crm"`). Variables `db_instance_class` (default `db.serverless`, min/max ACU as variables) and `db_deletion_protection` (default `true`).

- [ ] **Step 1:** Tests:
  - exactly 2 `aws_rds_cluster_instance`
  - `enable_http_endpoint == true`
  - `manage_master_user_password == true`
  - `storage_encrypted == true`
  - `deletion_protection == true` by default
  - 2 private subnets in 2 distinct AZs
  - no route to an internet gateway
  - no `publicly_accessible` instance
- [ ] **Step 2:** Run the test. Expected: FAIL.
- [ ] **Step 3:** Implement VPC, 2 private subnets, DB subnet group, SG with no ingress (Data API needs none) and the Aurora PostgreSQL cluster with 2 instances. Do not add RDS Proxy. Call out the sizing and serverless auto-pause tradeoff in `docs/aws/OPENTOFU.md`; it is a standing cost against the USD400 cap.
- [ ] **Step 4:** Run the tests. Expected: PASS. Run `tofu validate`.
- [ ] **Step 5:** Commit `feat(tofu): private network and Aurora cluster with Data API`.

### Task 3: KMS and the 11 buckets

**Files:**
- Create: `tofu/kms.tofu`, `tofu/storage.tofu`, `tofu/tests/storage.tftest.hcl`

**Interfaces:**
- Consumes: `local.buckets`.
- Produces: outputs `bucket_names` (map by diagram ID), `bucket_arns`, `kms_key_arns`. KMS granularity (the docs reject the old "four keys + three secrets" design) is a variable-driven choice: default to one key for bucket SSE, plus the B05 exception. Record the decision as open in the docs.

- [ ] **Step 1:** Tests:
  - every bucket has a public-access block with all four flags true, an SSE configuration, and a TLS-only policy statement
  - every bucket except `spa` has versioning enabled (`spa` is also versioned if CloudFront rollback is wanted; decide and assert)
  - only `audit-s3` has `object_lock_enabled` and Governance default retention, with no `COMPLIANCE` anywhere
  - `force_destroy == false` for all
  - the `audio` bucket policy denies `s3:PutObject` on `processing/*` to every principal except the Audio Start role
  - no `aws_s3_bucket_notification` filter matches its own output prefix
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement with a `for_each` over `local.buckets`. Per-bucket attributes (lock, lifecycle, prefix policy) are fields in the manifest, not branches in the resource. `spa` is readable only by CloudFront OAC (the OAC policy is attached in the `workloads` stack through a documented ordering step; add `aws_s3_bucket_policy` there).
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit `feat(tofu): KMS and 11 private buckets with lock and prefix controls`.

### Task 4: The 29 queues

**Files:**
- Create: `tofu/queues.tofu`, `tofu/tests/queues.tftest.hcl`

**Interfaces:**
- Consumes: `local.work_queues`, `local.delivery_failure_queues`.
- Produces: outputs `queue_urls`, `queue_arns` (by diagram ID, including DLQs). Per-queue `visibility_timeout_seconds` is a manifest field and must be at least 6x the consumer function timeout.

- [ ] **Step 1:** Tests:
  - total queues == 29
  - every work queue has a `redrive_policy` pointing at its `dlq-*` with `maxReceiveCount` set
  - every queue has SSE enabled
  - `visibility_timeout_seconds >= 6 * consumer timeout`
  - an `aws_sqs_queue_redrive_allow_policy` exists on each DLQ
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement. Create DLQs first, then work queues. Add DLQ alarms in Task 6.
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit `feat(tofu): 13 work queues, 13 DLQs and 3 failure queues`.

### Task 5: Cognito, Route 53, ACM and SES

**Files:**
- Create: `tofu/identity.tofu`, `tofu/dns_email.tofu`, `tofu/tests/identity.tftest.hcl`

**Interfaces:**
- Produces: outputs `cognito_user_pool_id`, `cognito_client_id`, `zone_id`, `cert_arn_cloudfront` (us-east-1), `cert_arn_api` (ap-southeast-1), `ses_identity_arn`, `ses_configuration_set`. Variable `domain_name`.

- [ ] **Step 1:** Tests:
  - `mfa_configuration == "ON"` with software-token (TOTP) enabled and SMS disabled
  - the client has no secret (PKCE public client), the authorization-code grant only, no implicit flow
  - callback URLs are HTTPS only, except an explicit `localhost` variable that defaults to empty
  - 2 ACM certs, one per region
  - SES DKIM records are created in the zone
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement. Cognito self sign-up is off (`allow_admin_create_user_only = true`), because staff are created by admins. Do not create any users in OpenTofu (M9). The SES domain identity and DKIM use Route 53 records. The inbound MX and receipt rule set are added only after the email-adapter slice is chosen, because SES allows one active rule set per region.
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit `feat(tofu): Cognito PKCE pool, DNS, certificates and SES identity`.

### Task 6: ECR, provider completions, observability and budgets

**Files:**
- Create: `tofu/providers.tofu`, `tofu/observability.tofu`, `tofu/tests/observability.tftest.hcl`

**Interfaces:**
- Produces: outputs `ecr_repository_url`, `textract_topic_arn`, `alert_topic_arn`.

- [ ] **Step 1:** Tests:
  - the ECR repo has `image_tag_mutability = "IMMUTABLE"`, scan on push and a lifecycle policy
  - the Textract SNS topic exists with a queue subscription to `doc-result-q`
  - EventBridge rules exist for Transcribe completion and SES feedback, with DLQ targets
  - a CloudTrail trail writes to `trail-s3`
  - an `aws_budgets_budget` exists at USD 400 with 50%, 80% and 100% notifications
  - every work-queue DLQ has a depth alarm
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement. Check first whether the account already has an organization trail. A budget alert is not a spending cap, and the docs say so. Subscriptions stay unconfirmed until M13.
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit `feat(tofu): ECR, provider completion wiring, alarms and budget alerts`.

### Task 7: Foundation outputs contract

**Files:**
- Create: `tofu/outputs.tofu`, `tofu/tests/outputs.tftest.hcl`

**Interfaces:**
- Produces: `output "backend_env"`, a map keyed by Lambda ID whose values are env-var maps using the **existing** names from `backend/.env.example` and `backend/app/aws/*.py`: `AURORA_CLUSTER_ARN`, `AURORA_SECRET_ARN`, `AURORA_DATABASE`, `COGNITO_USER_POOL_ID`, `COGNITO_CLIENT_ID`, `AWS_PRIVATE_BUCKET`, `AWS_PRIVATE_PREFIX`, `AWS_PRIVATE_KMS_KEY_ARN`, `AWS_REGION`. Also `output "stack"` for everything `workloads` reads.

- [ ] **Step 1:** Test: no `backend_env` value contains `AWS_ACCESS_KEY_ID` or `AWS_SECRET_ACCESS_KEY`, and none sets `APP_ENV=local`. Every value that `.env.example` marks as an "infrastructure output" is present for `core`.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement. **Known gap, record it in `docs/aws/OPENTOFU.md`:** `S3PrivateObjects.from_env` (`backend/app/aws/storage.py:62-64`) reads a single `AWS_PRIVATE_BUCKET`, while the manifest has separate evidence, audio, transcript and audit buckets. Queue URLs, provider buckets and model ARN are "explicit constructor configuration" with no env names yet. Emit proposed names, but do not edit backend code in this plan. Mark them PROPOSED with the commit, per `AGENTS.md`.
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit `feat(tofu): foundation outputs and backend environment contract`.

### Task 8: Workloads stack, function module and per-function IAM

**Files:**
- Create: `tofu/workloads/{versions,main,functions,iam,outputs}.tofu`, `tofu/workloads/tests/functions.tftest.hcl`

**Interfaces:**
- Consumes: foundation outputs through `data.tofu_remote_state.foundation` (or `terraform_remote_state`; verify which data source name OpenTofu 1.12 uses), plus variable `image_digests` (map of function ID to `sha256:...`, **no default**).
- Produces: `aws_lambda_function.this["<id>"]` for all 21 IDs, one `aws_iam_role` per function, and output `function_arns`.

- [ ] **Step 1:** Tests:
  - 21 functions, each `package_type == "Image"`, `image_uri` containing `@sha256:`, and no `vpc_config`
  - 21 distinct roles
  - no policy statement has `Action` or `Resource` equal to `"*"`, except a documented allowlist (`logs:CreateLogGroup` scoped to the function's own log group needs none)
  - `manifest` and `fetch` roles have no `rds-data:*`; this is the "never gets CRM SQL permission" rule
  - only `audio-start` can `s3:PutObject` to `audio/processing/*`
  - only `capture` can `lambda:InvokeFunction` on `audit-writer`
  - the `core` role cannot invoke other Lambdas
  - no env var named like `*KEY*`, `*SECRET*` or `*PASSWORD*` carries a literal value
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement `functions.tofu` with a `for_each` over `local.functions`. Permissions are data fields (`queues_consume`, `queues_send`, `buckets_read`, `buckets_write`, `provider_actions`, `invoke`) rendered by one `aws_iam_policy_document`. Use `lifecycle { ignore_changes = [image_uri] }`? **No.** Deployments change the digest through `image_digests`, so drift stays visible in the plan. Rows come from `Fixed-Resource-Manifest.md` (for example `publisher`: consume nothing, send to the six destination queues, `rds-data`; `audio-result`: consume `audio-result-q`, `transcribe:GetTranscriptionJob`, read `transcript`, `rds-data`). `core` gets Cognito read, Data API, S3 signed-URL capability on `evidence` and `audio` `audio/*`, and SQS none (it writes outbox rows in SQL).
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit `feat(tofu): 21 Lambda deployments with least-privilege roles`.

### Task 9: Event sources, schedules and APIs

**Files:**
- Create: `tofu/workloads/{events,schedules,apis}.tofu`, `tofu/workloads/tests/events.tftest.hcl`

**Interfaces:**
- Consumes: `aws_lambda_function.this`, the queue ARNs, and variables `enabled_slices` (set of slice names, default empty), `schedules_enabled` (default `false`) and `reserved_concurrency` (map, default `{}`).
- Produces: outputs `crm_api_url`, `source_api_url`.

- [ ] **Step 1:** Tests:
  - every `aws_lambda_event_source_mapping` has `function_response_types = ["ReportBatchItemFailures"]` and a bounded `batch_size`
  - all mappings default to `enabled = false`
  - exactly 10 `aws_scheduler_schedule`, all `state = "DISABLED"` by default, each with a dead-letter target to `schedule-failure`
  - no schedule target input is derived from a variable of browser origin
  - the CRM REST API uses the Cognito authorizer on every method except `/health`
  - the source HTTP API uses `AWS_IAM` authorization
  - the `manifest` function's invoke permission allows only the source API
  - the scheduler's invoke permission on `core` is separate from the API Gateway invoke permission
  - with `reserved_concurrency = {}`, no function sets `reserved_concurrent_executions`
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement. Scheduler payloads are fixed JSON, such as `{"mode":"LIFECYCLE_REPAIR"}`, assigned in the manifest, matching the "HTTP body never selects a privileged mode" rule. Enabling a slice flips its mappings and schedules together. The slice order follows `AWS-MIGRATION.md` stages 5-6 (identity → core → audit; then imports; then documents and audio; then AI; then reminders, KYC and notifications).
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit `feat(tofu): queue triggers, disabled-by-default schedules and two APIs`.

### Task 10: Edge, SPA bucket policy and DNS aliases

**Files:**
- Create: `tofu/workloads/edge.tofu`, `tofu/workloads/tests/edge.tftest.hcl`

**Interfaces:**
- Consumes: the foundation `bucket_arns["spa"]`, cert ARNs and the zone ID.
- Produces: output `cloudfront_domain`.

- [ ] **Step 1:** Tests:
  - 1 distribution, 1 OAC with `signing_behavior = "always"`
  - the viewer policy redirects to HTTPS with TLS >= 1.2
  - the SPA bucket policy allows only that distribution through `AWS:SourceArn`
  - 1 web ACL, associated with the distribution
  - 404/403 mapped to `/index.html` for client-side routes
  - no distribution origin points to B11 (`artifacts`)
  - the response headers policy CSP lists the exact Cognito and API origins, with no wildcard
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement. The manifest lists one web ACL, but its scope (CLOUDFRONT or REGIONAL for the REST API) is undecided; default to CLOUDFRONT and record the choice as open. Route 53 aliases point to CloudFront and the API custom domain. The SPA upload is manual (M12).
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit `feat(tofu): CloudFront with OAC, WAF and DNS aliases`.

### Task 11: Runbook, manual checklist and documentation sync

**Files:**
- Create: `docs/aws/OPENTOFU.md`
- Modify: `docs/aws/AWS-MIGRATION.md`, `docs/project/TEAM-DEVELOPMENT.md`, `docs/aws/AWS-ADAPTERS.md`, `AGENTS.md`

- [ ] **Step 1:** `docs/aws/OPENTOFU.md` contains:
  - the M1-M14 table, with each item's owner and the date it was done
  - the apply order: M1-M4 → `foundation` → M5, M8, M9 → build and push images (M11) → `workloads` with `enabled_slices = []` → enable slices one at a time
  - the backend setup, using `tofu init -backend-config=backend.hcl` with the real bucket name only in a git-ignored file
  - the open decisions: KMS granularity, Aurora sizing, WAF scope, S3 SPA versioning, WhatsApp transport
  - the teardown runbook: disable schedules and mappings, drain or discard queues, apply Governance bypass for B10, then `destroy` the stacks in reverse order, then do a residual check
  - how to move to CI apply later: add a separately bootstrapped GitHub OIDC role and an approval-gated workflow, without changing the stack code
- [ ] **Step 2:** Update `AWS-MIGRATION.md` §4 and the stage 3 row so OpenTofu is the single IaC owner (the SAM text becomes "not selected"). Add a dated change-log entry stating no AWS resources were created and no live acceptance was claimed. Update `TEAM-DEVELOPMENT.md` and `AWS-ADAPTERS.md` to match. Edit the `AGENTS.md` sentence only with user approval.
- [ ] **Step 3:** Run `python scripts/check-repository.py`, `python scripts/test-repository-check.py`, and `tofu test` in both stacks. Confirm `git status` shows no `*.tfstate`, `*.tfvars` or plan file.
- [ ] **Step 4:** Commit `docs: adopt OpenTofu as IaC owner with manual-config runbook`.

## Verification (end to end, all offline)

1. `cd tofu && tofu fmt -check -recursive && tofu init -backend=false && tofu validate && tofu test`. Expected: all suites PASS (the manifest counts are 21/11/29/2/10).
2. The same in `tofu/workloads`.
3. CI job `crm-checks` passes with no AWS credentials.
4. `git ls-files tofu` lists only `.tofu`, `.hcl`, `.tftest.hcl` and the lock file, with no state.
5. `git log --oneline keane-and-srikar..HEAD` shows only this branch's commits, and `git diff keane-and-srikar --stat` touches only `tofu/`, `docs/`, `.github/workflows/crm-checks.yml` and (with approval) `AGENTS.md`.
6. Out of scope, and run only if the user later asks: a real `tofu plan` with the SSO identity from M2, then a cost review. `tofu apply` stays a separate human decision and is never part of this plan's verification.

## Self-review

- **Coverage.** Every count in `Fixed-Resource-Manifest.md` has a task and a test (functions: 8; buckets: 3; queues: 4; APIs and schedules: 9; Aurora, Cognito, ACM, SES: 2 and 5; CloudFront, OAC, WAF: 10; ECR, SNS, EventBridge, CloudTrail: 6; the network: 2). The manual list covers the gates the docs call out (SES sandbox, Bedrock, KMS/secrets, Root bootstrap, teardown).
- **Not covered, flagged as app-side.** Lambda handlers and images, the multi-bucket env contract, and the Data API repository and migration runner. These are outside IaC and block enabling any slice.
- **Type consistency.** The diagram IDs are the same in `local.buckets`, `local.work_queues`, `local.functions` and `local.schedules`. Foundation outputs are keyed by those IDs and consumed by the same keys in `workloads`.
- **Proportion.** Steps give names, assertions and the intent of each resource. They do not give HCL bodies.
