"""Independent HTTP source integration with exact manifest/hash validation."""
import hashlib
import json
import os
import uuid
import re
from datetime import date, datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from decimal import Decimal
from pathlib import Path
import httpx
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel,ConfigDict,Field,ValidationError
from typing import Literal
from . import db,jobs,records
from .auth import current_user
from .core import page
from .errors import fail

router=APIRouter(prefix="/api/v1",tags=["Imports"])


class ImportRequest(BaseModel):
    model_config=ConfigDict(extra="forbid")
    date: date


class TransactionRow(BaseModel):
    # Source id/formatted strings are ignored; authoritative fields are explicit.
    accountId:str=Field(min_length=1,max_length=100)
    clientId:str=Field(min_length=1,max_length=100)
    currency:Literal["SGD","USD","EUR","GBP"]
    amountDecimal:str=Field(pattern=r"^\d{1,12}(\.\d{1,2})?$")
    type:Literal["CREDIT","DEBIT","FEE","INTEREST","DIVIDEND","TAX"]
    status:Literal["POSTED","PENDING","REVERSED"]
    bookingDate:date
    valueDate:date
    referenceId:str=Field(min_length=1,max_length=200)
    description:str=Field(max_length=500)


@router.post("/import-runs",status_code=202)
def start_import(body:ImportRequest,actor=Depends(current_user)):
    if actor["role"] not in {"ADMIN","ROOT"}:fail(403,"FORBIDDEN_ROLE","Only operational staff start imports.")
    with db.tx() as c:
        run={"id":str(uuid.uuid4()),"sourceFilename":f"transactions-{body.date}.json","status":"PENDING","startedAt":records.now(),"progressPercent":0,"acceptedCount":0,"rejectedCount":0,"totalRecordsProcessed":0,"version":1}
        records.save(c,"import",run)
        result=jobs.enqueue(c,"IMPORT",None,{"runId":run["id"],"date":str(body.date),"actorId":actor["id"]})
    return {**result,"runId":run["id"]}


