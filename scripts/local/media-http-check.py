"""Real local HTTP registration/upload -> durable worker -> private OCR/speech.

Requires the running Docker stack and generated backend/fixtures/media samples.
Adds synthetic evidence to one owned client; never approves or changes profile.
"""
import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import struct
import time
import httpx

ROOT=Path(__file__).resolve().parents[2]


def totp():
    digest=hmac.new(base64.b32decode("JBSWY3DPEHPK3PXP"),struct.pack(">Q",int(time.time())//30),hashlib.sha1).digest()
    offset=digest[-1]&15
    return f"{(struct.unpack('>I',digest[offset:offset+4])[0]&0x7fffffff)%1000000:06d}"


def main():
    with httpx.Client(base_url="http://localhost:8000",timeout=10) as client:
        for attempt in range(2):
            login=client.post("/api/v1/auth/login",json={"email":os.getenv("MEDIA_CHECK_EMAIL","sarah.jenkins@staff.scroogebank.internal"),"password":"LocalOnly!301","totp":totp()})
            if login.status_code==200:break
            if attempt==0:time.sleep(31-time.time()%30)
        assert login.status_code==200,login.text
        headers={"X-CSRF-Token":client.cookies["csrf_token"]}
        clients=client.get("/api/v1/clients").json()["items"]
        target=next(row for row in clients if row["status"]!="DELETED")
        client_id=target["id"]
        before=client.get(f"/api/v1/clients/{client_id}").json()
        receipts=[]
        for name,mime,kind in [("document.png","image/png","DOCUMENT"),("synthetic.webm","audio/webm","AUDIO")]:
            raw=(ROOT/"backend"/"fixtures"/"media"/name).read_bytes()
            path=f"/api/v1/clients/{client_id}/"+("evidence-uploads" if kind=="DOCUMENT" else "audio-uploads")
            body={"fileName":name,"mimeType":mime,"fileSizeBytes":len(raw)}
            if kind=="DOCUMENT":body["documentType"]="PASSPORT"
            registered=client.post(path,json=body,headers=headers)
            assert registered.status_code==202,registered.text
            registration=registered.json()
            upload=client.put(registration["directUploadUrl"],content=raw,headers={**headers,"Content-Type":mime})
            assert upload.status_code==200,upload.text
            job_path=f"/api/v1/clients/{client_id}/"+("document-jobs/" if kind=="DOCUMENT" else "interaction-jobs/")+registration["jobId"]
            started=time.monotonic()
            deadline=started+180
            while time.monotonic()<deadline:
                response=client.get(job_path);assert response.status_code==200,response.text
                result=response.json()
                if result["status"] in {"COMPLETED","FAILED"}:break
                time.sleep(.5)
            assert result["status"]=="COMPLETED",result
            if kind=="DOCUMENT":
                assert result["provider"]=="TESSERACT_LOCAL"
                assert "Synthetic" in result["rawText"]
                assert result["sourceSha256"]==hashlib.sha256(raw).hexdigest()
                assert result["extractions"] and all(not value["fixtureOnly"] for value in result["extractions"])
                output={"rawText":result["rawText"],"candidateCount":len(result["extractions"])}
            else:
                source=client.get(f"/api/v1/clients/{client_id}/interaction-sources/{registration['evidenceId']}").json()
                assert source["transcriptionStatus"]=="COMPLETED",source
                assert source["provider"]=="FASTER_WHISPER_LOCAL" and "meeting" in source["transcribedText"].lower()
                assert source["sourceSha256"]==hashlib.sha256(raw).hexdigest()
                assert source["transcriptSegments"]
                output={"actualTranscript":source["transcribedText"],"segmentCount":len(source["transcriptSegments"])}
            original=client.get(f"/api/v1/evidence/{registration['evidenceId']}/original")
            assert original.status_code==200 and original.content==raw
            receipts.append({"kind":kind,"mime":mime,"jobId":registration["jobId"],"evidenceId":registration["evidenceId"],"provider":result["provider"],"elapsedSeconds":round(time.monotonic()-started,2),**output})
        after=client.get(f"/api/v1/clients/{client_id}").json()
        assert before["version"]==after["version"],"Media changed authoritative profile automatically"
    receipt={"passed":True,"syntheticOnly":True,"awsCalls":False,"clientId":client_id,"profileVersionUnchanged":True,"scope":"Actual HTTP MFA/registered uploads/private originals/PostgreSQL durable media workers/OCR/audio completion", "checks":receipts}
    (ROOT/"docs"/"archive"/"receipts"/"Local-Media-HTTP-Receipt.json").write_text(json.dumps(receipt,indent=2))
    print(json.dumps(receipt,indent=2))


if __name__=="__main__":main()
