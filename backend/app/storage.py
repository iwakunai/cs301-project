"""Private local file adapter with exact accepted bytes and single-use capability.

AWS replaces this with registered, version-bound S3 uploads; this endpoint is
not claiming SSE-KMS, Object Lock, malware detection or direct S3 parity.
"""
import hashlib
import hmac
import json
import os
import secrets
import time
import uuid
from pathlib import Path
from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from . import db, jobs, records
from .auth import current_user
from .core import authorize_client
from .errors import fail

router=APIRouter(prefix="/api/v1",tags=["Registered uploads"])
ROOT=Path(os.getenv("OBJECT_ROOT",str(Path(__file__).resolve().parents[1]/".local"/"objects")))
DOCUMENT_TYPES={"application/pdf","image/tiff","image/jpeg","image/png"}
AUDIO_TYPES={"audio/wav","audio/x-wav","audio/mpeg","audio/mp4","audio/ogg","audio/flac","audio/webm"}


def ensure_document_review_open(conn, client_id):
    # Serialize acceptance, decisions and result enrollment against the same
    # review row. A version check alone cannot fence bytes accepted mid-decision.
    lock=" FOR UPDATE" if conn.postgres else ""
    row=conn.execute("SELECT data FROM records WHERE kind='onboarding' AND id=?"+lock,(client_id,)).fetchone()
    if row and json.loads(row["data"]).get("status") in {"APPROVED","REJECTED"}:
        fail(409,"REVIEW_CLOSED","Reopen the evidence review before submitting another document, including channel attachments.")


def register_upload(conn,actor,client_id,data,kind,evidence_id=None):
    """evidence_id: a server-derived canonical UUID (cloud channel attachments, so a retry reuses its S3 key)."""
    if kind=="DOCUMENT":ensure_document_review_open(conn,client_id)
    mime=data["mimeType"].lower()
    if mime not in (DOCUMENT_TYPES if kind=="DOCUMENT" else AUDIO_TYPES):fail(422,"UNSUPPORTED_FORMAT","Use a supported PDF/image or audio format.")
    size=data["fileSizeBytes"]
    if not 0<size<=20*1024*1024:fail(422,"SIZE_LIMIT","Uploads are limited to 20 MiB.")
    id,token=evidence_id or str(uuid.uuid4()),secrets.token_urlsafe(32)
    job=jobs.enqueue(conn,kind,client_id,{"evidenceId":id,"actorId":actor["id"],"ownerId":actor["id"]})
    conn.execute("UPDATE jobs SET status='WAITING_UPLOAD' WHERE id=?",(job["jobId"],))
    conn.execute("INSERT INTO uploads(id,client_id,actor_id,kind,token_hash,expires_at,expected_size,mime,job_id) VALUES(?,?,?,?,?,?,?,?,?)",(id,client_id,actor["id"],kind,hashlib.sha256(token.encode()).hexdigest(),int(time.time())+300,size,mime,job["jobId"]))
    evidence={"id":id,"clientId":client_id,"documentType":data.get("documentType","AUDIO"),"fileName":Path(data["fileName"]).name,"fileSizeBytes":size,"mimeType":mime,"uploadStatus":"REGISTERED","s3Key":f"local/{kind.lower()}/{id}","registeredAt":records.now(),"jobId":job["jobId"],"kind":kind,"version":1}
    records.save(conn,"evidence",evidence,client_id=client_id)
    return {"evidenceId":id,"jobId":job["jobId"],"directUploadUrl":f"/api/v1/uploads/{id}?token={token}","requiredHeaders":{"Content-Type":mime},"expiresInSeconds":300}


def signature_matches(mime,data):
    if mime=="application/pdf":return data.startswith(b"%PDF-")
    if mime=="image/png":return data.startswith(b"\x89PNG\r\n\x1a\n")
    if mime=="image/jpeg":return data.startswith(b"\xff\xd8\xff")
    if mime=="image/tiff":return data[:4] in (b"II*\x00",b"MM\x00*")
    if mime in {"audio/wav","audio/x-wav"}:return data[:4]==b"RIFF" and data[8:12]==b"WAVE"
    if mime=="audio/mpeg":return data.startswith(b"ID3") or (len(data)>1 and data[0]==255 and data[1]&224==224)
    if mime=="audio/ogg":return data.startswith(b"OggS")
    if mime=="audio/flac":return data.startswith(b"fLaC")
    if mime=="audio/webm":return data.startswith(b"\x1aE\xdf\xa3")
    if mime=="audio/mp4":return data[4:8]==b"ftyp"
    return False


