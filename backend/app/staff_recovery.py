"""Local staff recovery through Mailpit; replace with Cognito during migration."""
import hashlib
import json
import os
import secrets
import smtplib
import time
import uuid
from email.message import EmailMessage
from . import db, jobs, records


def request(c, target, state=None, quota_checked=False):
    from . import auth_security
    if state is None:
        raise ValueError("Recovery issuance requires the account lock")
    if not quota_checked:
        wait=auth_security.quota(state,"recovery_issued",3,3600,int(time.time()))
        if wait:raise auth_security.throttle(wait,"RECOVERY_THROTTLED")
    token = secrets.token_urlsafe(32)
    reset_id = str(uuid.uuid4())
    c.execute("UPDATE password_resets SET used_at=? WHERE user_id=? AND used_at IS NULL", (int(time.time()), target["id"]))
    c.execute("INSERT INTO password_resets(id,user_id,token_digest,expires_at,created_at) VALUES(?,?,?,?,?)",
              (reset_id, target["id"], hashlib.sha256(token.encode()).hexdigest(), int(time.time())+900, records.now()))
    # The private job contains a short-lived delivery capability, never an audit field.
    jobs.enqueue(c, "STAFF_RECOVERY", None, {"resetId": reset_id, "userId": target["id"], "token": token})
    return {"notice": "A single-use password recovery link has been queued. It expires in 15 minutes; your authenticator is still required."}


def deliver(job):
    with db.tx() as c:
        payload = job["payload"]
        target = records.load(c, "user", payload["userId"])
        reset = c.execute("SELECT * FROM password_resets WHERE id=?", (payload["resetId"],)).fetchone()
        if target["status"] != "ACTIVE" or not reset or reset["used_at"] or reset["expires_at"] <= int(time.time()):
            return {"suppressed": True}
        prior = c.execute("SELECT data FROM records WHERE kind='delivery' AND id=?", (job["id"],)).fetchone()
        if prior:
            return {"deliveryStatus": json.loads(prior["data"])["status"], "notice": "Ambiguous delivery is not resent."}
        receipt = {"id": job["id"], "status": "UNKNOWN", "version": 1, "provider": "LOCAL_SMTP"}
        records.save(c, "delivery", receipt)
    message = EmailMessage()
    message["From"] = "crm@synthetic.example"
    message["To"] = target["email"]
    message["Subject"] = "Scrooge CRM local staff password recovery"
    message["Message-ID"] = f"<{job['id']}@synthetic.example>"
    message.set_content("Synthetic local development only. This link does not reset MFA.\n\n"
                        + os.getenv("STAFF_APP_ORIGIN","http://localhost:3000").rstrip("/") + "/#reset-password/" + payload["token"] + "\n\nExpires in 15 minutes.")
    with smtplib.SMTP(os.getenv("SMTP_HOST", "127.0.0.1"), int(os.getenv("SMTP_PORT", "1025")), timeout=5) as smtp:
        smtp.send_message(message)
    with db.tx() as c:
        receipt["status"] = "ACCEPTED"
        records.save(c, "delivery", receipt)
        # Remove plaintext capability after accepted delivery; the hashed reset remains.
        c.execute("UPDATE jobs SET payload=? WHERE id=?", (json.dumps({k:v for k,v in payload.items() if k != "token"}), job["id"]))
    return {"deliveryStatus": "ACCEPTED", "provider": "LOCAL_SMTP"}


def security_notice(job):
    """Local synthetic notice, no credential or recovery capability in payload."""
    with db.tx() as c:
        target=records.load(c,"user",job["payload"]["userId"])
        if target["status"]!="ACTIVE":return {"suppressed":True}
        if c.execute("SELECT id FROM records WHERE kind='delivery' AND id=?",(job["id"],)).fetchone():
            return {"deliveryStatus":"UNKNOWN","notice":"Existing delivery is not blindly resent."}
        receipt={"id":job["id"],"status":"UNKNOWN","version":1,"provider":"LOCAL_SMTP"}
        records.save(c,"delivery",receipt)
    message=EmailMessage()
    message["From"]="crm@synthetic.example";message["To"]=target["email"]
    message["Subject"]="Scrooge CRM staff security change"
    message["Message-ID"]=f"<{job['id']}@synthetic.example>"
    message.set_content("Synthetic local environment: a staff security setting changed. If this was not you, contact your authorized administrator. Never share authenticator or recovery codes.")
    with smtplib.SMTP(os.getenv("SMTP_HOST","127.0.0.1"),int(os.getenv("SMTP_PORT","1025")),timeout=5) as smtp:smtp.send_message(message)
    with db.tx() as c:
        receipt["status"]="ACCEPTED";records.save(c,"delivery",receipt)
    return {"deliveryStatus":"ACCEPTED","provider":"LOCAL_SMTP"}
