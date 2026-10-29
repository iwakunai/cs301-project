"""Local durable publisher/worker process; bounded work and expired-lease recovery.

SQL queue is a local adapter, not SQS emulation. AWS needs independent publisher,
SQS consumers, trusted event envelopes and partial-batch handlers.
"""
import hashlib
import json
import os
import logging
import smtplib
import time
from datetime import date
from email.message import EmailMessage
from pathlib import Path
from . import audit,db,features,imports,jobs,records,seed,storage,media,ai


def claim():
    with db.tx() as c:
        c.execute("UPDATE outbox SET status='PUBLISHED',published_at=? WHERE status='PENDING'",(records.now(),))
        sql="SELECT id FROM jobs WHERE ((status='PENDING' AND available_at<=?) OR (status='RUNNING' AND lease_until<?))"
        args=[int(time.time()),int(time.time())]
        kinds=[k.strip() for k in os.getenv("WORKER_KINDS","").split(",") if k.strip()]
        if kinds:
            sql+=" AND kind IN ("+",".join("?" for _ in kinds)+")";args.extend(kinds)
        sql+=" ORDER BY created_at LIMIT 1"
        if c.postgres:sql+=" FOR UPDATE SKIP LOCKED"
        row=c.execute(sql,args).fetchone()
        if not row:return None
        c.execute("UPDATE jobs SET status='RUNNING',attempts=attempts+1,lease_until=?,updated_at=? WHERE id=?",(int(time.time())+60,records.now(),row["id"]))
        return jobs.get(c,row["id"])


def send_notification(job):
    id=job["id"]
    with db.tx() as c:
        cl=records.load(c,"client",job["client_id"])
        owner=records.load(c,"user",cl["assignedAgentId"])
        payload=job["payload"]
        queued_owner=payload.get("ownerId") or payload.get("actorId")
        if owner["status"]!="ACTIVE" or (cl["status"]=="DELETED" and payload.get("purpose")!="CLIENT_DELETED") or (queued_owner and queued_owner!=owner["id"]) or (payload.get("version") and payload["version"]!=cl["version"]):return {"suppressed":True}
        if payload.get("attemptId"):
            review=features.kyc(c,cl)
            attempt=next((a for a in review["contactAttempts"] if a["id"]==payload["attemptId"]),None)
            if not attempt or attempt["deliveryStatus"]!="REQUESTED" or review["isOnHold"] or review["reviewStatus"] in {"COMPLETED","EXPIRED"} or attempt["targetAddressOrNumber"]!=cl["email"]:
                return {"suppressed":True}
        prior=c.execute("SELECT data FROM records WHERE kind='delivery' AND id=?",(id,)).fetchone()
        if prior:
            record=json.loads(prior["data"])
            if record["status"]=="SEND_REQUESTED":record["status"]="UNKNOWN";records.save(c,"delivery",record)
            return {"deliveryStatus":record["status"],"notice":"Existing ambiguous attempts are never blindly resent."}
        record={"id":id,"clientId":cl["id"],"status":"SEND_REQUESTED","version":1,"provider":"LOCAL_SMTP"}
        records.save(c,"delivery",record,client_id=cl["id"])
    message=EmailMessage();message["From"]="crm@synthetic.example";message["To"]=cl["email"];message["Subject"]="Scrooge CRM synthetic notification";message["Message-ID"]=f"<{id}@synthetic.example>"
    message.set_content("Synthetic local test only. Your CRM information changed or your Agent requested follow-up. No real bank transaction was performed.")
    state="ACCEPTED"
    try:
        with smtplib.SMTP(os.getenv("SMTP_HOST","127.0.0.1"),int(os.getenv("SMTP_PORT","1025")),timeout=5) as smtp:smtp.send_message(message)
    except Exception:state="UNKNOWN"
    with db.tx() as c:
        record.update(status=state);records.save(c,"delivery",record)
        if job["payload"].get("attemptId") and state=="ACCEPTED":features.execute_job(c,job)
    return {"deliveryStatus":state,"provider":"LOCAL_SMTP","notice":"SMTP acceptance is not client response."}


