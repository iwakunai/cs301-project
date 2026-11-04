#!/usr/bin/env bash
# Run the Aurora schema migration (scripts/migrate.py) from an operator laptop with nothing else to set up.
#
#   AWS_PROFILE=<profile> scripts/migrate-aurora.sh            # plan only: lists pending migrations
#   AWS_PROFILE=<profile> scripts/migrate-aurora.sh --apply    # plan, confirm, then apply
#   AWS_PROFILE=<profile> scripts/migrate-aurora.sh --apply --yes   # skip the typed confirmation (pipelines only)
#
# The shared setup is in scripts/lib/aurora-operator.sh: it checks the account in tofu/prod.tfvars, exports the
# profile's credentials with the AWS CLI, installs the cloud runtime's dependencies into a virtualenv outside the repository, sets the
# AWS_ADAPTERS_ENABLED=1 opt-in and reads the cluster and secret ARNs from the foundation output.
# The identity must be allowed rds-data:* on the cluster and secretsmanager:GetSecretValue on its secret.
set -euo pipefail
cd "$(dirname "$0")/.."

die() { echo "migrate-aurora: $*" >&2; exit 1; }

apply=false; yes=false
for arg in "$@"; do
  case "$arg" in
    --apply) apply=true ;;
    --yes) yes=true ;;
    -h|--help) sed -n '2,/^set -euo/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "unknown argument: $arg (use --apply, --yes or --help)." ;;
  esac
done

. scripts/lib/aurora-operator.sh
operator_env

echo; echo "=== plan"
"$OPERATOR_PYTHON" scripts/migrate.py
$apply || exit 0

# ---------------------------------------------------------------- apply
if ! $yes; then
  [ -t 0 ] || die "no terminal to confirm. Re-run interactively, or add --yes from an approved pipeline."
  read -r -p "Type 'apply' to run the pending migrations above on the real database: " answer
  [ "$answer" = apply ] || { echo "Not applied."; exit 1; }
fi
echo; echo "=== apply"
"$OPERATOR_PYTHON" scripts/migrate.py --apply
