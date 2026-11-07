import json
import logging
import os
import sqlite3
import uuid
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from . import runtime

# Fails closed before any adapter is selected: local-only, or cloud-only (app/runtime.py).
runtime.assert_runtime("core")

from . import auth,auth_security,audit,client_ip,core,db,imports,jobs,records,seed,storage


@asynccontextmanager
async def lifespan(app):
    # Local DDL + fixture credentials only. Cloud schema comes from backend/migrations.
    if not runtime.is_cloud():seed.initialize()
    yield


app=FastAPI(title="Scrooge CRM — local integration",version="0.1.0",lifespan=lifespan)
from .auth_transport import AuthBodyLimit
app.add_middleware(AuthBodyLimit)
app.include_router(auth.router);app.include_router(core.router);app.include_router(imports.router);app.include_router(storage.router)
from . import features,channel_demo
app.include_router(features.router)
app.include_router(channel_demo.router)
from . import cloud_security
app.include_router(cloud_security.router)


@app.exception_handler(HTTPException)
async def http_error(request,exc):
    detail=exc.detail if isinstance(exc.detail,dict) else {"code":"REQUEST_FAILED","message":str(exc.detail)}
    return JSONResponse({"detail":detail},status_code=exc.status_code,headers=exc.headers)


@app.exception_handler(RequestValidationError)
async def validation_error(request,exc):
    # Do not echo raw invalid PII/request input into response logs.
    fields=[".".join(str(x) for x in e["loc"][1:]) for e in exc.errors()]
    return JSONResponse({"detail":{"code":"VALIDATION_ERROR","message":"Check required fields and allowed values.","fields":fields}},status_code=422)


@app.exception_handler(sqlite3.IntegrityError)
async def duplicate_error(request,exc):
    field = getattr(exc, "identity_field", None)
    if field not in {"email", "phone"}:
        constraint = getattr(getattr(exc, "diag", None), "constraint_name", None)
        field = {"client_identities_email_key": "email", "client_identities_phone_key": "phone"}.get(constraint)
        if isinstance(exc, sqlite3.IntegrityError):
            field = {"UNIQUE constraint failed: client_identities.email": "email",
                     "UNIQUE constraint failed: client_identities.phone": "phone"}.get(str(exc))
    if field in {"email", "phone"}:
        return JSONResponse({"detail":{"code":f"DUPLICATE_{field.upper()}",
            "message":f"A retained client already uses this {field}.","fields":[field]}},status_code=409)
    return JSONResponse({"detail":{"code":"DUPLICATE_IDENTITY","message":"A retained record already uses this identity."}},status_code=409)

try:
    import psycopg
    app.add_exception_handler(psycopg.errors.UniqueViolation,duplicate_error)
except ImportError:pass

# Cloud (Data API) errors. Importing the adapter performs no AWS call; unused locally.
from .aws.data_api import CommitOutcomeUnknown,DataAPIError,DuplicateKey
app.add_exception_handler(DuplicateKey,duplicate_error)


@app.exception_handler(CommitOutcomeUnknown)
async def outcome_unknown(request,exc):
    # Never retried here: the commit may have succeeded. The browser checks before retrying.
    return JSONResponse({"detail":{"code":"OUTCOME_UNKNOWN","message":"The result is uncertain. Refresh and check before retrying."}},status_code=503,headers={"Retry-After":"5"})


@app.exception_handler(DataAPIError)
async def data_api_error(request,exc):
    if exc.code=="DatabaseResumingException":
        return JSONResponse({"detail":{"code":"DATABASE_RESUMING","message":"The database is starting. Retry shortly."}},status_code=503,headers={"Retry-After":"5"})
    logging.getLogger("crm").error("Data API failure [%s] sqlstate=%s",exc.code,exc.sqlstate or "none")
    return JSONResponse({"detail":{"code":"INTERNAL_ERROR","message":"The operation could not complete."}},status_code=500)


