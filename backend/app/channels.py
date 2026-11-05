"""Channel intake shared by the local routes and the channel Lambdas.

features.email_intake (staff MIME paste), features.mock_whatsapp (signed local mock),
lambda_handlers.email_adapter (SES receipt) and lambda_handlers.wa_adapter (signed
webhook) normalize through this module: Message-ID dedupe with a byte fingerprint,
sender binding through the UNIQUE client_identities projection, the current ACTIVE
Agent owner check and attachment registration. Transport trust (staff session, HMAC,
SES verdicts) stays with each entry point.
"""
import hashlib
import hmac
import json
import re
import time
from email import policy
from email.parser import BytesParser
from uuid import uuid4

from . import records, storage
from .errors import fail

MAX_ATTACHMENTS = 5
LOCAL_ATTACHMENT_BYTES = 1024 * 1024
SIGNATURE_WINDOW_SECONDS = 300
MAX_SIGNED_BODY = 2 * 1024 * 1024
MAX_TEXT = 32000

# Stored, never chosen by a browser: an emailed document whose category the sender did not
# state. The owning Agent classifies it before F5 review; until then it has no job in flight.
UNCLASSIFIED = "UNCLASSIFIED"
WAITING_CLASSIFICATION = "WAITING_CLASSIFICATION"
HELD = "HELD"

# Signed adapters dedupe on the message ID alone, so a replay cannot move a message to another client.
SIGNED_ADAPTERS = frozenset({"SIGNED_LOCAL_MOCK", "SIGNED_WEBHOOK"})

# Attachment refusals that leave the rest of a cloud email intact (D-CH1 6).
ATTACHMENT_REFUSALS = frozenset({"UNSUPPORTED_FORMAT", "INVALID_BYTES", "SIZE_LIMIT", "REVIEW_CLOSED"})


# ---------- normalized source and dedupe ----------

def source(conn, client, channel, title, text, metadata, adapter, message_id, fingerprint):
    """Create one interaction source per (adapter, message), or return the existing one.

    The same message identity with different bytes is a replay conflict (409).
    """
    key = f"channel:{adapter}:{message_id}" if adapter in SIGNED_ADAPTERS else f"channel:{adapter}:{client['id']}:{message_id}"
    existing = conn.execute("SELECT fingerprint,response FROM idempotency WHERE id=?", (key,)).fetchone()
    if existing:
        if existing["fingerprint"] != fingerprint:
            fail(409, "MESSAGE_REPLAY_CONFLICT", "Message identity already exists with different bytes.")
        return records.load(conn, "source", json.loads(existing["response"])["id"])
    row = {"id": f"SRC-{uuid4().hex}", "clientId": client["id"], "channel": channel,
           "title": title[:200], "rawContent": text, "sourceMetadata": {**metadata, "timestamp": records.now()},
           "aiStatus": "NONE", "version": 1, "createdAt": records.now(), "intakeAdapter": adapter,
           "ownerAtCapture": client["assignedAgentId"]}
    row = records.save(conn, "source", row, client_id=client["id"])
    conn.execute("INSERT INTO idempotency(id,fingerprint,response) VALUES(?,?,?)", (key, fingerprint, json.dumps(row)))
    return row


def attach(conn, client, src, attachments, *, store=None, total_limit=LOCAL_ATTACHMENT_BYTES, partial=False):
    """Register bounded attachment bytes once per source.

    store(conn, owner, client_id, metadata, data, source_id) binds one attachment; the default is
    the local file adapter. With partial=True (cloud email), a refusal in ATTACHMENT_REFUSALS skips
    that attachment and is listed on the source; every other error still fails the message.
    """
    if src.get("attachmentIds") or src.get("attachmentRefusals") or not attachments:
        return src
    if len(attachments) > MAX_ATTACHMENTS or sum(len(data) for _, data in attachments) > total_limit:
        fail(413, "CHANNEL_ATTACHMENT_LIMIT",
             f"Channels accept up to {MAX_ATTACHMENTS} attachments, {total_limit // (1024 * 1024)} MiB in total. Larger files use direct upload.")
    store = store or storage.accept_channel_attachment
    owner = records.load(conn, "user", client["assignedAgentId"])
    accepted, refused = [], []
    for metadata, data in attachments:
        try:
            accepted.append(store(conn, owner, client["id"], metadata, data, src["id"]))
        except Exception as error:
            code = refusal_code(error)
            if not partial or code not in ATTACHMENT_REFUSALS:
                raise
            refused.append({"fileName": str(metadata.get("fileName", "attachment"))[:200], "code": code})
    src["attachmentIds"] = [x["id"] for x in accepted]
    if refused:
        src["attachmentRefusals"] = refused
    src["attachmentNotice"] = ("Documents use the evidence review workflow; audio is transcribed asynchronously."
                               if not refused else
                               "Some attachments were not accepted; ask the client to use a supported format or direct upload.")
    return records.save(conn, "source", src, client_id=client["id"], expected=src["version"])


