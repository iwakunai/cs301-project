# Applying the OpenTofu stacks to AWS, and tearing them down

Operator runbook. It condenses `docs/OPENTOFU.md` (the source of truth for what each stack defines) and adds the teardown commands and the per-module answer. **Nothing in this file has been run against a real AWS account.** `scripts/deploy.sh check` and the script's argument and account guards are the only parts exercised so far. `AGENTS.md` requires an explicit request before any cloud deployment, so do not apply or destroy on an assistant's initiative.

Branch and commit this was written against: `infra/opentofu-aws-2026-10-29`, after `047af1c`.

## 1. How the pieces fit

| Unit | What it is | Own state? | Deployable alone? |
|---|---|---|---|
| `tofu/` (foundation) | Network, Aurora, Cognito, KMS, ECR, the 11 buckets, the 29 queues, CloudFront, WAF, Route 53, budget and alarms | Yes (`g4t1-crm/foundation/...`) | Yes. Apply first, destroy last. |
| `tofu/workloads/` | The 21 Lambda definitions (only enabled slices are created), IAM roles, event-source mappings, schedules, API Gateway | Yes (`g4t1-crm/workloads/...`) | Yes, but it reads foundation's remote state, so foundation must already be applied. Destroy first. |
| `tofu/modules/s3-bucket`, `sqs-work-queue`, `lambda-function` | Reusable building blocks called by the two stacks | No. They have no provider or backend of their own and live in their calling stack's state. | No (see section 5). |
| `tofu/modules/manifest` | The shared allocation data (names, counts, memory) read by both stacks | None (no resources) | Not applicable |

## 2. One-time AWS setup (by hand)

| # | Do this | Notes |
|---|---|---|
| M1 | AWS account, root MFA, billing access | Note the 12-digit account ID. It becomes `allowed_account_id`. |
| M2 | An identity you can run `tofu` as | Identity Center is not available in this member account. Each developer is an IAM user in the group `g4t1-crm-deployers` and assumes the role `g4t1-crm-tofu-deploy` with MFA; see `docs/AWS-STATE-BUCKET-AND-DEPLOY-ROLE.md` (Part 2). Check with `aws sts get-caller-identity`. |
| M3 | State bucket: versioned, encrypted, public access blocked | `tofu` cannot create the bucket that stores its own state. |
| M4 | Route 53 hosted zone `itsag1t7.com` already exists in the account | `hosted_zone_name = "itsag1t7.com"` is required in `tofu/prod.tfvars`. The stack only looks the zone up and manages its own records in it; it never creates or deletes a hosted zone or a registered domain. Do not `tofu import` the zone or the domain. |

Then create the four git-ignored config files:

```sh
cp tofu/backend.hcl.example            tofu/backend.hcl             # state bucket, key g4t1-crm/foundation/...
cp tofu/prod.tfvars.example             tofu/prod.tfvars
cp tofu/workloads/backend.hcl.example  tofu/workloads/backend.hcl   # same bucket, key g4t1-crm/workloads/...
cp tofu/workloads/prod.tfvars.example   tofu/workloads/prod.tfvars
```

- Foundation: set `allowed_account_id`, `domain_name`, `alert_email`, `environment`, `owner`, `db_engine_version`.
- Workloads: repeat `allowed_account_id`, `project`, `domain_name`, `environment`, `owner` exactly, and fill in `foundation_state` (state bucket, foundation key, region).
- `allowed_account_id` makes OpenTofu refuse any other account.
- First apply: keep `enabled_slices = ["core-audit"]`, `event_sources_enabled = false`, `schedules_enabled = false`. Only the core-audit slice has working handlers. The other 16 handlers refuse every event.

## 3. Apply

```sh
scripts/deploy.sh check                          # offline: fmt, validate, tofu test (both stacks, every module)
scripts/deploy.sh plan                           # confirms the account ID, plans both stacks, changes nothing
scripts/deploy.sh apply --slices core-audit      # plan -> type 'apply' -> apply the saved plan
scripts/deploy.sh apply --slices core-audit --spa   # also release the SPA (needs VITE_COGNITO_DOMAIN and VITE_COGNITO_CLIENT_ID)
```

`apply` runs in this order, and a stack with no changes is skipped:

1. Refuses a dirty tracked tree or credentials for the wrong account.
2. Plans foundation, shows it, waits for you to type `apply`, applies that saved plan.
3. Builds and pushes the arm64 image to ECR if `backend/` changed. The tag is `backend-<hash of backend/>`, so a docs-only commit rolls nothing.
4. Plans and applies workloads with the image digests.
5. With `--spa`, uploads the front end and invalidates CloudFront.

Read the foundation plan before you type `apply`. Aurora Serverless v2, WAF, CloudFront and the KMS key are standing costs that have not been priced against the USD 400 budget.

### After the first apply (still manual)

| # | Do this |
|---|---|
| M13 | Click the SNS confirmation email, or no alert is delivered. |
| M8 | Run the schema migration: `scripts/migrate.py`. |
| M9 | Create the first Root administrator: `scripts/seed-cloud.py --bootstrap-root`. |
| Smoke test | `https://api.<domain>/health`, then sign in through CloudFront. |
| Enable | Only after the smoke test, set `event_sources_enabled = true` and `schedules_enabled = true` in the workloads tfvars and re-apply. Keep `schedule_state_overrides = { "lifecycle-repair" = false }` until staff disable has been verified. |

