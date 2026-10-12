"""Synthetic independent source. Has no CRM database or file-store access."""
import hashlib
import json
import os
from datetime import date
from pathlib import Path
from fastapi import FastAPI,HTTPException
from fastapi.responses import Response
from fastapi import Request
import hmac
import time
import httpx

app=FastAPI(title="Independent synthetic banking source")
fixture=json.loads((Path(__file__).resolve().parents[1]/"fixtures"/("demo-source.json" if os.getenv("SEED_PROFILE")=="demo" else "source.json")).read_text())


def content(day):
    balances=[{**b,"snapshotTimestamp":str(day)+"T00:00:00+00:00"} for b in fixture["balances"]]
    return json.dumps({"schemaVersion":1,"exportDate":str(day),**fixture,"balances":balances},sort_keys=True).encode()


@app.get("/exports/{day}")
def manifest(day:date):
    data=content(day);version=str(day)
    base=os.getenv("SOURCE_PUBLIC_URL","http://127.0.0.1:8001")
    return {"schemaVersion":1,"version":version,"sizeBytes":len(data),"sha256":hashlib.sha256(data).hexdigest(),"downloadUrl":f"{base}/objects/{day}/{version}","provider":"SYNTHETIC_LOCAL_SOURCE"}


@app.get("/objects/{day}/{version}")
def download(day:date,version:str):
    if version!=str(day):raise HTTPException(404)
    return Response(content(day),media_type="application/json")


@app.post("/mock-whatsapp/send",status_code=201)
async def mock_send(request:Request):
    dispatch_key=os.getenv("LOCAL_MOCK_DISPATCH_KEY","")
    if len(dispatch_key)<32 or not hmac.compare_digest(request.headers.get("X-Mock-Send-Key",""),dispatch_key):
        raise HTTPException(403,"Mock sends require the trusted API dispatcher")
    data=bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data)>2*1024*1024:raise HTTPException(413,"Mock payload too large")
    data=bytes(data)
    secret=os.getenv("LOCAL_CHANNEL_SECRET","")
    if len(secret)<32:raise HTTPException(503,"Mock signing key is not configured")
    stamp=str(int(time.time()))
    signature=hmac.new(secret.encode(),stamp.encode()+b"."+data,hashlib.sha256).hexdigest()
    async with httpx.AsyncClient(timeout=10,follow_redirects=False) as http:
        result=await http.post(os.getenv("CRM_INGRESS_URL","http://api:8000")+"/api/v1/channels/mock-whatsapp",content=data,headers={"Content-Type":"application/json","X-Channel-Timestamp":stamp,"X-Channel-Signature":signature})
    return Response(result.content,status_code=result.status_code,media_type="application/json")