def refusal_code(error):
    detail = getattr(error, "detail", None)
    return detail.get("code") if isinstance(detail, dict) else None


# ---------- sender binding ----------

def active_owner(conn, client):
    owner = records.load(conn, "user", client["assignedAgentId"])
    if client["status"] == "DELETED" or owner["status"] != "ACTIVE" or owner["role"] != "AGENT":
        fail(409, "CHANNEL_CLIENT_UNAVAILABLE", "Client has no current active Agent.")
    return owner


def normalize_phone(sender):
    return re.sub(r"[ -]", "", sender)


def bind_phone(conn, sender, claimed_client_id):
    # Prototype alias mapping uses the UNIQUE approved phone projection.
    # Provider signatures authenticate a message, not its claimed clientId.
    row = conn.execute("SELECT id FROM client_identities WHERE phone=?", (normalize_phone(sender),)).fetchone()
    if not row or row["id"] != claimed_client_id:
        fail(403, "CHANNEL_IDENTITY_MISMATCH", "Sender is not bound to the claimed client.")
    client = records.load(conn, "client", row["id"])
    active_owner(conn, client)
    return client


def bind_email(conn, address):
    """The From: address must be exactly one client's approved email (UNIQUE, stored lowercased)."""
    row = conn.execute("SELECT id FROM client_identities WHERE email=?", (address.strip().lower(),)).fetchone()
    if not row:
        fail(403, "CHANNEL_IDENTITY_MISMATCH", "Sender is not bound to a client.")
    client = records.load(conn, "client", row["id"])
    active_owner(conn, client)
    return client


# ---------- signed webhook ----------

def require_secret(secret):
    if not isinstance(secret, str) or len(secret) < 32:
        fail(503, "CHANNEL_NOT_CONFIGURED", "Configure a channel signing secret of at least 32 characters.")


def check_timestamp(stamp, now=None):
    try:
        stale = abs((time.time() if now is None else now) - int(stamp)) > SIGNATURE_WINDOW_SECONDS
    except (TypeError, ValueError):
        stale = True
    if stale:
        fail(401, "STALE_CHANNEL_SIGNATURE", "Channel signature timestamp is missing or stale.")


def check_signature(secret, stamp, raw, signature):
    expected = hmac.new(secret.encode(), stamp.encode() + b"." + bytes(raw), hashlib.sha256).hexdigest()
    if not isinstance(signature, str) or not hmac.compare_digest(signature, expected):
        fail(401, "INVALID_CHANNEL_SIGNATURE", "Invalid signed channel payload.")


# ---------- MIME ----------

def parse_mail(raw, *, categories, default_type):
    """Plain-text body, bounded Message-ID and typed attachments from one MIME message.

    default_type applies when X-Document-Type is absent. With default_type=UNCLASSIFIED (cloud),
    an unsupported value is also UNCLASSIFIED, because the sender, not staff, wrote the header.
    """
    message = BytesParser(policy=policy.default).parsebytes(raw)
    message_id = str(message.get("Message-ID", "")).strip()
    if not message_id or len(message_id) > 200:
        fail(422, "MESSAGE_ID_REQUIRED", "Provide a bounded Message-ID for duplicate-safe MIME intake.")
    part = message.get_body(preferencelist=("plain",)) if message.is_multipart() else message
    if not part or part.get_content_type() != "text/plain":
        fail(422, "PLAIN_TEXT_REQUIRED", "This MIME adapter requires a plain-text body; attachments use evidence uploads.")
    try:
        text = part.get_content()
    except (LookupError, UnicodeError):
        fail(422, "INVALID_MIME", "Unable to decode this message safely.")
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= MAX_TEXT:
        fail(422, "INVALID_MIME", "Message body must contain 1–32,000 characters.")
    attachments = []
    for item in message.iter_attachments():
        declared = item.get("X-Document-Type")
        document_type = str(declared).strip() if declared is not None else default_type
        if document_type not in categories:
            if default_type != UNCLASSIFIED:
                fail(422, "UNSUPPORTED_DOCUMENT", "Set a supported X-Document-Type for this attachment.")
            document_type = UNCLASSIFIED
        metadata = {"fileName": item.get_filename() or "attachment", "mimeType": item.get_content_type(),
                    "documentType": document_type}
        attachments.append((metadata, item.get_payload(decode=True) or b""))
    return {"message": message, "messageId": message_id, "subject": str(message.get("Subject", "Email")),
            "text": text, "attachments": attachments}


# ---------- cloud attachment store (D-CH1) ----------

