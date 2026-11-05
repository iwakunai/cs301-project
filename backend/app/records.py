import contextvars
import json
import uuid
from datetime import datetime, timezone
from .errors import fail

actor_id = contextvars.ContextVar("actor_id", default=None)
request_context = contextvars.ContextVar("request_context", default=None)


def now():
    return datetime.now(timezone.utc).isoformat()


def load(conn, kind, id):
    row = conn.execute("SELECT data FROM records WHERE kind=? AND id=?", (kind, id)).fetchone()
    if not row:
        fail(404, "NOT_FOUND", "Requested record is not available.")
    return json.loads(row["data"])


def list_records(conn, kind, client_id=None):
    sql, args = "SELECT data FROM records WHERE kind=?", [kind]
    if client_id is not None:
        sql += " AND client_id=?"
        args.append(client_id)
    return [json.loads(r["data"]) for r in conn.execute(sql + " ORDER BY id", args).fetchall()]


def save(conn, kind, data, client_id=None, owner_id=None, expected=None):
    if kind == "client":
        data["email"] = data["email"].strip().lower()
        data["phone"] = "+" + data["phone"].replace(" ", "").replace("-", "").lstrip("+")
    id = data.get("id") or data.get("jobId") or data.get("clientId")
    if not id:
        raise ValueError("Record requires id, jobId or clientId")
    lock = " FOR UPDATE" if conn.postgres else ""
    old = conn.execute("SELECT data,version,client_id,owner_id FROM records WHERE kind=? AND id=?" + lock, (kind, id)).fetchone()
    if expected is not None and (old is None or old["version"] != expected):
        fail(409, "VERSION_CONFLICT", "This record changed. Refresh before retrying.")
    version = int(data.get("version", data.get("reviewVersion", (old["version"] + 1) if old else 1)))
    if old and version <= old["version"]:
        version = old["version"] + 1
    data["version"] = version
    if "reviewVersion" in data:
        data["reviewVersion"] = version
    client_id = client_id or data.get("clientId") or (old["client_id"] if old else None)
    owner_id = owner_id or data.get("assignedAgentId") or (old["owner_id"] if old else None)
    serialized = json.dumps(data, sort_keys=True)
    if kind == "ocr":
        from . import runtime
        if runtime.is_cloud() and len(serialized.encode()) > 24 * 1024:
            # Audit reads old+new snapshots together; both must fit the Data API row limit.
            fail(422, "DOCUMENT_STORAGE_LIMIT", "Extracted document exceeds its safe review size. Use a shorter document or manual review.")
    if kind == "client":
        conn.execute("INSERT INTO client_identities(id,email,phone) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET email=excluded.email,phone=excluded.phone",
                     (id, data["email"].strip().lower(), data["phone"].replace(" ", "").replace("-", "")))
    conn.execute("""INSERT INTO records(kind,id,client_id,owner_id,version,data) VALUES(?,?,?,?,?,?)
        ON CONFLICT(kind,id) DO UPDATE SET client_id=excluded.client_id,
        owner_id=excluded.owner_id,version=excluded.version,data=excluded.data""",
        (kind, id, client_id, owner_id, version, serialized))
    context = request_context.get()
    actor = (context or {}).get("actor")
    revision_id, stamp = str(uuid.uuid4()), now()
    conn.execute("INSERT INTO revisions(id,kind,entity_id,actor_id,created_at,before_data,after_data) VALUES(?,?,?,?,?,?,?)",
                 (revision_id, kind, id, actor["id"] if actor else actor_id.get(), stamp, old["data"] if old else None, serialized))
    if actor:
        conn.execute("INSERT INTO revision_context(id,actor_data) VALUES(?,?)", (revision_id,json.dumps({k:actor[k] for k in ("id","name","role")})))
        context["revisions"].append(revision_id)
    return data
