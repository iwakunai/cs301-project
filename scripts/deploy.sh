#!/usr/bin/env bash
# One command for the release path: checks, foundation, migrations, image build, workloads, optional SPA.
# Operator-run with the deploy role, or by .github/workflows/deploy.yml: plan on every pull request (the merge
# gate), apply automatically on merge to main (releasing the SPA when frontend/ changed), and manual rollbacks.
#
#   scripts/deploy.sh check
#       Offline only: fmt, validate and test for both stacks and every module. No AWS calls.
#
#   scripts/deploy.sh plan  [--slices core-audit,imports] [--var-file prod.tfvars]
#       Checks the account, then plans foundation and workloads. Changes nothing in AWS.
#
#   scripts/deploy.sh apply [--slices core-audit,imports] [--var-file prod.tfvars] [--spa] [--yes] [--allow-destroy]
#       foundation plan -> confirm -> apply -> migration plan -> confirm -> migrate -> build/push image ->
#       workloads plan -> confirm -> apply the saved plan -> (--spa) release the SPA.
#       A stack with no changes is skipped. --yes skips the typed confirmation and is only for a pipeline
#       whose own approval gate has already run. With --yes, a plan that destroys or replaces any resource is
#       refused before that stack is applied unless --allow-destroy is also given, so an unattended run cannot
#       remove resources by surprise (a typed confirmation shows the plan and is not blocked). tofu destroy is
#       never wired in. A plan always lists what it would destroy or replace; replacing an API Gateway
#       deployment, which happens whenever a route changes, is routine and neither counted nor blocked.
#
#   scripts/deploy.sh spa [--var-file prod.tfvars]
#       Build the checked-out commit's SPA and release it to the workloads stack's bucket, nothing else: no
#       infrastructure, migration or image change. Needs VITE_COGNITO_DOMAIN and VITE_COGNITO_CLIENT_ID. Run it
#       from an earlier commit to roll the SPA back (the workflow's rollback-spa mode).
#
#   scripts/deploy.sh apply --rollback [--slices ...] [--yes] [--allow-destroy]
#       Redeploy the code and infrastructure of the checked-out (earlier) commit. The database is NOT rolled
#       back: migrations are forward-only, so this skips them and only works while the newer migrations stay
#       backward compatible with the older code. It never builds: the ECR image tagged for this commit's
#       backend/ must still exist. It refuses a plan that deletes a database, bucket, KMS key, user pool,
#       image repository or secret.
#
# Expects, as in docs/OPENTOFU.md: tofu/backend.hcl, tofu/<var-file>, tofu/workloads/backend.hcl,
# tofu/workloads/<var-file> (all git-ignored). Slices default to the list in deploy/slices.txt, which is
# reviewed like code. Naming fewer slices than are deployed removes the omitted ones' functions from the plan,
# and naming more adds them, so list exactly the deployed slices.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"

usage() { sed -n '2,/^set -euo/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit "${1:-2}"; }
die() { echo "deploy: $*" >&2; exit 1; }

cmd="${1:-}"; [ -n "$cmd" ] || usage; shift || true
case "$cmd" in check|plan|apply|spa) ;; -h|--help) usage 0 ;; *) usage ;; esac

slices=""; varfile="prod.tfvars"; spa=false; yes=false; rollback=false; allow_destroy=false
while [ $# -gt 0 ]; do
  case "$1" in
    --slices) slices="${2:?--slices needs a value}"; shift 2 ;;
    --rollback) rollback=true; shift ;;
    --var-file) varfile="${2:?--var-file needs a value}"; shift 2 ;;
    --spa) spa=true; shift ;;
    --yes) yes=true; shift ;;
    --allow-destroy) allow_destroy=true; shift ;;
    *) usage ;;
  esac
done
if [ "$cmd" = spa ]; then
  [ -z "$slices" ] && ! $rollback && ! $spa && ! $allow_destroy || die "'spa' takes only --var-file."