def execute(job):
    with db.tx() as c:
        prior=c.execute("SELECT result FROM execution_results WHERE id=?",(job["id"],)).fetchone()
        if prior:return json.loads(prior["result"])
    if job["kind"]=="IMPORT":
        manifest,data=imports.fetch_manifest(job)
        path=storage.ROOT/"raw"/job["id"];path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
        with db.tx() as c:
            check_claim(c,job)
            result=imports.process(c,job,manifest,data)
            c.execute("INSERT INTO execution_results(id,result) VALUES(?,?)",(job["id"],json.dumps(result)))
            return result
    if job["kind"]=="NOTIFICATION":return send_notification(job)
    if job["kind"]=="STAFF_RECOVERY":
        from . import staff_recovery
        return staff_recovery.deliver(job)
    if job["kind"]=="STAFF_SECURITY_NOTICE":
        from . import staff_recovery
        return staff_recovery.security_notice(job)
    if job["kind"]=="AI" and os.getenv("AI_PROVIDER", "DETERMINISTIC_LOCAL_FIXTURE")=="OLLAMA_LOCAL":
        from . import ai
        with db.tx() as c:
            check_claim(c,job)
            c.execute("UPDATE jobs SET lease_until=? WHERE id=? AND attempts=?",(int(time.time())+240,job["id"],job["attempts"]))
            cl=records.load(c,"client",job["client_id"])
            source=records.load(c,"source",job["payload"]["sourceId"])
            check_media_owner(c,{**job,"payload":{**job["payload"],"actorId":job["payload"]["ownerId"]}},cl)
            features.check_version(source,job["payload"]["sourceVersion"])
            features.check_version(cl,job["payload"]["clientVersion"])
            proposal = None
            if job["payload"].get("summaryProposalId"):
                proposal = records.load(c, "proposal", job["payload"]["summaryProposalId"])
                features.check_version(proposal, job["payload"]["proposalVersion"])
                if proposal["status"] not in {"DRAFT", "CLARIFICATION_REQUESTED"} or proposal.get("proposedSummary", "").strip():
                    raise ai.AIError("STALE_PROPOSAL", "The draft changed before summary processing.")
        prepared=ai.process(source,cl,proposal) if proposal else ai.process(source,cl)
        with db.tx() as c:
            check_claim(c,job)
            result=features.execute_job(c,job,ai_result=prepared)
            c.execute("INSERT INTO execution_results(id,result) VALUES(?,?)",(job["id"],json.dumps(result)))
            return result
    if job["kind"] in {"DOCUMENT","AUDIO"}:
        # No decoder/model execution inside a SQL transaction. Timeout is 600s;
        # media lease is 660s with result fencing, so another worker cannot claim
        # a still-running bounded attempt. A crash is reclaimed after that lease.
        with db.tx() as c:
            check_claim(c,job)
            c.execute("UPDATE jobs SET lease_until=? WHERE id=? AND attempts=?",(int(time.time())+660,job["id"],job["attempts"]))
            ev=records.load(c,"evidence",job["payload"]["evidenceId"])
            cl=records.load(c,"client",ev["clientId"])
            check_media_owner(c,job,cl)
            path=verified_original(c,ev["id"])
            evidence_version=ev["version"]
            source_version=records.load(c,"source",ev["id"])["version"] if job["kind"]=="AUDIO" else None
        prepared=media.process(job["kind"],path,ev["mimeType"])
        with db.tx() as c:
            check_claim(c,job)
            current=records.load(c,"evidence",ev["id"])
            cl=records.load(c,"client",current["clientId"])
            check_media_owner(c,job,cl)
            verified_original(c,ev["id"])
            if current["version"]!=evidence_version or prepared.get("sourceSha256")!=current["sha256"]:
                raise media.MediaError("STALE_MEDIA_SOURCE","Uploaded source changed during processing.")
            if job["kind"]=="DOCUMENT":result=features.execute_job(c,job,media_result=prepared)
            else:
                source=records.load(c,"source",ev["id"])
                if source["version"]!=source_version:raise media.MediaError("STALE_MEDIA_SOURCE","Audio source changed during processing.")
                source.update(prepared,transcriptionStatus="COMPLETED",sourceVersion=current["acceptedVersion"])
                records.save(c,"source",source,expected=source_version)
                result={"sourceId":source["id"],"provider":source["provider"],"model":source["model"]}
            c.execute("INSERT INTO execution_results(id,result) VALUES(?,?)",(job["id"],json.dumps(result)))
            return result
    with db.tx() as c:
        check_claim(c,job)
        if job["kind"]=="AUDIT":
            row=c.execute("SELECT data FROM audit_events WHERE id=?",(job["payload"]["eventId"],)).fetchone()
            if not row:raise ValueError("Audit source unavailable")
            path=storage.ROOT/"audit"/(job["payload"]["eventId"]+".json");path.parent.mkdir(parents=True,exist_ok=True)
            data=row["data"].encode()
            if path.exists() and path.read_bytes()!=data:raise ValueError("Audit sink digest conflict")
            path.write_bytes(data)
            return {"sha256":hashlib.sha256(data).hexdigest(),"sink":"LOCAL_FILESYSTEM_NOT_OBJECT_LOCK"}
        result=features.execute_job(c,job)
        c.execute("INSERT INTO execution_results(id,result) VALUES(?,?)",(job["id"],json.dumps(result)))
        return result


