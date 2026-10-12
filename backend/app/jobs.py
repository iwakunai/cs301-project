import json
import time
import uuid
from .records import now
from .errors import fail


def enqueue(conn, kind, client_id, payload):
    id, stamp = str(uuid.uuid4()), now()
    conn.execute("""INSERT INTO jobs(id,kind,client_id,payload,status,available_at,created_at,updated_at)
        VALUES(?,?,?,?,?,?,?,?)""", (id, kind, client_id, json.dumps(payload), "PENDING", int(time.time()), stamp, stamp))
    conn.execute("INSERT INTO outbox(id,job_id,status,created_at) VALUES(?,?,?,?)", (id, id, "PENDING", stamp))
    return {"jobId": id, "statusUrl": f"/api/v1/jobs/{id}", "message": "Saved for background processing.", "acceptedAt": stamp}


def get(conn, id):
    row = conn.execute("SELECT * FROM jobs WHERE id=?", (id,)).fetchone()
    if not row:
        fail(404, "NOT_FOUND", "Job not found.")
    result = dict(row)
    result["jobId"] = result["id"]
    result["payload"] = json.loads(result["payload"])
    result["result"] = json.loads(result["result"]) if result["result"] else {}
    return result


def public(job):
    return {"jobId": job["id"], "status": job["status"], "progressPercent": 100 if job["status"] == "COMPLETED" else 40 if job["status"] == "RUNNING" else 0,
            **job.get("result", {}), "error": job.get("error")}
