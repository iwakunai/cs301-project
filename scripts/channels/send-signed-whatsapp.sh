#!/usr/bin/env bash
# Sign and send one synthetic WhatsApp message to the CRM webhook (channels slice, D-CH3).
#
#   AWS_PROFILE=<profile> scripts/channels/send-signed-whatsapp.sh --client-id <id> --phone <+65...> [--text <body>]
#       [--message-id <id>] [--yes]
#
# The webhook is POST https://api.<domain_name>/api/v1/channels/whatsapp. The key is read from the
# <project>-<environment>/channel-signing secret (M10) and passed to Python through the environment only:
# it is never printed or put on a command line. Signature = hex HMAC-SHA256(key, timestamp + "." + body)
# in X-Channel-Signature, with X-Channel-Timestamp (Unix seconds; the adapter allows ±300 s). The phone
# must be the client's approved phone. Text only: the adapter refuses media with 422 in this slice.
# Shows the request, asks for a typed confirmation (unless --yes), sends once and prints the response.
set -euo pipefail
cd "$(dirname "$0")/.."

die() { echo "send-signed-whatsapp: $*" >&2; exit 1; }

client_id=""; phone=""; text="Hello, can we move our meeting to Friday? Synthetic demo message."; message_id=""; yes=false
while [ $# -gt 0 ]; do
  case "$1" in
    --client-id) [ $# -ge 2 ] || die "--client-id needs a value."; client_id="$2"; shift 2 ;;
    --phone) [ $# -ge 2 ] || die "--phone needs a value."; phone="$2"; shift 2 ;;
    --text) [ $# -ge 2 ] || die "--text needs text."; text="$2"; shift 2 ;;
    --message-id) [ $# -ge 2 ] || die "--message-id needs a value."; message_id="$2"; shift 2 ;;
    --yes) yes=true; shift ;;
    -h|--help) sed -n '2,/^set -euo/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "unknown argument: $1 (see --help)." ;;
  esac
done
[ -n "$client_id" ] && [ -n "$phone" ] || die "--client-id and --phone are required."
for tool in aws python3; do command -v "$tool" >/dev/null || die "$tool is not installed."; done
[ -f tofu/prod.tfvars ] || die "missing tofu/prod.tfvars (see tofu/prod.tfvars.example)."
tfvar() { sed -n "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*\"\([^\"]*\)\".*/\1/p" tofu/prod.tfvars | head -1; }
expected="$(tfvar allowed_account_id)"; domain="$(tfvar domain_name)"; environment="$(tfvar environment)"
project="$(tfvar project)"; project="${project:-g4t1-crm}"
[ -n "$expected" ] && [ -n "$domain" ] && [ -n "$environment" ] || die "allowed_account_id, domain_name or environment is not set in tofu/prod.tfvars."

actual="$(aws sts get-caller-identity --query Account --output text 2>/dev/null)" \
  || die "no usable AWS credentials. Set AWS_PROFILE to a working profile."
[ "$actual" = "$expected" ] || die "credentials are for account $actual but tofu/prod.tfvars allows $expected."
export AWS_REGION=ap-southeast-1 AWS_DEFAULT_REGION=ap-southeast-1

url="https://api.$domain/api/v1/channels/whatsapp"
message_id="${message_id:-wa-$(python3 -I -c 'import uuid; print(uuid.uuid4().hex[:16])')}"
echo "About to send a signed message to $url as $phone for client $client_id (messageId $message_id)."
if ! $yes; then
  [ -t 0 ] || die "no terminal to confirm. Re-run interactively, or add --yes."
  read -r -p "Type 'send' to continue: " answer
  [ "$answer" = send ] || { echo "Not sent."; exit 1; }
fi

CHANNEL_KEY="$(aws secretsmanager get-secret-value --secret-id "$project-$environment/channel-signing" --query SecretString --output text 2>/dev/null)" \
  || die "could not read $project-$environment/channel-signing (is the channels slice deployed and the value set? see M10)."
[ "${#CHANNEL_KEY}" -ge 32 ] || die "the signing key is shorter than 32 characters; the adapter refuses with 503."
export CHANNEL_KEY
URL="$url" CLIENT_ID="$client_id" PHONE="$phone" TEXT="$text" MESSAGE_ID="$message_id" python3 -I - <<'PY'
import hashlib, hmac, json, os, time, urllib.error, urllib.request
body = json.dumps({"clientId": os.environ["CLIENT_ID"], "messageId": os.environ["MESSAGE_ID"],
                   "sender": os.environ["PHONE"], "text": os.environ["TEXT"]}).encode()
stamp = str(int(time.time()))
signature = hmac.new(os.environ.pop("CHANNEL_KEY").encode(), stamp.encode() + b"." + body, hashlib.sha256).hexdigest()
request = urllib.request.Request(os.environ["URL"], data=body, method="POST", headers={
    "Content-Type": "application/json", "X-Channel-Timestamp": stamp, "X-Channel-Signature": signature})
try:
    with urllib.request.urlopen(request, timeout=30) as response:
        print(response.status, json.loads(response.read()).get("id", ""))
except urllib.error.HTTPError as error:
    print(error.code, error.read().decode("utf-8", "replace")[:500])
    raise SystemExit(1)
PY