def verified_original(c,id):
    row=c.execute("SELECT * FROM uploads WHERE id=?",(id,)).fetchone()
    if not row or not row["accepted_path"]:raise ValueError("Original unbound")
    path=Path(row["accepted_path"])
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=row["digest"]:raise ValueError("Original digest mismatch")
    return path


def check_media_owner(c,job,client):
    if c.postgres:
        c.execute("SELECT id FROM records WHERE kind='client' AND id=? FOR UPDATE",(client["id"],)).fetchone()
        client=records.load(c,"client",client["id"])
    owner=records.load(c,"user",client["assignedAgentId"])
    if client["status"]=="DELETED" or owner["status"]!="ACTIVE" or owner["role"]!="AGENT" or client["assignedAgentId"]!=job["payload"]["actorId"]:
        raise media.MediaError("STALE_JOB_OWNER","Media job no longer matches the current active Agent.")


def check_claim(c,job):
    lock=" FOR UPDATE" if c.postgres else ""
    row=c.execute("SELECT status,attempts FROM jobs WHERE id=?"+lock,(job["id"],)).fetchone()
    if not row or row["status"]!="RUNNING" or row["attempts"]!=job["attempts"]:raise ValueError("Worker lease was replaced")


def tick():
    job=claim()
    if not job:return False
    worker_actor={"id":"local-worker","name":"Local worker","role":"SERVICE"}
    # Preserve SERVICE provenance for import/KYC/contact outcomes, including
    # repair after independent audit failure; no audit write inside domain work.
    context={"actor":worker_actor,"revisions":[]}
    context_token=records.request_context.set(context) if job["kind"] in {"IMPORT","KYC_REVIEW","NOTIFICATION"} else None
    if job["kind"]=="AI":
        time.sleep(float(os.getenv("FIXTURE_DELAY_SECONDS","1")))
    try:
        result=execute(job)
        with db.tx() as c:c.execute("UPDATE jobs SET status='COMPLETED',result=?,lease_until=NULL,error=NULL,updated_at=? WHERE id=? AND attempts=? AND status='RUNNING'",(json.dumps(result),records.now(),job["id"],job["attempts"]))
        if job["kind"]!="AUDIT":
            audit_job(job,worker_actor,"COMPLETED")
    except Exception as exc:
        with db.tx() as c:
            # Invalid media requires new input, not three expensive identical runs.
            transient_ai = isinstance(exc, ai.AIError) and exc.code in {"AI_TRANSPORT", "AI_TIMEOUT"}
            terminal=(isinstance(exc,(media.MediaError,ai.AIError)) and not transient_ai) or job["attempts"] >= (2 if transient_ai else 3)
            error=f"{exc.code}: {exc.message}" if isinstance(exc,(media.MediaError,ai.AIError)) else "Background processing failed; review source, state or provider."
            updated=c.execute("UPDATE jobs SET status=?,error=?,available_at=?,lease_until=NULL,updated_at=? WHERE id=? AND attempts=? AND status='RUNNING'",("FAILED" if terminal else "PENDING",error,int(time.time())+job["attempts"]*2,records.now(),job["id"],job["attempts"]))
            if updated.rowcount and terminal and job["kind"]=="AI":
                source=records.load(c,"source",job["payload"]["sourceId"])
                if source["version"]==job["payload"]["sourceVersion"] and source["aiStatus"]=="AI_REQUESTED":
                    source.update(aiStatus="FAILED",aiError=error)
                    records.save(c,"source",source,expected=source["version"])
            if updated.rowcount and terminal and job["kind"]=="AUDIO":
                source=records.load(c,"source",job["payload"]["evidenceId"]);source.update(transcriptionStatus="FAILED",transcriptionError=error);records.save(c,"source",source,expected=source["version"])
            if updated.rowcount and terminal and job["kind"]=="IMPORT":
                run=records.load(c,"import",job["payload"]["runId"]);run.update(status="FAILED",completedAt=records.now(),failureReason="Source validation/connection failed after bounded retries.");records.save(c,"import",run)
        if terminal and job["kind"]!="AUDIT":audit_job(job,worker_actor,"FAILED")
    finally:
        if context_token is not None:
            records.request_context.reset(context_token)
            capture_worker_revisions(context,job["kind"]+"_STATE_RETAINED")
    return True