class CloudAttachmentStore:
    """Writes each attachment once to S3 and binds its exact version, like a finalized browser upload.

    documents / audio are S3PrivateObjects for B08 (originals/) and B06 (audio/). Evidence IDs are
    derived from the message's exact B05 object (uuid5 of bucket/key/version/index), so a retried
    delivery reuses the same keys and write_once returns the already-stored version.
    Checks run before any SQL write or S3 PUT, so a refused attachment leaves nothing behind.
    """

    def __init__(self, documents, audio, seed):
        self.documents, self.audio, self.seed, self.index = documents, audio, seed, 0

    def next_id(self):
        import uuid
        self.index += 1
        return str(uuid.uuid5(uuid.NAMESPACE_URL, f"crm-channel-attachment:{self.seed}:{self.index}"))

    def __call__(self, conn, owner, client_id, metadata, data, source_id):
        evidence_id = self.next_id()
        mime = metadata["mimeType"].lower().split(";")[0]
        kind = "AUDIO" if mime in storage.AUDIO_TYPES else "DOCUMENT"
        if kind == "AUDIO":
            metadata = {**metadata, "documentType": "AUDIO"}
        elif mime not in storage.DOCUMENT_TYPES:
            fail(422, "UNSUPPORTED_FORMAT", "Use a supported PDF/image or audio format.")
        if not 0 < len(data) <= 20 * 1024 * 1024:
            fail(422, "SIZE_LIMIT", "Uploads are limited to 20 MiB.")
        if not storage.signature_matches(mime, data):
            fail(422, "INVALID_BYTES", "Attachment bytes do not match the declared format.")
        registration = storage.register_upload(conn, owner, client_id, {**metadata, "mimeType": mime, "fileSizeBytes": len(data)},
                                               kind, evidence_id=evidence_id)
        target = self.audio if kind == "AUDIO" else self.documents
        receipt = target.write_once(evidence_id, data, mime_type=mime)
        stamp = records.now()
        conn.execute("UPDATE uploads SET accepted_path=?,digest=?,accepted_at=? WHERE id=?",
                     (f"s3://{target.bucket}/{receipt['key']}?versionId={receipt['versionId']}", receipt["sha256"], stamp, evidence_id))
        evidence = records.load(conn, "evidence", evidence_id)
        evidence.update(uploadStatus="UPLOADED", uploadedAt=stamp, sha256=receipt["sha256"], acceptedVersion=receipt["versionId"],
                        s3Key=receipt["key"], channelSourceId=source_id, attachmentStatus="STORED_AWAITING_PROCESSING")
        evidence = records.save(conn, "evidence", evidence, expected=evidence["version"])
        if kind == "AUDIO":
            records.save(conn, "source", {"id": evidence_id, "clientId": client_id, "channel": "PHONE_AUDIO", "title": evidence["fileName"],
                                          "rawContent": "", "sourceMetadata": {"timestamp": stamp, "audioFileName": evidence["fileName"],
                                                                                "channelSourceId": source_id},
                                          "transcriptionJobId": registration["jobId"], "transcriptionStatus": "PENDING",
                                          "aiStatus": "NONE", "version": 1, "createdAt": stamp}, client_id=client_id)
        hold(conn, registration["jobId"], evidence["documentType"] == UNCLASSIFIED)
        return evidence


def hold(conn, job_id, unclassified):
    """PENDING job (the publisher sends it once its kind is enabled), or held until the Agent classifies it."""
    if unclassified:
        conn.execute("UPDATE jobs SET status=? WHERE id=?", (WAITING_CLASSIFICATION, job_id))
        conn.execute("UPDATE outbox SET status=? WHERE job_id=? AND status='PENDING'", (HELD, job_id))
    else:
        conn.execute("UPDATE jobs SET status='PENDING' WHERE id=?", (job_id,))


def classify(conn, client_id, evidence_id, document_type, expected_version):
    """Agent sets the category of an UNCLASSIFIED document; its one job is released, never re-created."""
    evidence = records.load(conn, "evidence", evidence_id)
    if not evidence or evidence.get("clientId") != client_id or evidence.get("kind") != "DOCUMENT":
        fail(404, "NOT_FOUND", "Evidence not found.")
    if evidence["documentType"] != UNCLASSIFIED:
        fail(409, "ALREADY_CLASSIFIED", "This document already has a category.")
    if evidence["version"] != expected_version:
        fail(409, "VERSION_CONFLICT", "This document changed; reload it before classifying.")
    storage.ensure_document_review_open(conn, client_id)
    evidence["documentType"] = document_type
    evidence = records.save(conn, "evidence", evidence, expected=expected_version)
    job = conn.execute("SELECT status FROM jobs WHERE id=?", (evidence["jobId"],)).fetchone()
    if job and job["status"] == WAITING_CLASSIFICATION:
        conn.execute("UPDATE jobs SET status='PENDING',updated_at=? WHERE id=?", (records.now(), evidence["jobId"]))
        conn.execute("UPDATE outbox SET status='PENDING' WHERE job_id=? AND status=?", (evidence["jobId"], HELD))
    return evidence