### From GitHub Actions instead

`.github/workflows/deploy.yml` runs the same script. A pull request runs `plan` only. A manual run with `apply: true` waits for the `production` environment's required reviewers. One-time setup: an IAM OIDC provider for `token.actions.githubusercontent.com`, a read-only plan role (trusts `environment:plan`), a deploy role (trusts `environment:production`), the two GitHub environments, and the environment variables `AWS_PLAN_ROLE_ARN`, `AWS_DEPLOY_ROLE_ARN`, `FOUNDATION_BACKEND`, `FOUNDATION_TFVARS`, `WORKLOADS_BACKEND`, `WORKLOADS_TFVARS` (plus `VITE_COGNITO_DOMAIN` and `VITE_COGNITO_CLIENT_ID` for the SPA). The new commits must be pushed first. The workflow has not been run.

## 4. Teardown after testing

`scripts/deploy.sh` never runs `destroy`. Teardown is manual and takes a deliberate decision at each step. Run the commands from the repo root as the same deploy role you applied with (`g4t1-crm-tofu-deploy`). Emptying the audit bucket works because the role has `s3:*` on the project buckets, which includes `s3:BypassGovernanceRetention`; the Governance bypass itself still needs the approval in M14.

### 4.0 Decide what you are removing

| Goal | Do | Saves |
|---|---|---|
| Stop the app doing work but keep the data | Step 1 only (disable triggers and schedules) | Little. Lambda bills per use. |
| Remove the compute, keep the database and buckets | Steps 1 and 2 (destroy workloads) | Little. Lambdas, roles and the API are pay-per-use. |
| Remove everything and stop the standing cost | All steps | Aurora, WAF and CloudFront are the standing costs per `docs/OPENTOFU.md`, and they live in **foundation**. Only a foundation destroy stops them. |

### 4.1 Quiesce

In `tofu/workloads/prod.tfvars` set `schedules_enabled = false` and `event_sources_enabled = false`, then:

```sh
tofu -chdir=tofu/workloads apply -var-file=prod.tfvars
```

Stop ingress, and either let the queues drain or accept discarding what is in them.

### 4.2 Destroy workloads first

```sh
tofu -chdir=tofu/workloads init -backend-config=backend.hcl
tofu -chdir=tofu/workloads plan -destroy -var-file=prod.tfvars -out=workloads-destroy.tfplan
tofu -chdir=tofu/workloads show workloads-destroy.tfplan | grep -E 'aws_route53_zone|aws_route53domains' \
  && echo "STOP: the plan touches a zone or domain" || echo "ok"
# read it: only workloads resources should be listed
tofu -chdir=tofu/workloads apply workloads-destroy.tfplan
```

This removes the Lambdas, their log groups, roles, event-source mappings, schedules and the API Gateways. Foundation does not depend on workloads, so the order matters only this way round.

### 4.3 Lift the protections on foundation (an apply, not a destroy)

`tofu destroy` uses the values already in state, so the protection flags must be changed and applied **before** the destroy. In `tofu/prod.tfvars`:

```hcl
db_deletion_protection      = false
cognito_deletion_protection = false
# Only if you have decided no final snapshot is needed:
# db_skip_final_snapshot = true
```

```sh
tofu -chdir=tofu apply -var-file=prod.tfvars
```

Without `db_skip_final_snapshot = true`, Aurora keeps a final snapshot named `<project>-<environment>-final`. It outlives the stack and keeps costing a little storage until you delete it by hand (section 4.6).

### 4.4 Empty the buckets and the ECR repository

Buckets are created with `force_destroy = false`, and the ECR repository with `force_delete = false`, so `destroy` fails on anything that is not empty. This is deliberate.

List the bucket names:

```sh
echo 'values(local.bucket_names)' | tofu -chdir=tofu console
```

Empty each one, including every object version and delete marker. This loop is untested; check one bucket by hand first. `--bypass-governance-retention` is needed for the audit bucket (B10, Object Lock in GOVERNANCE mode) and your identity needs `s3:BypassGovernanceRetention`. That bypass is the approved step M14 in the manual-configuration table, so get the approval first.

```sh
B=<bucket-name>
for kind in Versions DeleteMarkers; do
  while :; do
    out=$(aws s3api list-object-versions --bucket "$B" --max-items 1000 \
      --query "{Objects: ${kind}[].{Key:Key,VersionId:VersionId}}" --output json)
    [ "$(echo "$out" | python3 -c 'import sys,json; print(len(json.load(sys.stdin)["Objects"] or []))')" = 0 ] && break
    aws s3api delete-objects --bucket "$B" --bypass-governance-retention --delete "$out" >/dev/null
  done
done
```

Empty the ECR repository (the name is `<project>-<environment>`):

