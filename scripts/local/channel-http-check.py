"""Scoped real local MIME/mock-channel attachments + replay/security check."""
import base64
import json
import time
from pathlib import Path
from uuid import uuid4
import httpx
from importlib.util import spec_from_file_location,module_from_spec

ROOT=Path(__file__).resolve().parents[2]
spec=spec_from_file_location("media_http",ROOT/"scripts"/"media-http-check.py")
auth=module_from_spec(spec);spec.loader.exec_module(auth)


def main():
    checks=[]
    # The independent mock provider must not be a public signing oracle.
    response=httpx.post("http://localhost:8001/mock-whatsapp/send",json={"clientId":"invalid","sender":"+6581234567","messageId":"unsigned-test","text":"Synthetic unsigned request"},timeout=10)
    assert response.status_code in {401,403},response.text
    checks.append("Unsigned mock-provider send denied")
    with httpx.Client(base_url="http://localhost:8000",timeout=10) as client:
        for attempt in range(2):
            login=client.post("/api/v1/auth/login",json={"email":"sarah.jenkins@staff.scroogebank.internal","password":"LocalOnly!301","totp":auth.totp()})
            if login.status_code==200:break
            if attempt==0:time.sleep(31-time.time()%30)
        assert login.status_code==200,login.text
        headers={"X-CSRF-Token":client.cookies["csrf_token"]}
        target=next(row for row in client.get("/api/v1/clients").json()["items"] if row["status"]!="DELETED")
        client_id=target["id"]
        raw=(ROOT/"backend"/"fixtures"/"media"/"document.png").read_bytes()
        attachment={"fileName":"synthetic-channel.png","mimeType":"image/png","documentType":"PASSPORT","dataBase64":base64.b64encode(raw).decode()}
        source_receipts=[]
        for channel in ["EMAIL","WHATSAPP_MESSAGE"]:
            message={"channel":channel,"title":"Synthetic channel replay check","text":"Please review the synthetic attached identity evidence.","messageId":"check-"+uuid4().hex,"attachments":[attachment]}
            path=f"/api/v1/clients/{client_id}/channel-demo"
            first=client.post(path,headers=headers,json=message);assert first.status_code==201,first.text
            replay=client.post(path,headers=headers,json=message);assert replay.status_code==201,replay.text
            source=first.json();repeated=replay.json()
            assert source["id"]==repeated["id"] and source["attachmentIds"]==repeated["attachmentIds"]
            assert len(source["attachmentIds"])==1
            original=client.get("/api/v1/evidence/"+source["attachmentIds"][0]+"/original")
            assert original.status_code==200 and original.content==raw
            message["text"]="Conflicting synthetic replay"
            conflict=client.post(path,headers=headers,json=message)
            assert conflict.status_code==409,conflict.text
            source_receipts.append({"channel":channel,"sourceId":source["id"],"evidenceId":source["attachmentIds"][0],"duplicatePreservedOriginal":True,"conflictingReplayStatus":409})
        wrong_owner=next(row for row in json.loads((ROOT/"backend"/"fixtures"/"seed.json").read_text())["INITIAL_CLIENTS"] if row["assignedAgentId"]=="usr-agent-01")
        response=client.post(f"/api/v1/clients/{wrong_owner['id']}/channel-demo",headers=headers,json={"channel":"EMAIL","title":"Denied synthetic request","text":"Cannot ingest for a different owner"})
        assert response.status_code==403,response.text
        checks.append("Cross-owner channel-demo denied")
    receipt={"passed":True,"syntheticOnly":True,"awsCalls":False,"scope":"Actual HTTP local MIME/signed mock WhatsApp attachments + duplicate/conflict/security controls","checks":checks,"sources":source_receipts}
    (ROOT/"docs"/"archive"/"receipts"/"Local-Channel-HTTP-Receipt.json").write_text(json.dumps(receipt,indent=2))
    print(json.dumps(receipt,indent=2))


if __name__=="__main__":main()
