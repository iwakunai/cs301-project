#!/usr/bin/env bash
# Put the mock bank's source fixture into B02 for the imports slice (scripts/upload-source-fixture.py).
#
#   AWS_PROFILE=<profile> scripts/upload-source-fixture.sh [--fixture <path>] [--yes]
#   AWS_PROFILE=<profile> scripts/upload-source-fixture.sh --day YYYY-MM-DD --fixture <path> [--replace] [--yes]
#
# Reads the B02 bucket name and the bucket KMS key from the foundation output, shows them, asks for a
# typed confirmation (unless --yes) and writes fixtures/<FIXTURE_ID> once (legacy single fixture), or with
# --day the export file exports/<day>. Identical bytes are a no-op; a different existing file is refused,
# never overwritten, unless --replace (with --day) deliberately adds a new version of that day's export.
# A day with no export file exports no transactions. Shared setup: scripts/lib/aurora-operator.sh
# (account check, exported credentials, private virtualenv).
set -euo pipefail
cd "$(dirname "$0")/.."

die() { echo "upload-source-fixture: $*" >&2; exit 1; }

fixture=""; day=""; replace=false; yes=false
while [ $# -gt 0 ]; do
  case "$1" in
    --fixture) [ $# -ge 2 ] && [ -n "$2" ] || die "--fixture needs a path."; fixture="$2"; shift 2 ;;
    --day) [ $# -ge 2 ] && [ -n "$2" ] || die "--day needs a date, YYYY-MM-DD."; day="$2"; shift 2 ;;
    --replace) replace=true; shift ;;
    --yes) yes=true; shift ;;
    -h|--help) sed -n '2,/^set -euo/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "unknown argument: $1 (see --help)." ;;
  esac
done
[ -z "$fixture" ] || [ -f "$fixture" ] || die "no such fixture file: $fixture"
[ -z "$day" ] || [ -n "$fixture" ] || die "--day needs --fixture <that day's file>."
! $replace || [ -n "$day" ] || die "--replace needs --day."

. scripts/lib/aurora-operator.sh
operator_env

read -r bucket kms < <(tofu -chdir=tofu output -json stack | "$OPERATOR_PYTHON" -I -c '
import json, sys
stack = json.load(sys.stdin)
print(stack["bucket_names"]["source-s3"], stack["kms_key_arn"])') || die "could not read the B02 bucket and key from the foundation output."
[ -n "$bucket" ] && [ -n "$kms" ] || die "the foundation output has no B02 bucket or KMS key."

if [ -n "$day" ]; then
  echo; echo "About to write the $day export to s3://$bucket/exports/$day (SSE-KMS $kms)$($replace && echo ', as a NEW VERSION if one exists')."
else
  echo; echo "About to write the source fixture to s3://$bucket/fixtures/ (SSE-KMS $kms)."
fi
if ! $yes; then
  [ -t 0 ] || die "no terminal to confirm. Re-run interactively, or add --yes from an approved pipeline."
  read -r -p "Type 'upload' to continue: " answer
  [ "$answer" = upload ] || { echo "Not uploaded."; exit 1; }
fi
args=(--bucket "$bucket" --kms-key-arn "$kms")
[ -z "$fixture" ] || args+=(--fixture "$fixture")
[ -z "$day" ] || args+=(--day "$day")
! $replace || args+=(--replace)
"$OPERATOR_PYTHON" scripts/upload-source-fixture.py "${args[@]}"