elif [ -n "$slices" ]; then slices_src="--slices"; else
  slices_src="deploy/slices.txt"
  [ -f "$slices_src" ] || die "no --slices given and $slices_src is missing."
  slices="$(sed 's/#.*//; s/[[:space:]]//g' "$slices_src" | grep -v '^$' | paste -sd, -)" || true
fi
if [ "$cmd" != spa ]; then
  [[ "$slices" =~ ^[a-z-]+(,[a-z-]+)*$ ]] || die "slices must be a comma-separated list of slice names (from $slices_src)."
  echo "Slices: $slices (from $slices_src)"
fi
! $rollback || [ "$cmd" = apply ] || die "--rollback only applies to 'apply'."
! $allow_destroy || [ "$cmd" = apply ] || die "--allow-destroy only applies to 'apply'."
! $rollback || ! $spa || die "--rollback does not release the SPA (use the 'spa' command from the earlier commit)."
[[ "$varfile" =~ ^[A-Za-z0-9._-]+$ ]] || die "--var-file must be a file name inside each stack directory."
command -v tofu >/dev/null || die "tofu is not installed."

# ---------------------------------------------------------------- offline checks
check_dir() {  # check_dir <dir> [init flags]
  echo "== $1"
  # The offline tests assert the edge key is off by default, so they must not see the real one that plan/apply need.
  (cd "$1" && unset TF_VAR_edge_origin_key && tofu init -backend=false -input=false >/dev/null && tofu validate && tofu test)
}

