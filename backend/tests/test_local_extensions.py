"""Local recovery, notification intents, pagination and grounded model checks."""
import hashlib
import json
import time
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient
from app import ai, auth, db, records, seed


@pytest.fixture
def api(tmp_path,monkeypatch):
    monkeypatch.setenv("DATABASE_URL","")
    monkeypatch.setenv("SQLITE_PATH",str(tmp_path/"extensions.db"))
    seed.initialize()
    from app.main import app
    with TestClient(app) as client:yield client


def login(api,role="ADMIN"):
    api.cookies.clear()
    email={"ADMIN":"marcus.lee@staff.scroogebank.internal","AGENT":"weiming.tan@staff.scroogebank.internal"}[role]
    response=api.post("/api/v1/auth/login",json={"email":email,"password":auth.LOCAL_PASSWORD,"totp":auth.totp()})
    assert response.status_code==200,response.text
    return {"X-CSRF-Token":api.cookies.get("csrf_token")}


def test_staff_recovery_single_use_mfa_and_session_revocation(api):
    csrf=login(api)
    response=api.post("/api/v1/users/usr-agent-01/password-recovery",headers=csrf)
    assert response.status_code==200
    with db.tx() as c:
        job=json.loads(c.execute("SELECT payload FROM jobs WHERE kind='STAFF_RECOVERY'").fetchone()["payload"])
        saved=c.execute("SELECT * FROM password_resets WHERE id=?",(job["resetId"],)).fetchone()
        assert saved["token_digest"]==hashlib.sha256(job["token"].encode()).hexdigest()
    body={"token":job["token"],"password":"NewLocalPassword301","totp":auth.totp()}
    assert api.post("/api/v1/auth/reset-password",json={**body,"totp":"INVALID"}).status_code==422
    assert api.post("/api/v1/auth/reset-password",json=body).status_code==200
    assert api.post("/api/v1/auth/reset-password",json=body).status_code==400
    with db.tx() as c:
        cred=c.execute("SELECT password_hash FROM credentials WHERE user_id='usr-agent-01'").fetchone()
        assert auth.verify_password(body["password"],cred["password_hash"])
        assert c.execute("SELECT COUNT(*) AS n FROM sessions WHERE user_id='usr-agent-01'").fetchone()["n"]==0


def test_agent_cannot_trigger_staff_recovery(api):
    csrf=login(api,"AGENT")
    assert api.post("/api/v1/users/usr-agent-02/password-recovery",headers=csrf).status_code==403


def test_password_recovery_otp_failures_are_throttled(api):
    csrf=login(api)
    assert api.post("/api/v1/users/usr-agent-01/password-recovery",headers=csrf).status_code==200
    with db.tx() as c:payload=json.loads(c.execute("SELECT payload FROM jobs WHERE kind='STAFF_RECOVERY'").fetchone()["payload"])
    wrong="000000" if auth.totp()!="000000" else "111111"
    body={"token":payload["token"],"password":"NewLocalPassword301","totp":wrong}
    for _ in range(5):assert api.post("/api/v1/auth/reset-password",json=body).status_code==400
    assert api.post("/api/v1/auth/reset-password",json={**body,"totp":auth.totp()}).status_code==429


def test_daily_import_is_trusted_configurable_and_duplicate_safe(api,monkeypatch):
    from app import imports
    from datetime import datetime
    from zoneinfo import ZoneInfo
    monkeypatch.setenv("DAILY_IMPORT_ENABLED","1")
    with db.tx() as c:
        receipt=imports.sweep_daily(c,datetime(2026,10,7,3,tzinfo=ZoneInfo("Asia/Singapore")))
        assert receipt and imports.sweep_daily(c,datetime(2026,10,7,4,tzinfo=ZoneInfo("Asia/Singapore"))) is None
        payload=json.loads(c.execute("SELECT payload FROM jobs WHERE kind='IMPORT'").fetchone()["payload"])
        assert payload["date"]=="2026-10-06"


def test_client_create_and_delete_queue_email_intent(api):
    csrf=login(api,"AGENT")
    profile={"firstName":"Synthetic","lastName":"Client","dateOfBirth":"1988-06-15","gender":"Male",
             "email":uuid4().hex+"@synthetic.example","phone":"+65111222333","address":"20 Synthetic Avenue",
             "city":"Singapore","state":"Central","country":"Singapore","postalCode":"018953"}
    created=api.post("/api/v1/clients",json=profile,headers=csrf)
    assert created.status_code==201,created.text
    value=created.json()
    assert api.request("DELETE","/api/v1/clients/"+value["id"],headers=csrf,json={"reason":"Synthetic test closure","expectedVersion":value["version"]}).status_code==200
    with db.tx() as c:
        purposes=[json.loads(x["payload"])["purpose"] for x in c.execute("SELECT payload FROM jobs WHERE kind='NOTIFICATION' AND client_id=?",(value["id"],)).fetchall()]
        assert purposes==["CLIENT_CREATED","CLIENT_DELETED"]


