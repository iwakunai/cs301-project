import hashlib
import json
import logging
import re
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Literal
from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel, ConfigDict, Field
from . import auth_security, db, jobs, records, risk, runtime
from .auth import current_user, recent_user, password_hash, LOCAL_PASSWORD, LOCAL_TOTP, account as auth_account, revoke as revoke_auth
from .errors import fail

router = APIRouter(prefix="/api/v1", tags=["Core"])


def authorize_client(c, actor, client_id, write=False, money=False):
    if write and c.postgres:
        c.execute("SELECT id FROM records WHERE kind='client' AND id=? FOR UPDATE", (client_id,)).fetchone()
    client = records.load(c, "client", client_id)
    if actor["role"] == "ROOT" or (actor["role"] == "ADMIN" and (write or money)):
        fail(403, "FORBIDDEN_ROLE", "Your role cannot perform this client operation.")
    if actor["role"] == "AGENT" and client["assignedAgentId"] != actor["id"]:
        fail(403, "FORBIDDEN_OWNERSHIP", "This client is not assigned to you.")
    if write and client["status"] == "DELETED":
        fail(409, "CLIENT_DELETED", "A deleted client cannot be changed.")
    return client


def version(record, expected):
    if record.get("version", record.get("reviewVersion")) != expected:
        fail(409, "VERSION_CONFLICT", "This record changed. Refresh and review your input.")