run_checks() {
  (cd tofu && tofu fmt -check -recursive)
  # Exactly one S3 notification is allowed: B05 raw/ -> mime-q (tofu/email_inbound.tofu, diagram F4.1).
  if grep -rn --include='*.tofu' 'aws_s3_bucket_notification' tofu | grep -v '^tofu/email_inbound\.tofu:[0-9]*:resource "aws_s3_bucket_notification" "mime" {$'; then
    die "Only the B05 -> mime-q S3 notification is part of the allocation; others risk self-triggering loops."
  fi
  if grep -rnE --include='*.tofu' 'resource "aws_route53(_zone|_delegation_set|domains_[a-z_]+)"' tofu; then
    die "Hosted zones and registered domains are never created or deleted by these stacks (hosted_zone_name is looked up)."
  fi
  if grep -rnE --include='*.tofu' 'resource "aws_sesv2_email_identity"' tofu; then
    die "The SES domain identity is created and owned outside these stacks, so a teardown never deletes it."
  fi
  check_dir tofu
  check_dir tofu/workloads
  for m in tofu/modules/*/; do
    [ -d "$m/tests" ] && check_dir "${m%/}"
  done
  return 0
}

if [ "$cmd" = check ]; then run_checks; echo "All offline checks passed."; exit 0; fi

# ---------------------------------------------------------------- preflight (plan and apply)
command -v aws >/dev/null || die "the AWS CLI is not installed."
command -v python3 >/dev/null || die "python3 is not installed."
if [ "$cmd" = apply ] && ! $rollback; then
  python3 -c 'import boto3' || die "Install the migration dependencies: python3 -m pip install -r backend/requirements-aws.txt"
fi
[ -z "$(git status --porcelain --untracked-files=no)" ] || die "tracked changes are not committed."
for f in "tofu/backend.hcl" "tofu/$varfile" "tofu/workloads/backend.hcl" "tofu/workloads/$varfile"; do
  [ -f "$f" ] || die "missing $f (see tofu/backend.hcl.example and tofu/prod.tfvars.example)."
done

expected="$(sed -n 's/^[[:space:]]*allowed_account_id[[:space:]]*=[[:space:]]*"\([0-9]\{12\}\)".*/\1/p' "tofu/$varfile" | head -1)"
[ -n "$expected" ] || die "allowed_account_id is not set in tofu/$varfile."
actual="$(aws sts get-caller-identity --query Account --output text)" || die "no usable AWS credentials."
[ "$actual" = "$expected" ] || die "credentials are for account $actual but tofu/$varfile allows $expected."
echo "Account $actual confirmed."

release_spa() {  # build and upload the checked-out SPA to the bucket and distribution of the workloads stack
  local bucket distribution
  # Both normal releases and SPA-only rollback need the existing public pool ID.
  # The SPA-only path has not initialized foundation yet. Backend init/output reads
  # existing state; it does not plan, apply, migrate or change a resource.
  if [ "${VITE_COGNITO_SIGN_IN_UI:-custom}" != hosted ] && [ -z "${VITE_COGNITO_USER_POOL_ID:-}" ]; then
    (cd tofu && tofu init -input=false -backend-config=backend.hcl >/dev/null)
    VITE_COGNITO_USER_POOL_ID="$(cd tofu && tofu output -raw cognito_user_pool_id)" || die "could not read the existing Cognito pool ID."
    export VITE_COGNITO_USER_POOL_ID
  fi
  export VITE_ASSESSMENT_ENABLED=0 VITE_ASSESSMENT_USER_POOL_ID= VITE_ASSESSMENT_CLIENT_ID=
  if [ "${ASSESSMENT_ROLLOUT:-disabled}" != disabled ]; then
    local assessment_json
    (cd tofu && tofu init -input=false -backend-config=backend.hcl >/dev/null)
    assessment_json="$(cd tofu && tofu output -json assessment_identity)" || die "Stage assessment resources before releasing their login configuration."
    VITE_ASSESSMENT_USER_POOL_ID="$(printf '%s' "$assessment_json" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("pool_id", ""))')"
    VITE_ASSESSMENT_CLIENT_ID="$(printf '%s' "$assessment_json" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("client_id", ""))')"
    VITE_ASSESSMENT_ENABLED="$(printf '%s' "$assessment_json" | python3 -c 'import json,os,sys; identity=json.load(sys.stdin); print("1" if os.getenv("ASSESSMENT_ROLLOUT") == "active" and identity.get("active") is True else "0")')"
    [ -n "$VITE_ASSESSMENT_USER_POOL_ID" ] && [ -n "$VITE_ASSESSMENT_CLIENT_ID" ] || die "Assessment identity outputs are incomplete."
  fi
  bucket="$(cd tofu/workloads && tofu output -raw spa_bucket)"
  distribution="$(cd tofu/workloads && tofu output -raw distribution_id)"
  scripts/release-spa.sh "$bucket" "$distribution"
}

if [ "$cmd" = spa ]; then
  echo; echo "=== SPA only (no infrastructure, migration or image change)"
  (cd tofu/workloads && tofu init -input=false -backend-config=backend.hcl >/dev/null)
  release_spa
  echo; echo "deploy spa finished."
  exit 0
fi

run_checks

echo; echo "=== checkout migration inventory (database state is checked only during approved apply)"
python3 scripts/migrate.py --list

confirm() {  # confirm <what>
  $yes && { echo "--yes: approval was given upstream for $1."; return 0; }
  [ -t 0 ] || die "no terminal to confirm $1. Re-run interactively, or use --yes from an approved pipeline."
  local answer; read -r -p "Type 'apply' to apply $1: " answer
  [ "$answer" = apply ] || { echo "Not applied."; return 1; }
}

# plan_stack <dir> <name> [extra tofu args]; sets PLAN_RC: 0 = no changes, 2 = changes.
plan_stack() {
  local dir="$1" name="$2" plan_json all_removals routine destroys; shift 2
  (cd "$dir" && tofu init -input=false -backend-config=backend.hcl >/dev/null)
  set +e
  (cd "$dir" && tofu plan -input=false -detailed-exitcode -var-file="$varfile" -out="$name.tfplan" "$@")
  PLAN_RC=$?
  set -e
  [ "$PLAN_RC" -eq 0 ] || [ "$PLAN_RC" -eq 2 ] || die "$name plan failed."
  # Never let a saved plan create or delete a hosted zone, a registered domain or the SES domain identity,
  # whatever the code says. A rollback also never deletes (or replaces) a data store or key: older code must
  # not be able to remove what newer code created.
  if [ "$PLAN_RC" -eq 2 ]; then
    plan_json="$(cd "$dir" && tofu show -json "$name.tfplan")"
    printf '%s' "$plan_json" | ROLLBACK="$($rollback && echo 1 || echo 0)" python3 -I -c '
import json, os, sys
changes = json.load(sys.stdin).get("resource_changes", [])
bad = [c["address"] for c in changes
       if (c["type"] in ("aws_route53_zone", "aws_route53_delegation_set", "aws_sesv2_email_identity") or c["type"].startswith("aws_route53domains_"))
       and c["change"]["actions"] != ["no-op"] and c["change"]["actions"] != ["read"]]
if bad: sys.exit("refusing: this plan changes a hosted zone, domain or SES identity: " + ", ".join(bad))
keep = ("aws_rds_cluster", "aws_rds_cluster_instance", "aws_s3_bucket", "aws_kms_key", "aws_cognito_user_pool",
        "aws_ecr_repository", "aws_secretsmanager_secret")
gone = [c["address"] for c in changes if os.environ["ROLLBACK"] == "1" and c["type"] in keep and "delete" in c["change"]["actions"]]
if gone: sys.exit("refusing: a rollback must not delete or replace: " + ", ".join(gone))' \
      || { rm -f "$dir/$name.tfplan"; die "$name plan was refused: see the reason above."; }
    # List everything the plan destroys or replaces. An unattended apply (--yes) must opt in to that, because
    # nobody has read this plan: a slice missing from deploy/slices.txt, for example, shows up here.
    # An API Gateway deployment is a snapshot of the routes, replaced create-before-destroy whenever a route
    # changes (tofu/workloads/apis.tofu), so replacing one is routine: it is shown but not counted or blocked.
    # Deleting one outright still counts.
    all_removals="$(printf '%s' "$plan_json" | python3 -I -c '
import json, sys
ROUTINE = ("aws_api_gateway_deployment",)
for c in json.load(sys.stdin).get("resource_changes", []):
    a = c["change"]["actions"]
    if "delete" in a:
        if "create" in a and c["type"] in ROUTINE:
            print("routine " + c["address"])
        else:
            print(("replace " if "create" in a else "destroy ") + c["address"])')"
    routine="$(printf '%s\n' "$all_removals" | sed -n 's/^routine //p')"
    destroys="$(printf '%s\n' "$all_removals" | grep -v '^routine ' | grep -v '^$' || true)"
    if [ -n "$routine" ]; then
      echo; echo "=== $name plan replaces, by design (not counted):"
      printf '%s\n' "$routine" | sed 's/^/  /'
    fi
    if [ -n "$destroys" ]; then
      local count; count="$(printf '%s\n' "$destroys" | wc -l | tr -d ' ')"
      echo; echo "=== $name plan removes $count resource(s) (destroy or replace):"
      printf '%s\n' "$destroys" | sed 's/^/  /'
      [ -z "${GITHUB_ACTIONS:-}" ] || echo "::warning title=$name plan removes resources::$count resource(s) would be destroyed or replaced; see the plan output."
      if [ "$cmd" = apply ] && $yes && ! $allow_destroy; then
        rm -f "$dir/$name.tfplan"
        die "$name plan removes $count resource(s) and --yes was given without --allow-destroy, so this stack was not applied. Check that deploy/slices.txt lists every deployed slice; if the removal is intended, re-run with --allow-destroy (the workflow's allow_destroy input)."
      fi
    fi
  fi
}

apply_stack() {  # apply_stack <dir> <name>
  plan_stack "$1" "$2" "${@:3}"
  if [ "$PLAN_RC" -eq 0 ]; then echo "$2: no changes."; return 0; fi
  if [ "$cmd" = plan ]; then return 0; fi
  confirm "the $2 plan above" || return 1
  (cd "$1" && tofu apply -input=false "$2.tfplan")
}

slices_json="[\"${slices//,/\",\"}\"]"

# Audio is added to the observed ten-function production baseline. A narrow overlay preserves
# its active audit/import/channel dispatch settings without exposing or replacing private tfvars.
workload_flags=()
assessment_phase="${ASSESSMENT_ROLLOUT:-disabled}"
case "$assessment_phase" in disabled|staged|active) ;; *) die "ASSESSMENT_ROLLOUT must be disabled, staged or active." ;; esac
echo "Assessment rollout: $assessment_phase."
if [[ ",$slices," == *,transcribe,* ]]; then
  for required_slice in core-audit imports channels; do
    [[ ",$slices," == *,$required_slice,* ]] || die "transcribe rollout must preserve core-audit,imports,channels."
  done
  audio_phase="${TRANSCRIBE_ROLLOUT:-staged}"
  case "$audio_phase" in staged|active) ;; *) die "TRANSCRIBE_ROLLOUT must be staged or active." ;; esac
  workload_flags+=( -var-file="transcribe-$audio_phase.tfvars.example" )
  echo "Transcribe rollout: $audio_phase (preserving the active core/audit/import/channel baseline)."
