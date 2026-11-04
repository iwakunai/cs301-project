#!/usr/bin/env bash
# Run the Aurora schema migration (scripts/migrate.py) from an operator laptop with nothing else to set up.
#
#   AWS_PROFILE=<profile> scripts/migrate-aurora.sh            # plan only: lists pending migrations
#   AWS_PROFILE=<profile> scripts/migrate-aurora.sh --apply    # plan, confirm, then apply
#   AWS_PROFILE=<profile> scripts/migrate-aurora.sh --apply --yes   # skip the typed confirmation (pipelines only)
#
# What it does for you:
#   * checks the credentials are for the account in tofu/prod.tfvars (allowed_account_id);
#   * exports them with the AWS CLI, which understands `aws login` sessions that boto3 cannot read alone;
#   * installs boto3 into a private virtualenv outside the repository (backend/requirements-aws.txt);
#   * sets AWS_ADAPTERS_ENABLED=1, because running this script is the explicit opt-in;
#   * lets migrate.py read the cluster ARN, secret ARN and database name from the foundation output.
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

for tool in aws tofu; do command -v "$tool" >/dev/null || die "$tool is not installed."; done
for candidate in python3.12 python3.13 python3; do
  if command -v "$candidate" >/dev/null; then py="$candidate"; break; fi
done
[ -n "${py:-}" ] || die "python3 is not installed."
[ -f tofu/backend.hcl ] || die "missing tofu/backend.hcl (see tofu/backend.hcl.example)."
[ -f tofu/prod.tfvars ] || die "missing tofu/prod.tfvars (see tofu/prod.tfvars.example)."

# ---------------------------------------------------------------- credentials
expected="$(sed -n 's/^[[:space:]]*allowed_account_id[[:space:]]*=[[:space:]]*"\([0-9]\{12\}\)".*/\1/p' tofu/prod.tfvars | head -1)"
[ -n "$expected" ] || die "allowed_account_id is not set in tofu/prod.tfvars."
actual="$(aws sts get-caller-identity --query Account --output text 2>/dev/null)" \
  || die "no usable AWS credentials. Set AWS_PROFILE to a working profile (aws login --profile <name>)."
[ "$actual" = "$expected" ] || die "credentials are for account $actual but tofu/prod.tfvars allows $expected."
echo "Account $actual confirmed."

# Resolve the profile once and hand plain credentials to Python and tofu: no botocore[crt] needed.
creds="$(aws configure export-credentials --format env)" || die "could not export credentials for the current profile."
eval "$creds"
unset AWS_PROFILE AWS_DEFAULT_PROFILE
export AWS_REGION=ap-southeast-1 AWS_DEFAULT_REGION=ap-southeast-1

# ---------------------------------------------------------------- python environment (kept out of the repo)
venv="${MIGRATE_VENV:-${XDG_CACHE_HOME:-$HOME/.cache}/g4t1-crm/migrate-venv}"
stamp="$venv/.requirements-aws.sha256"
want="$(shasum -a 256 backend/requirements-aws.txt | cut -d' ' -f1)"
if [ ! -x "$venv/bin/python" ] || [ "$(cat "$stamp" 2>/dev/null)" != "$want" ]; then
  echo "Preparing the migration environment in $venv"
  "$py" -m venv "$venv"
  "$venv/bin/python" -m pip install --quiet --disable-pip-version-check -r backend/requirements-aws.txt
  echo "$want" > "$stamp"
fi

# ---------------------------------------------------------------- foundation output (read by migrate.py)
(cd tofu && tofu init -input=false -backend-config=backend.hcl >/dev/null) \
  || die "tofu init failed for the foundation stack."
export AWS_ADAPTERS_ENABLED=1

echo; echo "=== plan"
"$venv/bin/python" scripts/migrate.py
$apply || exit 0

# ---------------------------------------------------------------- apply
if ! $yes; then
  [ -t 0 ] || die "no terminal to confirm. Re-run interactively, or add --yes from an approved pipeline."
  read -r -p "Type 'apply' to run the pending migrations above on the real database: " answer
  [ "$answer" = apply ] || { echo "Not applied."; exit 1; }
fi
echo; echo "=== apply"
"$venv/bin/python" scripts/migrate.py --apply