def staff_target(actor, target):
    permitted = "ADMIN" if actor["role"] == "ROOT" else "AGENT" if actor["role"] == "ADMIN" else None
    if target["role"] != permitted:
        fail(403, "FORBIDDEN_ROLE", "Root manages Administrators; Administrators manage Agents.")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class UserCreate(Strict):
    name: str = Field(min_length=2, max_length=100)
    email: str = Field(pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$", max_length=254)
    role: Literal["ADMIN", "AGENT"]


class UserPatch(Strict):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    expectedVersion: int = Field(ge=1)


class Departure(Strict):
    reassignToUserId: str | None = None
    reason: str = Field(min_length=5, max_length=500)
    expectedVersion: int = Field(ge=1)


class ClientCreate(Strict):
    firstName: str = Field(min_length=2, max_length=50)
    lastName: str = Field(min_length=2, max_length=50)
    dateOfBirth: date
    gender: Literal["Male", "Female", "Non-binary", "Prefer not to say"]
    email: str = Field(pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$", max_length=254)
    phone: str = Field(pattern=r"^\+?[0-9]{10,15}$")
    address: str = Field(min_length=5, max_length=100)
    city: str = Field(min_length=2, max_length=50)
    state: str = Field(min_length=2, max_length=50)
    country: str = Field(min_length=2, max_length=50)
    postalCode: str = Field(min_length=4, max_length=10)


class ClientPatch(Strict):
    expectedVersion: int = Field(ge=1)
    firstName: str | None = Field(default=None,min_length=2,max_length=50)
    lastName: str | None = Field(default=None,min_length=2,max_length=50)
    dateOfBirth: date | None = None
    gender: Literal["Male", "Female", "Non-binary", "Prefer not to say"] | None = None
    email: str | None = Field(default=None,pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$",max_length=254)
    phone: str | None = Field(default=None,pattern=r"^\+?[0-9]{10,15}$")
    address: str | None = Field(default=None,min_length=5,max_length=100)
    city: str | None = Field(default=None,min_length=2,max_length=50)
    state: str | None = Field(default=None,min_length=2,max_length=50)
    country: str | None = Field(default=None,min_length=2,max_length=50)
    postalCode: str | None = Field(default=None,min_length=4,max_length=10)


class ReasonVersion(Strict):
    reason: str | None = Field(default=None,min_length=5,max_length=1000)
    notes: str | None = Field(default=None,min_length=5,max_length=1000)
    expectedVersion: int = Field(ge=1)


def validated_profile(data):
    candidate = ClientCreate.model_validate(data)
    today, born = risk.project_today(), candidate.dateOfBirth
    age = today.year-born.year-((today.month,today.day)<(born.month,born.day))
    if not 18 <= age <= 100:
        fail(422, "INVALID_AGE", "Client must be between 18 and 100 years old.")
    if not all(re.fullmatch(r"[A-Za-z\s]+", n) for n in (candidate.firstName,candidate.lastName)):
        fail(422,"INVALID_NAME","Names must contain letters and spaces for this course prototype.")
    if candidate.country.lower() == "singapore" and not re.fullmatch(r"\d{6}", candidate.postalCode):
        fail(422,"INVALID_POSTAL_CODE","Singapore postal codes contain six digits.")
    result=candidate.model_dump(mode="json")
    result["phone"]="+"+result["phone"].lstrip("+")
    result["email"]=result["email"].lower()
    return result


def page(items, page=1, size=20):
    start=(page-1)*size
    return {"items":items[start:start+size],"total":len(items),"page":page,"pageSize":size,"hasMore":start+size<len(items)}


@router.post("/session-events")
def session_event(actor=Depends(current_user)):
    return {"acknowledged":True}


@router.get("/users")
def users(role: str | None = None, actor=Depends(current_user)):
    if actor["role"] == "AGENT": fail(403,"FORBIDDEN_ROLE","Staff management is restricted.")
    with db.tx() as c:
        permitted = {"ROOT","ADMIN"} if actor["role"]=="ROOT" else {"AGENT"}
        staff = [u for u in records.list_records(c,"user") if u["role"] in permitted and (not role or u["role"]==role)]
        if actor["role"] == "ADMIN":
            status = "data::jsonb->>'status'" if c.postgres else "json_extract(data,'$.status')"
            counts = {r["owner_id"]: r["n"] for r in c.execute(
                f"SELECT owner_id, COUNT(*) AS n FROM records WHERE kind='client' AND COALESCE({status},'')<>'DELETED' GROUP BY owner_id").fetchall()}
            staff = [{**u, "assignedClientCount": counts.get(u["id"], 0)} for u in staff]
        if runtime.is_cloud() and staff:
            seen = last_sign_ins(c, [u["id"] for u in staff])
            staff = [{**u, "lastLoginAt": seen.get(u["id"], u.get("lastLoginAt", "Never"))} for u in staff]
        return staff


def last_sign_ins(c, ids):
    """Latest successful Cognito sign-in per staff id, from the durable LOGIN_COMPLETE audit rows.

    cloud_sessions is pruned about a day after sign-in and a user-record write would bump its version,
    so the audit trail is the only authoritative source that does neither.
    """
    action = "data::jsonb->>'action'" if c.postgres else "json_extract(data,'$.action')"
    marks = ",".join("?" * len(ids))
    rows = c.execute(f"SELECT actor_id, MAX(timestamp) AS last FROM audit_events WHERE {action}=? AND outcome='SUCCESS' AND actor_id IN ({marks}) GROUP BY actor_id",
                     ("LOGIN_COMPLETE", *ids)).fetchall()
    return {r["actor_id"]: r["last"] for r in rows}


def email_in_use(c, email):
    # ponytail: full staff scan; replace with an indexed email lookup if staff grows past demo scale.
    return any(u.get("email","").lower()==email for u in records.list_records(c,"user"))


def provision_cloud(data, actor):
    """Cognito user first (it emails the temporary password), then SQL user + mapping."""
    from . import auth_cloud
    from .aws.cognito_admin import StaffIdentityError
    email=data.email.lower()
    from .assessment import ACCOUNTS
    import os
    identity_provider = "assessment" if email in ACCOUNTS and os.getenv("ASSESSMENT_USER_POOL_ID") else "staff"
    if identity_provider == "assessment" and data.role != ACCOUNTS[email][1]:
        fail(422,"INVALID_ASSESSMENT_ROLE","Use the configured role for this assessment account.")
    with db.tx() as c:
        if email_in_use(c,email):fail(409,"DUPLICATE_EMAIL","A staff account already uses that email.")
    def unmapped(sub):
        with db.tx() as c:return not c.execute("SELECT user_id FROM staff_identities WHERE sub=?",(sub,)).fetchone()
    try:
        sub=(auth_cloud.staff_admin("assessment").assessment_identity(email) if identity_provider == "assessment"
             else auth_cloud.staff_admin().create(email,data.name,reuse_unmapped=unmapped))
    except StaffIdentityError as exc:
        if exc.code=="UsernameExistsException":fail(409,"DUPLICATE_EMAIL","A staff account already uses that email.")
        logging.getLogger("crm.auth").error("Staff identity provisioning failed [%s]",exc.code)
        fail(503,"IDENTITY_PROVIDER_UNAVAILABLE","Staff sign-in could not be created. Try again shortly.")
    with db.tx() as c:
        if email_in_use(c,email):fail(409,"DUPLICATE_EMAIL","A staff account already uses that email.")
        user={**data.model_dump(),"id":str(uuid.uuid4()),"email":email,"version":1,"status":"ACTIVE","lastLoginAt":"Never","createdAt":records.now(),"updatedAt":records.now(),"assignedClientCount":0}
        if identity_provider == "assessment":
            user["identityProvider"] = "assessment"
        records.save(c,"user",user)
        c.execute("INSERT INTO staff_identities(sub,user_id,created_at) VALUES(?,?,?)",(sub,user["id"],int(time.time())))
    return user


@router.post("/users",status_code=201)
def provision(data: UserCreate, actor=Depends(recent_user)):
    staff_target(actor,data.model_dump())
    if runtime.is_cloud():return provision_cloud(data,actor)
    with db.tx() as c:
        if c.execute("SELECT user_id FROM credentials WHERE email=?",(data.email.lower(),)).fetchone():
            fail(409,"DUPLICATE_EMAIL","A staff account already uses that email.")
        user={**data.model_dump(),"id":str(uuid.uuid4()),"email":data.email.lower(),"version":1,"status":"ACTIVE","lastLoginAt":"Never","createdAt":records.now(),"updatedAt":records.now(),"assignedClientCount":0}
        records.save(c,"user",user)
        c.execute("INSERT INTO credentials(user_id,email,password_hash,totp_secret,mfa_enrolled) VALUES(?,?,?,?,0)",(user["id"],user["email"],password_hash(LOCAL_PASSWORD),""))
    return user


@router.patch("/users/{id}")
def update_user(id: str,data: UserPatch,actor=Depends(recent_user)):
    with db.tx() as c:
        user=records.load(c,"user",id);staff_target(actor,user);version(user,data.expectedVersion)
        user.update(data.model_dump(exclude_none=True,exclude={"expectedVersion"}));user["updatedAt"]=records.now()
        return records.save(c,"user",user,expected=data.expectedVersion)


@router.post("/users/{id}/disable")
def departure(id: str,data: Departure,actor=Depends(recent_user)):
    cloud,sub=runtime.is_cloud(),None
    with db.tx() as c:
        if cloud:
            # Every cloud request rechecks SQL status, so this row lock is the boundary.
            c.execute("SELECT id FROM records WHERE kind='user' AND id=? FOR UPDATE",(id,)).fetchone()
        else:
            from .auth import user_email
            email=user_email(c,id)
            # Same serialization boundary as sign-in/reset. Lock before user/client
            # writes so authentication cannot commit after departure's revocation.
            auth_security.lock_state(c,auth_security.account_key(email))
            c.execute("SELECT user_id FROM credentials WHERE user_id=?"+(" FOR UPDATE" if c.postgres else ""),(id,)).fetchone()
        user=records.load(c,"user",id);staff_target(actor,user);version(user,data.expectedVersion)
        clients=[cl for cl in records.list_records(c,"client") if cl["assignedAgentId"]==id and cl["status"]!="DELETED"]
        if clients:
            if not data.reassignToUserId or data.reassignToUserId==id:
                fail(422,"REASSIGN_REQUIRED","Select a different active Agent before departure.")
            target=records.load(c,"user",data.reassignToUserId)
            if target["role"]!="AGENT" or target["status"]!="ACTIVE": fail(422,"INVALID_TARGET","Select an active Agent.")
            for cl in clients:
                cl.update(assignedAgentId=target["id"],assignedAgentName=target["name"],updatedAt=records.now())
                records.save(c,"client",cl,owner_id=target["id"],expected=cl["version"])
        user.update(status="DISABLED",updatedAt=records.now(),assignedClientCount=0)
        records.save(c,"user",user,expected=data.expectedVersion)
        if cloud:
            from . import auth_cloud
            auth_cloud.revoke_user_sessions(c,id)
            sub=auth_cloud.subject_for(c,id)
        else:
            c.execute("UPDATE credentials SET security_version=security_version+1 WHERE user_id=?",(id,))
            revoke_auth(c,id)
    if sub:
        # After commit: SQL DISABLED already blocks every request; LIFECYCLE_REPAIR retries this.
        from . import auth_cloud
        from .aws.cognito_admin import StaffIdentityError
        try:
            from .assessment import provider_for
            admin = auth_cloud.staff_admin() if provider_for(user) == "staff" else auth_cloud.staff_admin(provider_for(user))
            admin.disable(sub)
        except StaffIdentityError as exc:logging.getLogger("crm.auth").error("Staff identity disable deferred to repair [%s]",exc.code)
    return {"success":True,"reassignedCount":len(clients)}


@router.post("/users/{id}/password-recovery")
def password_recovery(id: str,actor=Depends(recent_user)):
    from . import staff_recovery
    with db.tx() as c:
        target=records.load(c,"user",id);staff_target(actor,target)
        with auth_account(c,target["email"]) as (state,cred,target):
            if target["status"]!="ACTIVE":fail(409,"STAFF_DISABLED","Recovery is unavailable for disabled staff.")
            return staff_recovery.request(c,target,state=state)


SEARCH_FIELDS = ("id", "firstName", "lastName", "email")


def search_filter(field, search):
    """Literal, case-insensitive substring match. '!' is the LIKE escape, not a backslash:
    the search returned a database error on the Data API with ESCAPE '\\' (cause inferred)."""
    term = "%" + search.lower().replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"
    clause = " OR ".join(f"LOWER({field(key)}) LIKE ? ESCAPE '!'" for key in SEARCH_FIELDS)
    return f"({clause})", [term] * len(SEARCH_FIELDS)


@router.get("/clients")
def clients(search: str="",status: str|None=None,riskBand: str|None=None,page: int=Query(1,ge=1),pageSize: int=Query(20,ge=1,le=100),actor=Depends(current_user)):
    if actor["role"]=="ROOT": fail(403,"FORBIDDEN_ROLE","Root has no client portfolio.")
    with db.tx() as c:
        where,args="kind='client'",[]
        if actor["role"]=="AGENT":where+=" AND owner_id=?";args.append(actor["id"])
        def field(key):return f"data::jsonb->>'{key}'" if c.postgres else f"json_extract(data,'$.{key}')"
        for key,value in (("status",status),("riskBand",riskBand)):
            if value:where+=f" AND {field(key)}=?";args.append(value)
        if search:
            clause,terms=search_filter(field,search)
            where+=" AND "+clause;args.extend(terms)
        if riskBand:
            # ponytail: evaluate scoped matching profiles before paging; a persisted
            # risk projection/index replaces this scan if directory load demands it.
            rows = [json.loads(r["data"]) for r in c.execute("SELECT data FROM records WHERE "+where+" ORDER BY id", args).fetchall()]
            related = related_records(c, [row["id"] for row in rows])
            matching = [client_view(c, row, actor, related) for row in rows]
            confirmed = [row for row in matching if row["riskConfirmed"]]
            return {"items":confirmed[(page-1)*pageSize:page*pageSize],"total":len(confirmed),
                "page":page,"pageSize":pageSize,"hasMore":page*pageSize<len(confirmed)}
        total=c.execute("SELECT COUNT(*) AS total FROM records WHERE "+where,args).fetchone()["total"]
        found=[json.loads(r["data"]) for r in c.execute("SELECT data FROM records WHERE "+where+" ORDER BY id LIMIT ? OFFSET ?",(*args,pageSize,(page-1)*pageSize)).fetchall()]
        related = related_records(c, [row["id"] for row in found])
        return {"items":[client_view(c, row, actor, related) for row in found],"total":total,"page":page,"pageSize":pageSize,"hasMore":page*pageSize<total}


# Stored ownership, reviewed evidence and future internal fields must never become
# public just because they were added to a client record. Financial facts are
# available through the separately authorized onboarding/KYC feature endpoints.
CLIENT_PROFILE_FIELDS = frozenset(ClientCreate.model_fields) | {
    "id", "version", "assignedAgentName", "status", "verificationStatus",
    "riskBand", "createdAt", "updatedAt",
}
CLIENT_FIELDS_BY_ROLE = {"AGENT": CLIENT_PROFILE_FIELDS, "ADMIN": CLIENT_PROFILE_FIELDS}
TRANSACTION_VIEW_FIELDS = frozenset({
    "referenceId", "type", "status", "description", "bookingDate", "valueDate",
    "amountDecimal", "currency", "amountFormatted",
})


def related_records(conn, ids):
    """KYC and onboarding records for many clients, a bounded number of ids per statement."""
    found = {}
    for start in range(0, len(ids), 100):
        chunk = list(ids[start:start + 100])
        marks = ",".join("?" * len(chunk))
        for r in conn.execute(f"SELECT kind,id,data FROM records WHERE kind IN ('kyc','onboarding') AND id IN ({marks})", chunk).fetchall():
            found[(r["kind"], r["id"])] = json.loads(r["data"])
    return found


def client_view(conn, row, actor, related=None):
    """Project an authorized profile; a default band is not a risk decision.

    Lists pass `related` (from related_records) so each client does not cost two more reads."""
    fields = CLIENT_FIELDS_BY_ROLE.get(actor["role"])
    if fields is None:
        fail(403, "FORBIDDEN_ROLE", "Your role has no client portfolio.")
    from . import risk as risk_rules
    if related is None:
        related = related_records(conn, [row["id"]])
    review = related.get(("kyc", row["id"]), {})
    risk = review.get("riskAssessment", {})
    evidence = related.get(("onboarding", row["id"]), {})
    current = risk_rules.evaluate(row, review.get("riskInputs"), evidence) if risk.get("isConfirmedByStaff") else None
    confirmed = bool(current and not current["isProvisional"]
        and current["inputFingerprint"] == risk.get("inputFingerprint"))
    return {**{key: value for key, value in row.items() if key in fields},
        "riskConfirmed": confirmed, "riskStatus": "CONFIRMED" if confirmed else "AWAITING_REVIEW"}


@router.get("/clients/{id}")
def client(id: str,actor=Depends(current_user)):
    with db.tx() as c:return client_view(c, authorize_client(c,actor,id), actor)


def require_free_identity(c,profile,own_id=None):
    """A field-specific refusal that names no other client. The UNIQUE constraint still decides a race."""
    used=c.execute("SELECT id FROM client_identities WHERE email=?",(profile["email"],)).fetchone()
    if used and used["id"]!=own_id:fail(409,"DUPLICATE_EMAIL","A retained client already uses this email.")
    used=c.execute("SELECT id FROM client_identities WHERE phone=?",(profile["phone"],)).fetchone()
    if used and used["id"]!=own_id:fail(409,"DUPLICATE_PHONE","A retained client already uses this mobile number.")


@router.post("/clients",status_code=201)
def create_client(data: ClientCreate,idempotency_key: str|None=Header(None),actor=Depends(current_user)):
    if actor["role"]!="AGENT":fail(403,"FORBIDDEN_ROLE","Only Agents create clients.")
    fields=validated_profile(data.model_dump(mode="json"));fingerprint=hashlib.sha256(json.dumps(fields,sort_keys=True).encode()).hexdigest()
    with db.tx() as c:
        key=f"{actor['id']}:client:{idempotency_key}" if idempotency_key else None
        existing=c.execute("SELECT * FROM idempotency WHERE id=?",(key,)).fetchone() if key else None
        if existing:
            if existing["fingerprint"]!=fingerprint:fail(409,"IDEMPOTENCY_CONFLICT","This key was used for different input.")
            response=json.loads(existing["response"]);authorize_client(c,actor,response["id"],write=True)
            return client_view(c, response, actor)
        require_free_identity(c,fields)
        result={**fields,"id":str(uuid.uuid4()),"version":1,"assignedAgentId":actor["id"],"assignedAgentName":actor["name"],"status":"INACTIVE","verificationStatus":"UNVERIFIED","riskBand":"MEDIUM","createdAt":records.now(),"updatedAt":records.now()}
        records.save(c,"client",result)
        jobs.enqueue(c,"NOTIFICATION",result["id"],{"purpose":"CLIENT_CREATED","version":result["version"],"actorId":actor["id"]})
        if key:c.execute("INSERT INTO idempotency(id,fingerprint,response) VALUES(?,?,?)",(key,fingerprint,json.dumps(result)))
        return client_view(c, result, actor)


@router.patch("/clients/{id}")
def update_client(id: str,data: ClientPatch,actor=Depends(current_user)):
    with db.tx() as c:
        result=authorize_client(c,actor,id,write=True);version(result,data.expectedVersion)
        changes=data.model_dump(mode="json",exclude_unset=True,exclude={"expectedVersion"})
        if all(result.get(k)==v for k,v in changes.items()):
            context=records.request_context.get()
            if context is not None:context["noop"]=True
            return client_view(c, result, actor)
        profile={k:v for k,v in result.items() if k in ClientCreate.model_fields};profile.update(changes)
        result.update(validated_profile(profile));result["updatedAt"]=records.now()
        require_free_identity(c,result,own_id=id)
        records.save(c,"client",result,expected=data.expectedVersion)
        jobs.enqueue(c,"NOTIFICATION",id,{"purpose":"CLIENT_UPDATED","version":result["version"],"actorId":actor["id"]})
        return client_view(c, result, actor)


@router.post("/clients/{id}/verify")
def verify(id: str,data: ReasonVersion,actor=Depends(current_user)):
    if not(data.reason or data.notes):fail(422,"REASON_REQUIRED","Record the verification evidence/reason.")
    with db.tx() as c:
        result=authorize_client(c,actor,id,write=True);version(result,data.expectedVersion)
        result.update(verificationStatus="VERIFIED",status="ACTIVE",updatedAt=records.now())
        records.save(c,"client",result,expected=data.expectedVersion)
        jobs.enqueue(c,"NOTIFICATION",id,{"purpose":"CLIENT_VERIFIED","version":result["version"],"actorId":actor["id"]})
        return client_view(c, result, actor)


@router.delete("/clients/{id}")
def delete_client(id: str,data: ReasonVersion,actor=Depends(current_user)):
    if not data.reason:fail(422,"REASON_REQUIRED","Deletion reason is required.")
    with db.tx() as c:
        result=authorize_client(c,actor,id,write=True);version(result,data.expectedVersion)
        if any(a["status"]!="CLOSED" for a in records.list_records(c,"account",id)):
            fail(422,"OPEN_ACCOUNTS","Close all client accounts before soft deletion.")
        result.update(status="DELETED",updatedAt=records.now());records.save(c,"client",result,expected=data.expectedVersion)
        jobs.enqueue(c,"NOTIFICATION",id,{"purpose":"CLIENT_DELETED","version":result["version"],"actorId":actor["id"]})
    return {"success":True}


class AccountCreate(Strict):
    accountType: Literal["CHECKING","HIGH_YIELD_SAVINGS","BUSINESS_OPERATING","MULTI_CURRENCY"]
    currency: Literal["SGD","USD","EUR","GBP"]
    branch: str = Field(min_length=2,max_length=100)
    initialDepositDecimal: str = Field(pattern=r"^\d{1,12}(\.\d{1,2})?$")


@router.post("/clients/{id}/accounts",status_code=201)
def create_account(id: str,data: AccountCreate,actor=Depends(current_user)):
    with db.tx() as c:
        cl=authorize_client(c,actor,id,write=True,money=True)
        if cl["verificationStatus"]!="VERIFIED":fail(422,"VERIFY_FIRST","Manually verify this client before creating an account.")
        result={**data.model_dump(),"id":str(uuid.uuid4()),"clientId":id,"version":1,"accountNumber":"SYN-"+secrets_number(),"status":"ACTIVE","balanceDecimal":"0.00","balanceFormatted":f"0.00 {data.currency}","openingDate":risk.project_today().isoformat(),"snapshotTimestamp":records.now(),"isStaleSnapshot":True}
        records.save(c,"account",result)
        jobs.enqueue(c,"NOTIFICATION",id,{"purpose":"ACCOUNT_CREATED","version":cl["version"],"actorId":actor["id"]})
    return result


def secrets_number():return str(uuid.uuid4().int)[:12]


@router.get("/clients/{id}/accounts")
def accounts(id: str,actor=Depends(current_user)):
    with db.tx() as c:authorize_client(c,actor,id,money=True);return records.list_records(c,"account",id)


@router.get("/accounts/{id}")
def account(id: str,actor=Depends(current_user)):
    with db.tx() as c:
        a=records.load(c,"account",id);authorize_client(c,actor,a["clientId"],money=True);return a


@router.post("/accounts/{id}/close")
def close_account(id: str,data: ReasonVersion,actor=Depends(current_user)):
    if not data.reason:fail(422,"REASON_REQUIRED","Closing reason is required.")
    with db.tx() as c:
        a=records.load(c,"account",id);cl=authorize_client(c,actor,a["clientId"],write=True,money=True);version(a,data.expectedVersion)
        timestamp=datetime.fromisoformat(a["snapshotTimestamp"].replace("Z","+00:00"))
        if a.get("isStaleSnapshot",True) or datetime.now(timezone.utc)-timestamp>timedelta(hours=24):
            fail(422,"STALE_BALANCE","A fresh authoritative import is required before closing.")
        if Decimal(a["balanceDecimal"])!=0:fail(422,"NONZERO_BALANCE","The authoritative balance must be exactly zero.")
        if any(t["accountId"]==id and t["status"]=="PENDING" for t in records.list_records(c,"transaction",a["clientId"])):
            fail(422,"PENDING_TRANSACTIONS","Pending transactions prevent closing.")
        a["status"]="CLOSED";records.save(c,"account",a,expected=data.expectedVersion)
        jobs.enqueue(c,"NOTIFICATION",a["clientId"],{"purpose":"ACCOUNT_CLOSED","version":cl["version"],"actorId":actor["id"]})
    return {"success":True,"message":"Account soft-closed; history retained."}


@router.get("/accounts/{id}/transactions")
def transactions(id: str,type: str|None=None,status: str|None=None,limit: int=Query(20,ge=1,le=100),cursor: str|None=None,actor=Depends(current_user)):
    with db.tx() as c:
        a=records.load(c,"account",id);authorize_client(c,actor,a["clientId"],money=True)
        items=[t for t in records.list_records(c,"transaction",a["clientId"]) if t["accountId"]==id and (not type or t["type"]==type) and (not status or t["status"]==status)]
        try:offset=int(cursor or "0")
        except ValueError:fail(422,"INVALID_CURSOR","Invalid cursor.")
        result=page(items,offset//limit+1,limit)
        result["items"]=[{key: value for key, value in row.items() if key in TRANSACTION_VIEW_FIELDS} for row in result["items"]]
        result["nextCursor"]=str(offset+limit) if result["hasMore"] else None
        return result


@router.get("/jobs/{id}")
def get_job(id: str,actor=Depends(current_user)):
    with db.tx() as c:
        job=jobs.get(c,id)
        if job["client_id"]:authorize_client(c,actor,job["client_id"],money=True)
        elif actor["role"]=="AGENT":fail(403,"FORBIDDEN_ROLE","Operational job access is restricted.")
        return jobs.public(job)