fi

workload_flags+=( -var "assessment_rollout=$assessment_phase" )

# ---------------------------------------------------------------- foundation
echo; echo "=== foundation"
apply_stack tofu foundation -var "assessment_rollout=$assessment_phase" || exit 1

# ---------------------------------------------------------------- database (before any Lambda image update)
if [ "$cmd" = apply ] && $rollback; then
  echo; echo "=== database migrations skipped: a rollback does not change the database"
elif [ "$cmd" = apply ]; then
  echo; echo "=== database migrations"
  # Bind SQL to the reviewed foundation output, never to an inherited AURORA_* override.
  # The deployment identity needs Data API transaction/DDL privileges and access to that DB secret.
  migration() {
    env -u AURORA_CLUSTER_ARN -u AURORA_SECRET_ARN -u AURORA_DATABASE \
      AWS_ADAPTERS_ENABLED=1 python3 scripts/migrate.py "$@"
  }
  migration
  confirm "the pending database migrations above" || exit 1
  migration --apply
fi

# ---------------------------------------------------------------- images
slice_functions() {  # prints the function IDs of the requested slices, from the manifest (no AWS, no state)
  local raw
  raw="$(cd tofu/modules/manifest && tofu init -input=false >/dev/null && \
    echo 'jsonencode(merge({ for s in local.slices : s => sort([for fn, f in local.functions : fn if f.slice == s]) }, local.slice_aliases))' | \
    tofu console -var project=x -var environment=x -var account_id=000000000000)"
  RAW="$raw" SLICES="$slices" python3 -I -c '
import json, os
m = json.loads(json.loads(os.environ["RAW"].strip()))
want = set(os.environ["SLICES"].split(","))
unknown = want - set(m)
if unknown: raise SystemExit("unknown slice: " + ", ".join(sorted(unknown)))
print(" ".join(sorted({fn for s in want for fn in m[s]})))'
}