def test_failed_login_is_minimized_auth_audit(api):
    response=api.post("/api/v1/auth/login",json={"email":"unknown@synthetic.example","password":"wrong","totp":"000000"})
    assert response.status_code==401
    with db.tx() as c:
        event=json.loads(c.execute("SELECT data FROM audit_events WHERE actor_id='anonymous-auth'").fetchone()["data"])
        assert event["outcome"]=="DENIED"
        assert "unknown@" not in json.dumps(event)


def test_client_search_and_audit_cursor_filter_before_page(api):
    login(api)
    page=api.get("/api/v1/clients",params={"search":"Chua","pageSize":1}).json()
    assert page["total"]>=1 and all("Chua" in x["firstName"]+x["lastName"] for x in page["items"])
    with db.tx() as c:
        for n in range(3):
            event={"id":f"extension-audit-{n}","timestamp":f"2026-10-07T00:00:0{n}Z","action":"TEST_LOCAL","entityType":"USER"}
            c.execute("INSERT INTO audit_events(id,data,timestamp,actor_id,entity_id,outcome) VALUES(?,?,?,?,?,?)",(event["id"],json.dumps(event),event["timestamp"],"test","test","SUCCESS"))
    first=api.get("/api/v1/audit-events",params={"action":"TEST_LOCAL","limit":2}).json()
    second=api.get("/api/v1/audit-events",params={"action":"TEST_LOCAL","limit":2,"cursor":first["nextCursor"]}).json()
    assert first["total"]==3 and len(first["items"])==2 and len(second["items"])==1
    assert {x["id"] for x in first["items"]}.isdisjoint(x["id"] for x in second["items"])


def _searchable_client(api,csrf,email):
    profile={"firstName":"Zephyrine","lastName":"Quillfeather","dateOfBirth":"1988-06-15","gender":"Male",
             "email":uuid4().hex+"@synthetic.example","phone":"+65"+str(uuid4().int)[:9],"address":"20 Synthetic Avenue",
             "city":"Singapore","state":"Central","country":"Singapore","postalCode":"018953"}
    created=api.post("/api/v1/clients",json=profile,headers=csrf)
    assert created.status_code==201,created.text
    # Names and emails this odd cannot pass the form; the stored value is what LIKE must treat literally.
    with db.tx() as c:
        record=records.load(c,"client",created.json()["id"])
        record["email"]=email
        records.save(c,"client",record)
    return created.json()["id"]


def test_client_search_matches_fields_filters_and_literal_wildcards(api):
    csrf=login(api,"AGENT")
    plain=_searchable_client(api,csrf,"plain.person@synthetic.example")
    percent=_searchable_client(api,csrf,"per%cent@synthetic.example")
    under=_searchable_client(api,csrf,"under_score@synthetic.example")
    bang=_searchable_client(api,csrf,"bang!mark@synthetic.example")
    slash=_searchable_client(api,csrf,"back\\slash@synthetic.example")
    everyone={plain,percent,under,bang,slash}
    def found(term,**filters):
        response=api.get("/api/v1/clients",params={"search":term,"pageSize":100,**filters})
        assert response.status_code==200,response.text
        assert response.json()["total"]==len(response.json()["items"])
        return {item["id"] for item in response.json()["items"]}
    assert found("zephyrine")==everyone and found("QUILLFEATHER")==everyone
    assert found("illfea")==everyone  # partial, case-insensitive
    assert found("plain.person@synthetic.example")=={plain}
    assert found(plain)=={plain} and found(plain[3:9])=={plain}
    assert found("no-such-client-anywhere")==set()
    assert found("%")=={percent} and found("per%cent")=={percent} and found("per_cent")==set()
    assert found("_")=={under} and found("under_score")=={under} and found("under%score")==set()
    assert found("!")=={bang} and found("bang!mark")=={bang} and found("bang!!mark")==set()
    assert found("\\")=={slash} and found("back\\slash")=={slash} and found("back\\\\slash")==set()
    assert found("zephyrine",status="INACTIVE")==everyone and found("zephyrine",status="ACTIVE")==set()
    assert found("%",status="ACTIVE")==set()
    assert found("zephyrine",riskBand="LOW")==set()