```sh
REPO=g4t1-crm-prod
aws ecr batch-delete-image --repository-name "$REPO" \
  --image-ids "$(aws ecr list-images --repository-name "$REPO" --query 'imageIds[*]' --output json)"
```

If the audit bucket has `audit_default_retention_days > 0`, objects younger than the retention period still need the bypass. A `COMPLIANCE`-mode lock would make this impossible, which is why the stack never uses it.

### 4.5 Destroy foundation

```sh
tofu -chdir=tofu init -backend-config=backend.hcl
tofu -chdir=tofu plan -destroy -var-file=prod.tfvars -out=foundation-destroy.tfplan

# Gate: the destroy plan may remove Route 53 records but never a hosted zone or a registered domain.
tofu -chdir=tofu show foundation-destroy.tfplan | grep -E 'aws_route53_zone|aws_route53domains|delegation_set' \
  && echo "STOP: the plan touches a zone or domain" || echo "ok: no zone or domain in the plan"
tofu -chdir=tofu show foundation-destroy.tfplan | grep -E 'will be destroyed' | grep route53   # only aws_route53_record.* lines

tofu -chdir=tofu apply foundation-destroy.tfplan
```

Stop if the first check prints `STOP`. A zone or domain should never appear: the code has no such resource, and the deploy role is denied those actions. If one does appear, something imported it into the state; do not apply, and investigate.

Expect this to take a while (Aurora, CloudFront). A failure on a non-empty bucket or the protection flags means 4.3 or 4.4 was incomplete.

### 4.6 Inspect for residue

A destroyed stack does not prove there is no residual charge. Check, in `ap-southeast-1` (and `us-east-1` for CloudFront, ACM and WAF):

- Aurora final snapshot (`aws rds describe-db-cluster-snapshots`); delete by hand if not needed.
- KMS key: scheduled for deletion after a 7-day window, not removed immediately.
- Secrets Manager: any secret is in a pending-deletion window (7 days for the channel signing secret).
- CloudWatch log groups, ECR repository, SQS queues, S3 buckets, SNS topics, CloudTrail trail.
- Route 53 records and the ACM certificates. The hosted zone `itsag1t7.com` is not part of the stack and must still exist; `tofu destroy` removes only the stack's own records in it (validation, DKIM, the SPA and API aliases). If the zone is gone, something imported it into state or `hosted_zone_name` was never set: stop and investigate.
- Cost Explorer for the next billing day.

### 4.7 Things OpenTofu does not remove (by hand, last)

The state bucket (M3), the IAM OIDC provider and the plan and deploy roles, the deployer group and IAM users (M2), the domain registration (M4), SES sandbox and quota requests, and the GitHub environments and variables. Delete the state bucket only after both stacks are destroyed and you no longer need the state history.

## 5. Can each module be deployed or torn down on its own?

**No, not as a standalone deployment.** `s3-bucket`, `sqs-work-queue` and `lambda-function` are child modules. They declare no backend or provider configuration and have no state of their own. They exist only inside the stack that calls them, and that stack's state tracks them. Running `tofu apply` in a module directory would have no AWS account, region or provider configuration, and would create nothing useful.

What you can do, from most to least supported:

| What | How | Supported? |
|---|---|---|
| **Test one module in isolation** | `cd tofu/modules/<name> && tofu init -backend=false && tofu test`. This uses mock providers and makes no AWS calls. | Yes. CI does this. |
| **Deploy or remove a whole stack** | Foundation and workloads each have their own state, so they can be planned, applied and destroyed separately. Workloads needs foundation applied. | Yes, in the order above. |
| **Deploy or remove a slice of functions** | Add or remove names in `enabled_slices` (workloads tfvars) and apply. Removing a slice destroys its functions, roles, log groups, queue triggers and schedules. | Yes. This is the intended unit for functions. Enable one slice at a time, after its handlers exist. |
| **Pause triggers or schedules without destroying** | `event_sources_enabled` and `schedules_enabled`, plus `schedule_state_overrides` for one schedule. | Yes. |
| **Scale one function** | `function_scaling`, `reserved_concurrency` in the workloads tfvars. | Yes. |
| **Apply or destroy one bucket, queue or function instance** | `tofu apply -target='module.bucket["evidence"]'` or `tofu destroy -target='module.function["core"]'`. | Possible, but it is an escape hatch. Dependencies are pulled in on apply, the plan can be partial, and OpenTofu prints a warning. `deploy.sh` does not use it. Use it only for recovery, and finish with a full plan. |
| **Permanently drop one bucket, queue or function from the allocation** | Delete its manifest line, then update the counts the tests assert (11 buckets, 29 queues, 21 functions), `architecture/Fixed-Resource-Manifest.md` and `docs/AWS-MIGRATION.md`. | Intentionally hard. `tofu test` fails until the expected counts change, and a non-empty bucket still has to be emptied first. |

Individual buckets also cannot be deleted without the section 4.4 steps, and `audit-s3` (B10) needs the Governance bypass.

## 6. Quick reference

```text
Apply     foundation -> (image build) -> workloads            scripts/deploy.sh apply
Teardown  quiesce -> workloads -> lift protections (apply) -> empty buckets + ECR -> foundation -> inspect residue -> manual leftovers
```