images_file=tofu/workloads/images.auto.tfvars
region=ap-southeast-1

write_images_file() {  # write_images_file <digest> <function ...>; same format as scripts/release-images.sh
  local digest="$1" fn; shift
  {
    echo "# Generated by scripts/deploy.sh; image provenance is stated in the release log. Git-ignored."
    echo "image_digests = {"
    for fn in "$@"; do printf '  %-14s = "%s"\n' "\"$fn\"" "$digest"; done
    echo "}"
  } > "$images_file"
}

# One shared image: rebuild only when backend/ changed. Otherwise every commit would give every deployed
# function a new digest and roll them all, even for a docs-only change. ECR is the record of what was built,
# so this works from any machine or pipeline run: the image carries a second tag, backend-<tree hash>.
backend_tag="backend-$(git rev-parse HEAD:backend)"

# reuse_image <repo> <function ...>: succeeds, and writes the digests file, if that image already exists.
# Only "no such image or repository" means "build one"; any other ECR error (such as AccessDenied) stops here.
reuse_image() {
  local repo="$1" digest errfile; shift
  errfile="$(mktemp)"
  if ! digest="$(aws ecr describe-images --region "$region" --repository-name "${repo#*/}" --image-ids "imageTag=$backend_tag" \
    --query 'imageDetails[0].imageDigest' --output text 2>"$errfile")"; then
    if grep -qE 'ImageNotFoundException|RepositoryNotFoundException' "$errfile"; then rm -f "$errfile"; return 1; fi
    cat "$errfile" >&2; rm -f "$errfile"
    die "could not look up the image tagged $backend_tag in ECR."
  fi
  rm -f "$errfile"
  [[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]] || return 1
  write_images_file "$digest" "$@" || die "could not write $images_file."
}