@router.get("/import-runs")
def runs(limit:int=Query(20,ge=1,le=100),cursor:str|None=None,actor=Depends(current_user)):
    with db.tx() as c:
        # Operational metadata only. Agent sees no global customer/source details.
        items=records.list_records(c,"import")
        if actor["role"]=="AGENT":
            items=[{**r,"acceptedCount":0,"rejectedCount":0,"totalRecordsProcessed":0,"rejectionDetails":[],"projectionNotice":"Operational status; no cross-owner row detail."} for r in items]
        try:offset=int(cursor or "0")
        except ValueError:fail(422,"INVALID_CURSOR","Invalid import cursor.")
        if offset<0:fail(422,"INVALID_CURSOR","Invalid import cursor.")
        ordered=sorted(items,key=lambda r:(r["startedAt"],r["id"]),reverse=True)
        result={"items":ordered[offset:offset+limit],"total":len(ordered),"page":offset//limit+1,"pageSize":limit,"hasMore":offset+limit<len(ordered)}
        result["nextCursor"]=str(offset+limit) if result["hasMore"] else None
        return result


def sweep_daily(c, as_of=None):
    """Trusted local scheduler, one daily export; browser cannot select this mode."""
    if os.getenv("DAILY_IMPORT_ENABLED","0")!="1":return None
    clock=as_of or datetime.now(ZoneInfo("Asia/Singapore"))
    hour=int(os.getenv("DAILY_IMPORT_HOUR_SINGAPORE","2"))
    if not 0<=hour<=23:raise ValueError("Invalid local import schedule hour")
    completed_day=clock.date()-timedelta(days=1 if clock.hour>=hour else 2)
    key="daily-import:"+completed_day.isoformat()
    if c.execute("SELECT id FROM idempotency WHERE id=?",(key,)).fetchone():return None
    run={"id":str(uuid.uuid4()),"sourceFilename":f"transactions-{completed_day}.json","status":"PENDING","startedAt":records.now(),"progressPercent":0,"acceptedCount":0,"rejectedCount":0,"totalRecordsProcessed":0,"version":1,"trigger":"LOCAL_DAILY_SCHEDULE"}
    records.save(c,"import",run)
    receipt=jobs.enqueue(c,"IMPORT",None,{"runId":run["id"],"date":str(completed_day),"actorId":"local-scheduler"})
    c.execute("INSERT INTO idempotency(id,fingerprint,response) VALUES(?,?,?)",(key,key,json.dumps(receipt)))
    return receipt


@router.get("/import-runs/{id}")
def run(id:str,actor=Depends(current_user)):
    with db.tx() as c:r=records.load(c,"import",id)
    if actor["role"]=="AGENT":r={**r,"rejectionDetails":[],"acceptedCount":0,"rejectedCount":0,"totalRecordsProcessed":0}
    return r


def fetch_manifest(job):
    url=os.getenv("SOURCE_URL","http://127.0.0.1:8001")
    day=job["payload"]["date"]
    with httpx.Client(timeout=10,follow_redirects=False) as http:
        manifest=http.get(f"{url}/exports/{day}");manifest.raise_for_status();m=manifest.json()
        if m.get("schemaVersion")!=1 or not 0<m.get("sizeBytes",0)<=10*1024*1024:raise ValueError("Unsupported manifest")
        # Never follow a source-controlled arbitrary URL/redirect into an intranet.
        expected=f"{url}/objects/{day}/{m['version']}"
        if m.get("downloadUrl")!=expected:raise ValueError("Untrusted download URL")
        response=http.get(expected);response.raise_for_status();data=response.content
    if len(data)!=m["sizeBytes"] or hashlib.sha256(data).hexdigest()!=m["sha256"]:raise ValueError("Source size/hash mismatch")
    return m,data


def process(conn,job,manifest,data):
    run=records.load(conn,"import",job["payload"]["runId"])
    document=json.loads(data)
    if document.get("schemaVersion")!=1 or document.get("exportDate")!=job["payload"]["date"] or manifest["version"]!=document["exportDate"]:
        raise ValueError("Export identity/schema mismatch")
    accepted,rejected=0,[]
    rows=document.get("transactions",[])
    if len(rows)>1000:raise ValueError("Local batch bound 1,000 records exceeded")
    for index,row in enumerate(rows):
        try:
            row=TransactionRow.model_validate(row).model_dump(mode="json")
            account=records.load(conn,"account",row["accountId"])
            if row["clientId"]!=account["clientId"] or row["currency"]!=account["currency"]:raise ValueError("Account/client/currency mismatch")
            amount=Decimal(row["amountDecimal"])
            if not amount.is_finite() or amount<0 or row["type"] not in {"CREDIT","DEBIT","FEE","INTEREST","DIVIDEND","TAX"}:raise ValueError("Invalid transaction")
            id=row["referenceId"]
            existing=conn.execute("SELECT data FROM records WHERE kind='transaction' AND id=?",(id,)).fetchone()
            if existing:
                previous=json.loads(existing["data"])
                if any(previous.get(k)!=v for k,v in row.items()):raise ValueError("Conflicting repeated source reference")
            if not existing:
                record={**row,"id":id,"snapshotTimestamp":records.now(),"amountFormatted":f"{amount:,.2f} {row['currency']}"}
                records.save(conn,"transaction",record,client_id=row["clientId"])
            accepted+=1
        except Exception:
            rejected.append({"recordRef":str(index+1),"reason":"Invalid/unavailable account or transaction row"})
    for balance in document.get("balances",[]):
        account=records.load(conn,"account",balance["accountId"])
        if balance.get("clientId")!=account["clientId"] or balance.get("currency")!=account["currency"]:
            raise ValueError("Balance owner/currency mismatch")
        if not re.fullmatch(r"-?\d{1,12}(\.\d{1,2})?",balance["balanceDecimal"]):raise ValueError("Invalid balance precision")
        amount=Decimal(balance["balanceDecimal"])
        if not amount.is_finite():raise ValueError("Invalid balance")
        snapshot=datetime.fromisoformat(balance["snapshotTimestamp"].replace("Z","+00:00"))
        if snapshot.tzinfo is None or snapshot.date().isoformat()!=document["exportDate"] or snapshot>datetime.now(timezone.utc):raise ValueError("Invalid source snapshot timestamp")
        prior=account.get("balanceSourceVersion","")
        source=manifest["version"]
        if not prior or source>prior:
            account.update(balanceDecimal=str(amount),balanceFormatted=f"{amount:,.2f} {account['currency']}",snapshotTimestamp=snapshot.isoformat(),isStaleSnapshot=False,balanceSourceVersion=source)
            records.save(conn,"account",account,expected=account["version"])
    run.update(status="PARTIAL" if rejected else "COMPLETED",progressPercent=100,acceptedCount=accepted,rejectedCount=len(rejected),totalRecordsProcessed=len(rows),rejectionDetails=rejected,completedAt=records.now(),sourceSha256=manifest["sha256"],sourceVersion=manifest["version"])
    records.save(conn,"import",run,expected=run["version"])
    return {"runId":run["id"]}
