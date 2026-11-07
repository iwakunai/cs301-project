#!/usr/bin/env bash
# Send one synthetic client email to the CRM inbox through SES (channels slice, D-CH2 demo).
#
#   AWS_PROFILE=<profile> scripts/channels/send-test-email.sh --from <name>@<domain_name> [--to <addr>@inbox.<domain_name>]
#       [--subject <text>] [--text <body>] [--attach <file> [--type <DOCUMENT_TYPE>]] [--message-id <id>] [--yes]
#
# SES sends from any address on the verified identity (domain_name in tofu/prod.tfvars) and DKIM-signs it as
# that domain, so the email-adapter accepts it through the aligned-DKIM branch. The sender must be a demo
# client's approved email. --type sets X-Document-Type; leave it out to see the UNCLASSIFIED path.
# Sandbox limits apply (200 messages/day, 1/s). Proves the receiving pipeline, not mail from an outside
# provider. Shows the message, asks for a typed confirmation (unless --yes), sends once.
set -euo pipefail
cd "$(dirname "$0")/.."

die() { echo "send-test-email: $*" >&2; exit 1; }

from=""; to=""; subject="Synthetic client follow-up"; text="Hello, following up on our meeting. Synthetic demo message."
attach=""; doc_type=""; message_id=""; yes=false
while [ $# -gt 0 ]; do
  case "$1" in
    --from) [ $# -ge 2 ] || die "--from needs an address."; from="$2"; shift 2 ;;
    --to) [ $# -ge 2 ] || die "--to needs an address."; to="$2"; shift 2 ;;
    --subject) [ $# -ge 2 ] || die "--subject needs text."; subject="$2"; shift 2 ;;
    --text) [ $# -ge 2 ] || die "--text needs text."; text="$2"; shift 2 ;;
    --attach) [ $# -ge 2 ] && [ -f "$2" ] || die "--attach needs an existing file."; attach="$2"; shift 2 ;;
    --type) [ $# -ge 2 ] || die "--type needs a document type."; doc_type="$2"; shift 2 ;;
    --message-id) [ $# -ge 2 ] || die "--message-id needs a value."; message_id="$2"; shift 2 ;;
    --yes) yes=true; shift ;;
    -h|--help) sed -n '2,/^set -euo/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "unknown argument: $1 (see --help)." ;;
  esac
done
for tool in aws python3; do command -v "$tool" >/dev/null || die "$tool is not installed."; done
[ -f tofu/prod.tfvars ] || die "missing tofu/prod.tfvars (see tofu/prod.tfvars.example)."
tfvar() { sed -n "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*\"\([^\"]*\)\".*/\1/p" tofu/prod.tfvars | head -1; }
expected="$(tfvar allowed_account_id)"; domain="$(tfvar domain_name)"
[ -n "$expected" ] && [ -n "$domain" ] || die "allowed_account_id or domain_name is not set in tofu/prod.tfvars."
[ -n "$from" ] || die "--from is required (an address on $domain that is a demo client's approved email)."
case "$from" in *"@$domain") ;; *) die "--from must be an address on the verified domain $domain." ;; esac
to="${to:-crm@inbox.$domain}"
case "$to" in *"@inbox.$domain") ;; *) die "--to must be an address on inbox.$domain (the receipt rule's recipient)." ;; esac

actual="$(aws sts get-caller-identity --query Account --output text 2>/dev/null)" \
  || die "no usable AWS credentials. Set AWS_PROFILE to a working profile."
[ "$actual" = "$expected" ] || die "credentials are for account $actual but tofu/prod.tfvars allows $expected."
export AWS_REGION=ap-southeast-1 AWS_DEFAULT_REGION=ap-southeast-1

input="$(mktemp)"; trap 'rm -f "$input"' EXIT
FROM="$from" TO="$to" SUBJECT="$subject" TEXT="$text" ATTACH="$attach" DOC_TYPE="$doc_type" MESSAGE_ID="$message_id" \
  python3 -I - "$input" <<'PY'
import base64, json, mimetypes, os, sys, uuid
from email.message import EmailMessage
from email.utils import make_msgid
from pathlib import Path
m = EmailMessage()
m["From"], m["To"], m["Subject"] = os.environ["FROM"], os.environ["TO"], os.environ["SUBJECT"]
m["Message-ID"] = os.environ["MESSAGE_ID"] or make_msgid(idstring=uuid.uuid4().hex[:12], domain=os.environ["FROM"].split("@")[1])
m.set_content(os.environ["TEXT"])
if os.environ["ATTACH"]:
    path = Path(os.environ["ATTACH"])
    ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    main, sub = ctype.split("/", 1)
    m.add_attachment(path.read_bytes(), maintype=main, subtype=sub, filename=path.name)
    if os.environ["DOC_TYPE"]:
        list(m.iter_attachments())[-1]["X-Document-Type"] = os.environ["DOC_TYPE"]
raw = m.as_bytes()
if len(raw) > 10 * 1024 * 1024:
    sys.exit("send-test-email: message exceeds 10 MiB.")
Path(sys.argv[1]).write_text(json.dumps({"FromEmailAddress": os.environ["FROM"], "Destination": {"ToAddresses": [os.environ["TO"]]},
                                         "Content": {"Raw": {"Data": base64.b64encode(raw).decode()}}}))
print(f"Message-ID {m['Message-ID']}, {len(raw)} bytes")
PY

echo "About to send through SES in account $actual: $from -> $to, subject \"$subject\"${attach:+, attachment $(basename "$attach")${doc_type:+ ($doc_type)}}."
if ! $yes; then
  [ -t 0 ] || die "no terminal to confirm. Re-run interactively, or add --yes."
  read -r -p "Type 'send' to continue: " answer
  [ "$answer" = send ] || { echo "Not sent."; exit 1; }
fi
aws sesv2 send-email --cli-input-json "file://$input" --query MessageId --output text
echo "Sent. SES writes it to B05 raw/; email-adapter refusals appear in audit as EMAIL_REFUSED with a reason code."