tag_backend_image() {  # tag_backend_image <repo>: add the backend-<tree> tag to the image just pushed for HEAD
  local repo="$1" manifest
  manifest="$(aws ecr batch-get-image --region "$region" --repository-name "${repo#*/}" --image-ids "imageTag=$(git rev-parse HEAD)" \
    --query 'images[0].imageManifest' --output text)"
  aws ecr put-image --region "$region" --repository-name "${repo#*/}" --image-tag "$backend_tag" --image-manifest "$manifest" >/dev/null
}

functions="$(slice_functions)"
[ -n "$functions" ] || die "no functions in slices: $slices"
repo="$(cd tofu && tofu output -raw ecr_repository_url 2>/dev/null)" || repo=""

echo; echo "=== images"
# shellcheck disable=SC2086
if [ -n "$repo" ] && reuse_image "$repo" $functions; then
  echo "backend/ unchanged since the last release: reusing the image tagged $backend_tag."
elif $rollback; then
  die "no ECR image is tagged $backend_tag, so there is nothing to roll back to (it expired or was never built). A rollback never builds."
elif [ "$cmd" = apply ]; then
  [ -n "$repo" ] || die "foundation has no ecr_repository_url output."
  echo "Building and pushing for: $functions"
  # shellcheck disable=SC2086
  scripts/release-images.sh "$repo" $functions
  tag_backend_image "$repo"
elif [ ! -f "$images_file" ]; then
  # New code has no ECR image yet. Preview resource/configuration changes with the exact live
  # Core image, not an arbitrary latest ECR tag. Apply still builds the new backend and re-plans.
  corefn="$(cd tofu && tofu output -json stack | python3 -I -c 'import json,sys; s=json.load(sys.stdin); print(s["project"]+"-"+s["environment"]+"-core")')"
  resolved="$(aws lambda get-function --region "$region" --function-name "$corefn" --query 'Code.ResolvedImageUri' --output text)" \
    || die "Cannot read the live Core image for a complete workloads preview."
  [[ "$resolved" == "$repo@sha256:"* ]] || die "Live Core image is outside the configured ECR repository."
  digest="${resolved##*@}"
  [[ "$digest" =~ ^sha256:[a-f0-9]{64}$ ]] || die "Live Core returned no immutable image digest."
  # shellcheck disable=SC2086
  write_images_file "$digest" $functions
  echo "Preview uses the currently deployed Core digest: $digest. Apply builds this commit's backend and presents a fresh workloads plan."
else
  echo "No image exists for this backend/ yet; planning workloads with the digests already in $images_file."
fi

# ---------------------------------------------------------------- workloads
echo; echo "=== workloads"
apply_stack tofu/workloads workloads "${workload_flags[@]}" -var "enabled_slices=$slices_json" || exit 1

# ---------------------------------------------------------------- SPA
if $spa && [ "$cmd" = apply ]; then
  echo; echo "=== SPA"
  release_spa
fi

echo; echo "deploy $cmd finished (${slices})."