def accept_channel_attachment(conn,actor,client_id,metadata,data,source_id):
    """Trusted normalized channel bytes reuse the exact private upload binding."""
    mime=metadata["mimeType"].lower().split(";")[0]
    kind="AUDIO" if mime in AUDIO_TYPES else "DOCUMENT"
    if kind=="AUDIO":metadata={**metadata,"documentType":"AUDIO"}
    if not signature_matches(mime,data):fail(422,"INVALID_BYTES","Attachment bytes do not match the declared format.")
    registration=register_upload(conn,actor,client_id,{**metadata,"mimeType":mime,"fileSizeBytes":len(data)},kind)
    id=registration["evidenceId"]
    digest=hashlib.sha256(data).hexdigest();path=ROOT/"originals"/id
    path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
    conn.execute("UPDATE uploads SET accepted_path=?,digest=?,accepted_at=? WHERE id=?",(str(path),digest,records.now(),id))
    evidence=records.load(conn,"evidence",id)
    evidence.update(uploadStatus="UPLOADED",uploadedAt=records.now(),sha256=digest,acceptedVersion=1,channelSourceId=source_id)
    records.save(conn,"evidence",evidence,expected=evidence["version"])
    if kind=="AUDIO":
        records.save(conn,"source",{"id":id,"clientId":client_id,"channel":"PHONE_AUDIO","title":evidence["fileName"],"rawContent":"","sourceMetadata":{"timestamp":records.now(),"audioFileName":evidence["fileName"],"channelSourceId":source_id},"transcriptionJobId":registration["jobId"],"transcriptionStatus":"PENDING","aiStatus":"NONE","version":1,"createdAt":records.now()},client_id=client_id)
    conn.execute("UPDATE jobs SET status='PENDING' WHERE id=?",(registration["jobId"],))
    return evidence


@router.put("/uploads/{id}")
async def upload(id:str,request:Request,token:str,actor=Depends(current_user)):
    with db.tx() as c:
        row=c.execute("SELECT * FROM uploads WHERE id=?",(id,)).fetchone()
        if not row:fail(404,"NOT_FOUND","Upload registration not found.")
        authorize_client(c,actor,row["client_id"],write=True)
        if row["actor_id"]!=actor["id"] or row["expires_at"]<int(time.time()) or not hmac.compare_digest(row["token_hash"],hashlib.sha256(token.encode()).hexdigest()):fail(403,"UPLOAD_EXPIRED","Request a new upload registration.")
        if row["accepted_path"]:fail(409,"UPLOAD_BOUND","This registration already has accepted bytes.")
        if request.headers.get("content-type","").split(";")[0]!=row["mime"]:fail(422,"MIME_MISMATCH","Upload Content-Type differs from registration.")
    data=bytearray()
    async for part in request.stream():
        data.extend(part)
        if len(data)>row["expected_size"]:fail(413,"SIZE_MISMATCH","Upload exceeds its registered size.")
    if len(data)!=row["expected_size"]:fail(422,"SIZE_MISMATCH","Upload size differs from registration.")
    if not signature_matches(row["mime"],data):fail(422,"INVALID_BYTES","File header does not match its declared format.")
    digest=hashlib.sha256(data).hexdigest();path=ROOT/"originals"/id
    path.parent.mkdir(parents=True,exist_ok=True)
    # Persist once while registration is locked. Failures leave no accepted SQL binding.
    with db.tx() as c:
        lock=" FOR UPDATE" if c.postgres else ""
        fresh=c.execute("SELECT * FROM uploads WHERE id=?"+lock,(id,)).fetchone()
        authorize_client(c,actor,fresh["client_id"],write=True)
        if fresh["kind"]=="DOCUMENT":ensure_document_review_open(c,fresh["client_id"])
        if fresh["accepted_path"]:fail(409,"UPLOAD_BOUND","Upload already accepted.")
        if fresh["expires_at"]<int(time.time()):fail(403,"UPLOAD_EXPIRED","Upload capability expired.")
        with path.open("wb") as out:out.write(data)
        c.execute("UPDATE uploads SET accepted_path=?,digest=?,accepted_at=? WHERE id=?",(str(path),digest,records.now(),id))
        evidence=records.load(c,"evidence",id);evidence.update(uploadStatus="UPLOADED",uploadedAt=records.now(),sha256=digest,acceptedVersion=1)
        records.save(c,"evidence",evidence,expected=evidence["version"])
        if row["kind"]=="AUDIO":
            source={"id":id,"clientId":row["client_id"],"channel":"PHONE_AUDIO","title":evidence["fileName"],"rawContent":"","sourceMetadata":{"timestamp":records.now(),"audioFileName":evidence["fileName"]},"transcriptionJobId":row["job_id"],"transcriptionStatus":"PENDING","aiStatus":"NONE","version":1,"createdAt":records.now()}
            records.save(c,"source",source,client_id=row["client_id"])
        c.execute("UPDATE jobs SET status='PENDING' WHERE id=?",(row["job_id"],))
    return {key: evidence[key] for key in ("id", "uploadStatus", "uploadedAt")}