def test_client_search_sql_has_no_backslash(api,monkeypatch):
    """The inventory test scans string literals only, so it cannot see this f-string."""
    login(api,"AGENT")
    seen=[]
    original=db.Connection.execute
    def capture(self,sql,parameters=()):
        seen.append(sql)
        return original(self,sql,parameters)
    monkeypatch.setattr(db.Connection,"execute",capture)
    assert api.get("/api/v1/clients",params={"search":"a\\b%c_d!e"}).status_code==200
    searches=[sql for sql in seen if "LIKE" in sql and "ESCAPE" in sql]
    assert searches and all("\\" not in sql and "ESCAPE '!'" in sql for sql in searches)


def test_duplicate_identity_is_field_specific_on_create_and_edit(api):
    csrf=login(api,"AGENT")
    def profile(email,phone):
        return {"firstName":"Synthetic","lastName":"Client","dateOfBirth":"1988-06-15","gender":"Male","email":email,"phone":phone,
                "address":"20 Synthetic Avenue","city":"Singapore","state":"Central","country":"Singapore","postalCode":"018953"}
    first=api.post("/api/v1/clients",json=profile("first.identity@synthetic.example","+65111222301"),headers=csrf).json()
    second=api.post("/api/v1/clients",json=profile("second.identity@synthetic.example","+65111222302"),headers=csrf).json()
    def refused(response,code):
        assert response.status_code==409,response.text
        assert response.json()["detail"]["code"]==code
        for hidden in (first["id"],second["id"],first["lastName"],"first.identity"):
            assert hidden not in response.text
    refused(api.post("/api/v1/clients",json=profile("third.identity@synthetic.example","+65111222301"),headers=csrf),"DUPLICATE_PHONE")
    refused(api.post("/api/v1/clients",json=profile("first.identity@synthetic.example","+65111222303"),headers=csrf),"DUPLICATE_EMAIL")
    edit=lambda **changes:api.patch("/api/v1/clients/"+second["id"],json={"expectedVersion":second["version"],**changes},headers=csrf)
    refused(edit(phone="+65111222301"),"DUPLICATE_PHONE")
    refused(edit(email="first.identity@synthetic.example"),"DUPLICATE_EMAIL")
    # The client's own values are not a conflict, and a refused edit changed nothing.
    same=edit(phone="+65111222302",city="Woodlands")
    assert same.status_code==200 and same.json()["city"]=="Woodlands" and same.json()["version"]==second["version"]+1


def test_age_and_account_opening_use_the_singapore_day(api,monkeypatch):
    from datetime import date
    from app import risk
    csrf=login(api,"AGENT")
    monkeypatch.setattr(risk,"project_today",lambda:date(2030,1,1))
    body={"firstName":"Synthetic","lastName":"Client","gender":"Male","email":uuid4().hex+"@synthetic.example","phone":"+65111222399",
          "address":"20 Synthetic Avenue","city":"Singapore","state":"Central","country":"Singapore","postalCode":"018953"}
    too_young=api.post("/api/v1/clients",json={**body,"dateOfBirth":"2012-01-02"},headers=csrf)
    assert too_young.status_code==422 and too_young.json()["detail"]["code"]=="INVALID_AGE"
    created=api.post("/api/v1/clients",json={**body,"dateOfBirth":"2012-01-01"},headers=csrf)
    assert created.status_code==201,created.text
    client=created.json()
    verified=api.post(f"/api/v1/clients/{client['id']}/verify",json={"reason":"Synthetic check","expectedVersion":client["version"]},headers=csrf)
    assert verified.status_code==200,verified.text
    account=api.post(f"/api/v1/clients/{client['id']}/accounts",json={"accountType":"CHECKING","currency":"SGD","branch":"Synthetic","initialDepositDecimal":"0"},headers=csrf)
    assert account.status_code==201,account.text
    assert account.json()["openingDate"]=="2030-01-01"


def test_local_ai_masks_profile_rejects_invented_quotes_and_dates():
    masked=ai.minimize("Alice Smith alice@test.example needs a call Friday. Please call on 2026-10-15.",{"firstName":"Alice","lastName":"Smith","email":"alice@test.example"})
    assert "Alice" not in masked and "alice@test.example" not in masked and "2026-10-15" in masked
    facts=ai.Extraction(facts=[ai.Fact(category="REQUEST",quote="needs a call Friday."),ai.Fact(category="REQUEST",quote="Please call on 2026-10-15.")])
    result=ai.assemble(facts,masked,"synthetic-model-test")
    assert not result["proposedFollowUpTasks"]
    assert any(item["suggestedDueDate"] == "2026-10-15" for item in result["proposedUndatedTasks"])
    assert result["summaryStatus"] == "UNAVAILABLE" and not result["proposedSummary"]
    assert any(issue["kind"] == "TASK_GUIDANCE" for issue in result["reviewIssues"])
    with pytest.raises(ValueError):ai.assemble(ai.Extraction(facts=[ai.Fact(category="REQUEST",quote="Invented promise")]),masked,"test")
