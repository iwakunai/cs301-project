# Shared setup for the operator scripts that talk to Aurora (migrate-aurora.sh, seed-cloud.sh). Source it from
# the repository root after defining die(), then call operator_env. No credentials are stored anywhere.
#
# operator_env:
#   * checks the credentials are for the account in tofu/prod.tfvars (allowed_account_id);
#   * exports them with the AWS CLI, which understands `aws login` sessions that boto3 cannot read alone;
#   * installs the cloud runtime's dependencies (backend/requirements-lambda.txt: boto3, fastapi and friends, which
#     app.records needs) into a private virtualenv outside the repository;
#   * sets AWS_ADAPTERS_ENABLED=1, because running an operator script is the explicit opt-in;
#   * exports AURORA_CLUSTER_ARN, AURORA_SECRET_ARN, AURORA_DATABASE and COGNITO_USER_POOL_ID from the
#     foundation output, unless they are already set.
# Sets OPERATOR_PYTHON to the virtualenv's interpreter.

operator_env() {
  local tool candidate py expected actual creds venv stamp want exports sha256
  for tool in aws tofu; do command -v "$tool" >/dev/null || die "$tool is not installed."; done
  for candidate in python3.12 python3.13 python3; do
    if command -v "$candidate" >/dev/null; then py="$candidate"; break; fi
  done
  [ -n "${py:-}" ] || die "python3 is not installed."
  [ -f tofu/backend.hcl ] || die "missing tofu/backend.hcl (see tofu/backend.hcl.example)."
  [ -f tofu/prod.tfvars ] || die "missing tofu/prod.tfvars (see tofu/prod.tfvars.example)."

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

  venv="${OPERATOR_VENV:-${XDG_CACHE_HOME:-$HOME/.cache}/g4t1-crm/operator-venv}"
  stamp="$venv/.requirements.sha256"
  # sha256sum on Linux (coreutils), shasum on macOS: both print "<hex>  -".
  if command -v sha256sum >/dev/null; then sha256=(sha256sum); else sha256=(shasum -a 256); fi
  want="$(cat backend/requirements-lambda.txt backend/requirements-aws.txt | "${sha256[@]}" | cut -d' ' -f1)"
  if [ ! -x "$venv/bin/python" ] || [ "$(cat "$stamp" 2>/dev/null)" != "$want" ]; then
    echo "Preparing the Python environment in $venv"
    "$py" -m venv "$venv"
    "$venv/bin/python" -m pip install --quiet --disable-pip-version-check -r backend/requirements-lambda.txt
    echo "$want" > "$stamp"
  fi
  OPERATOR_PYTHON="$venv/bin/python"

  (cd tofu && tofu init -input=false -backend-config=backend.hcl >/dev/null) \
    || die "tofu init failed for the foundation stack."
  exports="$(tofu -chdir=tofu output -json backend_env 2>/dev/null | "$OPERATOR_PYTHON" -I -c '
import json, os, shlex, sys
core = json.load(sys.stdin).get("core", {})
for name in ("AURORA_CLUSTER_ARN", "AURORA_SECRET_ARN", "AURORA_DATABASE", "COGNITO_USER_POOL_ID"):
    if not os.environ.get(name) and isinstance(core.get(name), str):
        print(f"export {name}={shlex.quote(core[name])}")' 2>/dev/null)" || exports=""
  eval "$exports"
  export AWS_ADAPTERS_ENABLED=1
}