class AudioCompletion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    versionId: str | None = Field(default=None, min_length=1, max_length=1024, pattern=r"^[^\x00-\x1f]+$")


@router.post("/uploads/{id}/complete")
def complete_audio(id: str, body: AudioCompletion, request: Request, actor=Depends(current_user)):
    from . import runtime, audio_cloud
    if not runtime.is_cloud():
        fail(404, "NOT_FOUND", "Cloud upload completion is unavailable in this environment.")
    with db.tx() as c:
        row = c.execute("SELECT kind,client_id FROM uploads WHERE id=?", (id,)).fetchone()
        if not row:
            fail(404, "NOT_FOUND", "Upload registration not found.")
        authorize_client(c, actor, row["client_id"], write=True)
        kind = row["kind"]
    from .aws.storage import ObjectIntegrityError
    try:
        if kind == "DOCUMENT":
            from . import document_cloud
            result = document_cloud.complete(actor, id, body.versionId)
        else:
            result = audio_cloud.complete(actor, id, body.versionId)
    except (ObjectIntegrityError, ValueError):
        fail(422, "ORIGINAL_INTEGRITY", "The original could not be verified against its registration.")
    request.state.audit_action = f"{kind}_UPLOAD_ACCEPTED"
    request.state.audit_entity_type = "EVIDENCE"
    request.state.audit_entity_id = id
    with db.tx() as c:
        request.state.audit_client_id = c.execute("SELECT client_id FROM uploads WHERE id=?", (id,)).fetchone()["client_id"]
    return result


@router.get("/evidence/{id}/access")
def access(id:str,actor=Depends(current_user)):
    with db.tx() as c:
        ev=records.load(c,"evidence",id);authorize_client(c,actor,ev["clientId"],write=True)
        from . import runtime
        cloud_audio = runtime.is_cloud() and ev.get("kind") == "AUDIO"
        cloud_document = runtime.is_cloud() and ev.get("kind") == "DOCUMENT"
        row=c.execute("SELECT accepted_path FROM uploads WHERE id=?",(id,)).fetchone()
        if not row or not row["accepted_path"]:fail(404,"ORIGINAL_UNAVAILABLE","This record has no uploaded original. Upload a file to review it.")
        # Channel attachments on cloud are bound to an exact S3 version; scoped viewing of S3
        # originals belongs to the documents-audio slice (docs/aws-channels/DOCUMENTS-AUDIO-HANDOFF.md).
        if row["accepted_path"].startswith("s3://") and not (cloud_audio or cloud_document):fail(409,"ORIGINAL_VIEW_UNAVAILABLE","This original is stored safely, but viewing it is not available yet.")
    if cloud_document:
        from . import document_cloud
        return document_cloud.access(actor, id)
    if cloud_audio:
        from . import audio_cloud
        return audio_cloud.access(actor, id)
    return {"accessUrl":f"/api/v1/evidence/{id}/original","expiresInSeconds":0}


@router.get("/evidence/{id}/original")
def original(id:str,actor=Depends(current_user)):
    with db.tx() as c:
        ev=records.load(c,"evidence",id);authorize_client(c,actor,ev["clientId"],write=True)
        row=c.execute("SELECT * FROM uploads WHERE id=?",(id,)).fetchone()
        if not row or not row["accepted_path"]:fail(404,"ORIGINAL_UNAVAILABLE","No accepted original.")
        if row["accepted_path"].startswith("s3://"):fail(409,"ORIGINAL_VIEW_UNAVAILABLE","This original is stored safely, but viewing it is not available yet.")
        path=Path(row["accepted_path"])
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=row["digest"]:fail(409,"ORIGINAL_INTEGRITY","Original failed integrity verification.")
    return FileResponse(path,media_type=ev["mimeType"],filename=ev["fileName"],headers={"Cache-Control":"no-store","Content-Security-Policy":"sandbox","X-Content-Type-Options":"nosniff"})