# ---------- inbound email trust (D-CH2) ----------

SES_AUTHSERV_ID = "amazonses.com"
# Added in transit by SES or relays; they differ between deliveries of one message.
TRACE_HEADERS = frozenset({"received", "return-path", "authentication-results", "received-spf", "delivered-to",
                           "x-original-to", "arc-seal", "arc-message-signature", "arc-authentication-results"})


class MailRefused(Exception):
    """A received message that will never be accepted; recorded, acknowledged, kept in B05."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _header_lines(raw):
    """Unfolded (name, raw line bytes) for the header block, and the body bytes."""
    split = re.search(rb"\r?\n\r?\n", raw)
    head, body = (raw[:split.start()], raw[split.end():]) if split else (raw, b"")
    lines = []
    for line in re.split(rb"\r?\n", head):
        if line[:1] in (b" ", b"\t") and lines:
            lines[-1] = (lines[-1][0], lines[-1][1] + b"\n" + line)
        elif line:
            name = line.split(b":", 1)[0].strip().lower().decode("latin-1")
            lines.append((name, line))
    return lines, body


def mail_fingerprint(raw):
    """SHA-256 of the message without trace headers, so an SMTP retry is a duplicate, not a conflict."""
    lines, body = _header_lines(raw)
    digest = hashlib.sha256()
    for name, line in lines:
        if name in TRACE_HEADERS or name.startswith("x-ses-"):
            continue
        digest.update(line.rstrip() + b"\n")
    digest.update(b"\n" + body)
    return digest.hexdigest()


def _results(value):
    """Authentication-Results (RFC 8601) -> authserv-id and [(method, result, {property: value})]."""
    parts = [p.strip() for p in re.sub(r"\([^)]*\)", "", value).split(";")]
    found = []
    for part in parts[1:]:
        tokens = part.split()
        if not tokens or "=" not in tokens[0]:
            continue
        method, result = tokens[0].split("=", 1)
        props = dict(t.split("=", 1) for t in tokens[1:] if "=" in t)
        found.append((method.lower(), result.lower(), {k.lower(): v.strip('"') for k, v in props.items()}))
    return parts[0].lower(), found


def _aligned(signing_domain, from_domain):
    signing_domain, from_domain = signing_domain.lower().lstrip("@"), from_domain.lower()
    return bool(signing_domain) and (from_domain == signing_domain or from_domain.endswith("." + signing_domain))


def sender_address(message):
    """Exactly one From: address; a Sender: on another domain is refused (D-CH2)."""
    from email.utils import getaddresses
    values = message.get_all("From") or []
    addresses = [a for _, a in getaddresses([str(v) for v in values]) if a]
    if len(values) != 1 or len(addresses) != 1 or not re.fullmatch(r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+", addresses[0]):
        raise MailRefused("SENDER_INVALID")
    address = addresses[0].lower()
    sender = message.get_all("Sender") or []
    if sender:
        named = [a for _, a in getaddresses([str(v) for v in sender]) if a]
        if len(named) != 1 or named[0].lower().rsplit("@", 1)[-1] != address.rsplit("@", 1)[1]:
            raise MailRefused("SENDER_INVALID")
    return address


def check_verdicts(raw, from_address):
    """Trust only the topmost SES-added verdict headers; anything missing or failing refuses.

    SES prepends its headers, so a copy written by the sender is always further down.
    Accept DMARC=pass, or DKIM=pass for a domain aligned with the From: domain.
    """
    lines, _ = _header_lines(raw)
    first = {}
    for name, line in lines:
        first.setdefault(name, line.split(b":", 1)[1].decode("utf-8", "replace").replace("\n", " ").strip())
    spam, virus, results = first.get("x-ses-spam-verdict"), first.get("x-ses-virus-verdict"), first.get("authentication-results")
    if spam is None or virus is None or results is None:
        raise MailRefused("VERDICT_MISSING")
    authserv, found = _results(results)
    if authserv != SES_AUTHSERV_ID:
        raise MailRefused("VERDICT_MISSING")
    if spam.upper() == "FAIL":
        raise MailRefused("SPAM")
    if virus.upper() == "FAIL":
        raise MailRefused("VIRUS")
    from_domain = from_address.rsplit("@", 1)[1]
    if any(m == "dmarc" and r == "pass" for m, r, _ in found):
        return "DMARC"
    for method, result, props in found:
        if method == "dkim" and result == "pass":
            domain = props.get("header.d") or props.get("header.i", "").rsplit("@", 1)[-1]
            if _aligned(domain, from_domain):
                return "DKIM_ALIGNED"
    raise MailRefused("SENDER_UNAUTHENTICATED")
