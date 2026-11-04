#!/usr/bin/env bash
# Seed the cloud CRM database (scripts/seed-cloud.py) from an operator laptop with nothing else to set up.
#
#   AWS_PROFILE=<profile> scripts/seed-cloud.sh --bootstrap-root --email <root email> --name "<name>" [--sub <cognito sub>]
#       Insert the first ROOT staff record and its Cognito mapping. The Cognito user must already exist
#       (aws cognito-idp admin-create-user ...). Without --sub, the sub is read from the user pool by email.
#
#   AWS_PROFILE=<profile> scripts/seed-cloud.sh --demo-data --owner-a <Agent A user id>
#       Load the demo pack's clients and accounts, all assigned to Agent A, who must already be an ACTIVE
#       Agent provisioned through the CRM.
#
#   Add --yes to skip the typed confirmation (pipelines only). Both actions are idempotent: existing
#   records are skipped. Fixture staff and their published local credentials are never read or written.
#
# The shared setup is in scripts/lib/aurora-operator.sh: it checks the account in tofu/prod.tfvars, exports the
# profile's credentials with the AWS CLI, installs the cloud runtime's dependencies into a virtualenv outside the repository, sets the
# AWS_ADAPTERS_ENABLED=1 opt-in and reads the cluster ARN, secret ARN and user pool from the foundation output.
# The identity must be allowed rds-data:* on the cluster, secretsmanager:GetSecretValue on its secret and,
# when --sub is omitted, cognito-idp:AdminGetUser on the user pool.
set -euo pipefail
cd "$(dirname "$0")/.."

die() { echo "seed-cloud: $*" >&2; exit 1; }
usage() { sed -n '2,/^set -euo/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit "${1:-2}"; }

action=""; sub=""; email=""; name=""; owner_a=""; yes=false
need() { [ $# -ge 2 ] && [ -n "$2" ] || die "$1 needs a value."; }
while [ $# -gt 0 ]; do
  case "$1" in
    --bootstrap-root|--demo-data)
      [ -z "$action" ] || [ "$action" = "$1" ] || die "choose one action: --bootstrap-root or --demo-data."
      action="$1"; shift ;;
    --sub) need "$@"; sub="$2"; shift 2 ;;
    --email) need "$@"; email="$2"; shift 2 ;;
    --name) need "$@"; name="$2"; shift 2 ;;
    --owner-a) need "$@"; owner_a="$2"; shift 2 ;;
    --yes) yes=true; shift ;;
    -h|--help) usage 0 ;;
    *) die "unknown argument: $1 (see --help)." ;;
  esac
done
[ -n "$action" ] || usage

# Check the arguments before touching AWS.
uuid_re='^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$'
if [ "$action" = --bootstrap-root ]; then
  [ -z "$owner_a" ] || die "--owner-a belongs to --demo-data."
  [ -n "$email" ] && [ -n "$name" ] || die "--bootstrap-root needs --email and --name (and optionally --sub)."
  [[ "$email" =~ ^[^[:space:]@]+@[^[:space:]@]+\.[^[:space:]@]+$ ]] || die "--email is not a valid address."
  [ -z "$sub" ] || [[ "$sub" =~ $uuid_re ]] || die "--sub must be the Cognito user's sub (a UUID)."
else
  [ -z "$sub$email$name" ] || die "--sub, --email and --name belong to --bootstrap-root."
  [ -n "$owner_a" ] || die "--demo-data needs --owner-a."
fi

. scripts/lib/aurora-operator.sh
operator_env

if [ "$action" = --bootstrap-root ] && [ -z "$sub" ]; then
  [ -n "${COGNITO_USER_POOL_ID:-}" ] || die "COGNITO_USER_POOL_ID is not set and could not be read from the foundation output. Pass --sub instead."
  sub="$(aws cognito-idp admin-get-user --user-pool-id "$COGNITO_USER_POOL_ID" --username "$email" \
    --query 'UserAttributes[?Name==`sub`].Value' --output text 2>/dev/null)" \
    || die "no Cognito user $email in $COGNITO_USER_POOL_ID. Create it first (aws cognito-idp admin-create-user), or pass --sub."
  [[ "$sub" =~ $uuid_re ]] || die "Cognito returned an unexpected sub for $email."
  echo "Cognito sub for $email: $sub"
fi

if [ "$action" = --bootstrap-root ]; then
  args=(--bootstrap-root --sub "$sub" --email "$email" --name "$name")
  what="insert the ROOT staff record for $email ($sub)"
else
  args=(--demo-data --owner-a "$owner_a")
  what="load the demo clients and accounts, assigned to Agent $owner_a"
fi

echo; echo "About to $what in the real database."
if ! $yes; then
  [ -t 0 ] || die "no terminal to confirm. Re-run interactively, or add --yes from an approved pipeline."
  read -r -p "Type 'seed' to continue: " answer
  [ "$answer" = seed ] || { echo "Not seeded."; exit 1; }
fi
"$OPERATOR_PYTHON" scripts/seed-cloud.py "${args[@]}"