@app.middleware("http")
async def request_boundary(request:Request,call_next):
    context={"actor":None,"revisions":[],"noop":False,"ip":client_ip.resolve(request)}
    context_token=records.request_context.set(context)
    origin=request.headers.get("Origin")
    allowed=set(os.getenv("AUTH_ALLOWED_ORIGINS","http://localhost:3000,http://127.0.0.1:3000,http://localhost:8000,http://127.0.0.1:8000").split(","))
    if request.method not in {"GET","HEAD","OPTIONS"} and origin and origin not in allowed:
        records.request_context.reset(context_token)
        return JSONResponse({"detail":{"code":"ORIGIN_DENIED","message":"Request origin is not permitted."}},status_code=403)
    cloud=runtime.is_cloud()
    if cloud:
        from . import auth_cloud
        if auth_cloud.managed_by_identity_provider(request.url.path):
            records.request_context.reset(context_token)
            return JSONResponse({"detail":{"code":"MANAGED_BY_IDENTITY_PROVIDER","message":"Sign-in, password and authenticator changes use the staff sign-in page."}},status_code=404)
        from .db_dataapi import request_calls
        calls=[0];calls_token=request_calls.set(calls)
    request_id=str(uuid.uuid4())
    try:
        if (request.url.path.startswith("/api/v1/auth/") or request.url.path.endswith("/password-recovery")) and request.method not in {"GET","HEAD","OPTIONS"} and not request.url.path.endswith("/activity"):
            size=request.headers.get("Content-Length", "0")
            if not size.isdigit() or int(size)>4096:
                raise HTTPException(413, detail={"code":"AUTH_INPUT_LIMIT","message":"Authentication input is too large."})
            if not cloud:await run_in_threadpool(auth_security.auth_ingress, request)
        response=await call_next(request)
    except HTTPException as exc:
        response=await http_error(request,exc)
    except Exception:
        logging.getLogger("crm").error("Request failed [%s]; sensitive body/URL omitted",request_id)
        response=JSONResponse({"detail":{"code":"INTERNAL_ERROR","message":"The operation could not complete.","requestId":request_id}},status_code=500)
    response.headers.update({"X-Request-ID":request_id,"Cache-Control":"no-store","X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer"})
    actor=getattr(request.state,"actor",None)
    if not actor and request.url.path.startswith("/api/v1/auth/"):
        actor={"id":"anonymous-auth","name":"Unauthenticated request","role":"SERVICE"}
    if actor and request.url.path.startswith("/api/v1") and request.url.path not in {"/api/v1/auth/session","/api/v1/auth/activity","/api/v1/auth/login/challenge"} and not context["noop"]:
        path=request.url.path.split("/")
        client_id=path[4] if len(path)>4 and path[3]=="clients" else getattr(request.state,"audit_client_id",None)
        entity_id=getattr(request.state,"audit_entity_id",client_id or (path[4] if len(path)>4 else actor["id"]))
        action=getattr(request.state,"audit_action",request.method+"_"+path[3].replace("-","_").upper())
        if path[3]=="auth":
            auth_actions={"login":"LOGIN_COMPLETE","login/start":"LOGIN_START","login/verify":"LOGIN_VERIFY","login/cancel":"LOGIN_CANCEL","login/setup":"MFA_ENROLLMENT_START","reauthenticate":"AUTH_REVERIFY","mfa/setup":"MFA_REPLACEMENT_START","mfa/confirm":"MFA_REPLACEMENT_CONFIRM","recovery-codes":"RECOVERY_CODES_REPLACE","forgot-password":"PASSWORD_RECOVERY_REQUEST","reset-password":"PASSWORD_RECOVERY_COMPLETE","change-password":"PASSWORD_CHANGE","logout":"LOGOUT","sessions":"SESSION_LIST","sessions/revoke-others":"SESSIONS_REVOKE_OTHERS"}
            route="/".join(path[4:])
            action=auth_actions.get(route,"SESSION_REVOKE" if request.method=="DELETE" and route.startswith("sessions/") else "AUTH_REQUEST")
            cloud_actions={"cloud/change-password":"PASSWORD_CHANGE","cloud/mfa/setup":"MFA_REPLACEMENT_START","cloud/mfa/confirm":"MFA_REPLACEMENT_CONFIRM"}
            action=cloud_actions.get(route,"MFA_REPLACEMENT_DISCARD" if route.startswith("cloud/mfa/setup/") else action)
            entity_id=actor["id"]
        entity=getattr(request.state,"audit_entity_type",("CLIENT" if client_id else "USER" if path[3] in {"users","auth"} else "OPERATION"))
        outcome="SUCCESS" if response.status_code<400 else "DENIED" if response.status_code in {401,403} else "CONFLICT" if response.status_code==409 else "FAILED"
        try:
            if outcome=="SUCCESS" and context["revisions"]:
                await run_in_threadpool(audit.dispatch_revisions,context["revisions"],action,request_id,context["ip"])
            else:
                if path[3]=="auth":
                    await run_in_threadpool(audit.capture,actor,action,entity,entity_id,outcome,client_id,correlation_id=request_id)
                else:
                    await run_in_threadpool(audit.capture,actor,action,entity,entity_id,outcome,client_id)
        except Exception:
            logging.getLogger("crm.audit").error("Audit dispatch unavailable; committed business outcome preserved")
    records.request_context.reset(context_token)
    if cloud:
        route=request.scope.get("route")
        logging.getLogger("crm.metrics").info(json.dumps({"dataApiCalls":calls[0],"path":getattr(route,"path","unmatched"),"status":response.status_code,"requestId":request_id}))
        request_calls.reset(calls_token)
    return response


