#!/usr/bin/env bash
# One command for the release path: checks, foundation, migrations, image build, workloads, optional SPA.
# Operator-run with the deploy role (or by .github/workflows/deploy.yml behind an approval gate).
#
#   scripts/deploy.sh check
#       Offline only: fmt, validate and test for both stacks and every module. No AWS calls.
#
#   scripts/deploy.sh plan  [--slices core-audit,imports] [--var-file prod.tfvars]
#       Checks the account, then plans foundation and workloads. Changes nothing in AWS.
#
#   scripts/deploy.sh apply [--slices core-audit,imports] [--var-file prod.tfvars] [--spa] [--yes]
#       foundation plan -> confirm -> apply -> migration plan -> confirm -> migrate -> build/push image ->
#       workloads plan -> confirm -> apply the saved plan -> (--spa) release the SPA.
#       A stack with no changes is skipped. --yes skips the typed confirmation and is only for a pipeline
#       whose own approval gate has already run. destroy is never wired in.
#
# Expects, as in docs/OPENTOFU.md: tofu/backend.hcl, tofu/<var-file>, tofu/workloads/backend.hcl,
# tofu/workloads/<var-file> (all git-ignored). Slices default to core-audit. core-audit and imports have
# handlers; once imports is deployed, pass --slices core-audit,imports every time, or the plan removes it.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"

usage() { sed -n '2,/^set -euo/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit "${1:-2}"; }
die() { echo "deploy: $*" >&2; exit 1; }

cmd="${1:-}"; [ -n "$cmd" ] || usage; shift || true
case "$cmd" in check|plan|apply) ;; -h|--help) usage 0 ;; *) usage ;; esac

slices="core-audit"; varfile="prod.tfvars"; spa=false; yes=false
while [ $# -gt 0 ]; do
  case "$1" in
    --slices) slices="${2:?--slices needs a value}"; shift 2 ;;
    --var-file) varfile="${2:?--var-file needs a value}"; shift 2 ;;
    --spa) spa=true; shift ;;
    --yes) yes=true; shift ;;
    *) usage ;;
  esac
done
[[ "$slices" =~ ^[a-z-]+(,[a-z-]+)*$ ]] || die "--slices must be a comma-separated list of slice names."
[[ "$varfile" =~ ^[A-Za-z0-9._-]+$ ]] || die "--var-file must be a file name inside each stack directory."
command -v tofu >/dev/null || die "tofu is not installed."

# ---------------------------------------------------------------- offline checks
check_dir() {  # check_dir <dir> [init flags]
  echo "== $1"
  (cd "$1" && tofu init -backend=false -input=false >/dev/null && tofu validate && tofu test)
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
if [ "$cmd" = apply ]; then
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
  local dir="$1" name="$2"; shift 2
  (cd "$dir" && tofu init -input=false -backend-config=backend.hcl >/dev/null)
  set +e
  (cd "$dir" && tofu plan -input=false -detailed-exitcode -var-file="$varfile" -out="$name.tfplan" "$@")
  PLAN_RC=$?
  set -e
  [ "$PLAN_RC" -eq 0 ] || [ "$PLAN_RC" -eq 2 ] || die "$name plan failed."
  # Never let a saved plan create or delete a hosted zone, a registered domain or the SES domain identity,
  # whatever the code says.
  if [ "$PLAN_RC" -eq 2 ]; then
    (cd "$dir" && tofu show -json "$name.tfplan") | python3 -I -c '
import json, sys
bad = [c["address"] for c in json.load(sys.stdin).get("resource_changes", [])
       if (c["type"] in ("aws_route53_zone", "aws_route53_delegation_set", "aws_sesv2_email_identity") or c["type"].startswith("aws_route53domains_"))
       and c["change"]["actions"] != ["no-op"] and c["change"]["actions"] != ["read"]]
if bad: sys.exit("refusing: this plan changes a hosted zone, domain or SES identity: " + ", ".join(bad))' \
      || { rm -f "$dir/$name.tfplan"; die "$name plan touches Route 53 zones, domains or the SES identity."; }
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
if [[ ",$slices," == *,transcribe,* ]]; then
  for required_slice in core-audit imports channels; do
    [[ ",$slices," == *,$required_slice,* ]] || die "transcribe rollout must preserve core-audit,imports,channels."
  done
  audio_phase="${TRANSCRIBE_ROLLOUT:-staged}"
  case "$audio_phase" in staged|active) ;; *) die "TRANSCRIBE_ROLLOUT must be staged or active." ;; esac
  workload_flags+=( -var-file="transcribe-$audio_phase.tfvars.example" )
  echo "Transcribe rollout: $audio_phase (preserving the active core/audit/import/channel baseline)."
fi

# ---------------------------------------------------------------- foundation
echo; echo "=== foundation"
apply_stack tofu foundation || exit 1

# ---------------------------------------------------------------- database (before any Lambda image update)
if [ "$cmd" = apply ]; then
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
reuse_image() {
  local repo="$1" digest; shift
  digest="$(aws ecr describe-images --region "$region" --repository-name "${repo#*/}" --image-ids "imageTag=$backend_tag" \
    --query 'imageDetails[0].imageDigest' --output text 2>/dev/null)" || return 1
  [[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]] || return 1
  write_images_file "$digest" "$@"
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
  bucket="$(cd tofu/workloads && tofu output -raw spa_bucket)"
  distribution="$(cd tofu/workloads && tofu output -raw distribution_id)"
  scripts/release-spa.sh "$bucket" "$distribution"
fi

echo; echo "deploy $cmd finished (${slices})."