def audit_job(job, actor, state):
    try:
        processing=None
        if job["kind"]=="IMPORT":
            with db.tx() as c:processing=records.load(c,"import",job["payload"]["runId"])
        safe_audit(actor,job["kind"]+"_"+state,"JOB",job["id"],
            outcome="FAILED" if state=="FAILED" else "SUCCESS",client_id=job["client_id"],
            event_id=f"{job['id']}:{state}",processing=processing)
    except Exception:
        logging.getLogger("crm.audit").error("Worker audit unavailable; saved job outcome preserved")


def safe_audit(*args,**kwargs):
    try:audit.capture(*args,**kwargs)
    except Exception:logging.getLogger("crm.audit").error("Worker audit unavailable; saved job outcome preserved")


def capture_worker_revisions(context, action):
    try:
        audit.capture_revisions(context["revisions"],action)
    except Exception:
        logging.getLogger("crm.audit").error("Worker revision audit unavailable; saved state and repair provenance preserved")


def sweep_scheduled(at=None):
    context={"actor":{"id":"local-worker","name":"Local worker","role":"SERVICE"},"revisions":[]}
    token=records.request_context.set(context)
    try:
        with db.tx() as c:
            from .auth_security import cleanup
            cleanup(c)
            result=features.sweep_due(c,at)
            imports.sweep_daily(c,at)
        return result
    finally:
        records.request_context.reset(token)
        capture_worker_revisions(context,"SCHEDULED_STATE_RETAINED")


def run():
    if os.getenv("APP_ENV","local")!="local" or os.getenv("AWS_LAMBDA_FUNCTION_NAME"):raise RuntimeError("Local worker cannot run in AWS")
    seed.initialize()
    last_sweep=0
    while True:
        if os.getenv("WORKER_LANE","general")=="general" and time.time()-last_sweep>=10:
            audit.reconcile()
            if hasattr(features,"sweep_due"):
                sweep_scheduled()
            last_sweep=time.time()
        if not tick():time.sleep(.5)


if __name__=="__main__":run()