@app.get("/health")
def health():
    with db.tx() as c:c.execute("SELECT 1 AS ok").fetchone()
    if runtime.is_cloud():
        return {"status":"ok","environment":"aws","database":"aurora-data-api","awsReady":True,
                "enabledJobKinds":sorted(k for k in os.getenv("ENABLED_JOB_KINDS","").split(",") if k)}
    return {"status":"ok","environment":"local","database":"postgresql" if os.getenv("DATABASE_URL","").startswith("postgres") else "sqlite","providers":{"ocr":"TESSERACT_LOCAL","audio":"FASTER_WHISPER_LOCAL","ai":os.getenv("AI_PROVIDER","EXTRACTIVE_LOCAL_FIXTURE")},"awsReady":False}


@app.get("/api/v1/audit-events")
def audit_events(startDate:str|None=None,endDate:str|None=None,actor:str|None=None,action:str|None=None,outcome:str|None=None,entityType:str|None=None,cursor:str|None=None,limit:int=Query(25,ge=1,le=100),staff=Depends(auth.current_user)):
    if staff["role"] not in {"ROOT","ADMIN"}:core.fail(403,"FORBIDDEN_ROLE","Protected audit access is restricted to administrators.")
    with db.tx() as c:
        where,args="1=1",[]
        if staff["role"]=="ADMIN":
            # Root outranks Operations Admin: hide what root did and what was done to a root account.
            role="data::jsonb->>'role'" if c.postgres else "json_extract(data,'$.role')"
            roots=[r["id"] for r in c.execute(f"SELECT id FROM records WHERE kind='user' AND {role}='ROOT'").fetchall()]
            if roots:
                marks=",".join("?"*len(roots))
                where+=f" AND actor_id NOT IN ({marks}) AND COALESCE(entity_id,'') NOT IN ({marks})";args+=roots*2
        if startDate:where+=" AND timestamp>=?";args.append(startDate)
        if endDate:where+=" AND timestamp<=?";args.append(endDate+"T23:59:59Z")
        if actor:where+=" AND actor_id=?";args.append(actor)
        if outcome:where+=" AND outcome=?";args.append(outcome)
        for key,value in (("action",action),("entityType",entityType)):
            if value:
                expr=f"data::jsonb->>'{key}'" if c.postgres else f"json_extract(data,'$.{key}')"
                where+=f" AND {expr}=?";args.append(value)
        try:offset=int(cursor or "0")
        except ValueError:core.fail(422,"INVALID_CURSOR","Invalid audit cursor.")
        if offset<0:core.fail(422,"INVALID_CURSOR","Invalid audit cursor.")
        import json
        total=c.execute("SELECT COUNT(*) AS total FROM audit_events WHERE "+where,args).fetchone()["total"]
        items=[json.loads(r["data"]) for r in c.execute("SELECT data FROM audit_events WHERE "+where+" ORDER BY timestamp DESC,id DESC LIMIT ? OFFSET ?",(*args,limit,offset)).fetchall()]
    return {"items":items,"total":total,"page":offset//limit+1,"pageSize":limit,"hasMore":offset+limit<total,"nextCursor":str(offset+limit) if offset+limit<total else None}


@app.get("/api/v1/operations/jobs")
def operation_jobs(actor=Depends(auth.current_user)):
    if actor["role"] not in {"ROOT","ADMIN"}:core.fail(403,"FORBIDDEN_ROLE","Operations view is restricted.")
    with db.tx() as c:
        return [{"jobId":r["id"],"kind":r["kind"],"status":r["status"],"attempts":r["attempts"],"error":r["error"]} for r in c.execute("SELECT id,kind,status,attempts,error FROM jobs ORDER BY created_at DESC LIMIT 100").fetchall()]
