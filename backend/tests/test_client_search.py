"""Directory semantics and the SQL binding hazard observed in Aurora's error log.

The Data API harness executes on SQLite, not Aurora. The live binding check is
in tests/live and requires the existing separate-database operator opt-in.
"""
from types import SimpleNamespace

import pytest

from test_cloud_runtime import CLIENT_BODY, cloud, create_client  # noqa: F401
from test_security import security_api, login  # noqa: F401


@pytest.fixture(params=["local", "data-api"])
def portfolio(request):
    remote = request.getfixturevalue("cloud") if request.param == "data-api" else None
    http = remote.http if remote else request.getfixturevalue("security_api")
    sessions = {}

    def headers(who="agentA"):
        if remote:
            return remote.headers(who)
        if who not in sessions:
            role = {"admin": "ADMIN", "root": "ROOT"}.get(who, "AGENT")
            csrf = login(http, role, second=who == "agentB")
            sessions[who] = (dict(http.cookies), csrf)
        cookies, csrf = sessions[who]
        http.cookies.clear()
        http.cookies.update(cookies)
        return csrf

    clients = []
    for index, (last, email, owner) in enumerate([
        ("Alpha", "alpha@searchfixture.test", "agentA"),
        ("Beta", "probe%_!\\tag@searchfixture.test", "agentA"),
        ("Foreign", "foreign@searchfixture.test", "agentB"),
    ]):
        response = http.post("/api/v1/clients", headers=headers(owner), json={**CLIENT_BODY,
            "firstName": "Searchfixture", "lastName": last, "email": email, "phone": f"+659001010{index}"})
        assert response.status_code == 201, response.text
        clients.append(response.json())
    return SimpleNamespace(http=http, headers=headers, clients=clients)


def test_search_matches_literal_substrings_without_broadening_ownership(portfolio):
    first, special, foreign = portfolio.clients
    headers = portfolio.headers()
    for query, expected in [
        ("Searchfixture", {first["id"], special["id"]}),
        ("ALPHA", {first["id"]}), ("alp", {first["id"]}),
        (first["id"], {first["id"]}), ("ALPHA@SEARCHFIXTURE.TEST", {first["id"]}),
        ("no-such-searchfixture", set()), (foreign["email"], set()),
        ("%", {special["id"]}), ("_", {special["id"]}), ("!", {special["id"]}),
        ("\\", {special["id"]}), ("%_!\\tag", {special["id"]}),
        ("!!", set()), ("' OR 1=1 --", set()),
    ]:
        response = portfolio.http.get("/api/v1/clients", headers=headers,
                                      params={"search": query, "pageSize": 100})
        assert response.status_code == 200, response.text
        body = response.json()
        assert {row["id"] for row in body["items"]} == expected, query
        assert body["total"] == len(expected) and body["hasMore"] is False
        assert all("assignedAgentId" not in row for row in body["items"])


def test_search_filters_paging_and_reset_keep_consistent_counts(portfolio):
    headers = portfolio.headers()

    def search(**query):
        response = portfolio.http.get("/api/v1/clients", headers=headers,
            params={"search": "Searchfixture", **query})
        assert response.status_code == 200, response.text
        return response.json()

    first, second = search(pageSize=1, page=1), search(pageSize=1, page=2)
    assert first["total"] == second["total"] == 2
    assert first["hasMore"] is True and second["hasMore"] is False
    assert first["items"][0]["id"] != second["items"][0]["id"]
    assert search(status="INACTIVE")["total"] == 2
    assert search(status="ACTIVE")["total"] == 0
    # New clients have no confirmed risk; a nominal MEDIUM default is not approval.
    assert search(riskBand="MEDIUM")["total"] == 0
    reset = search(search="", pageSize=100)
    assert {row["id"] for row in reset["items"]}.issuperset(c["id"] for c in portfolio.clients[:2])
    assert portfolio.clients[2]["id"] not in {row["id"] for row in reset["items"]}


def test_search_retains_admin_projection_and_root_denial(portfolio):
    response = portfolio.http.get("/api/v1/clients", headers=portfolio.headers("admin"),
                                  params={"search": "Searchfixture"})
    assert response.status_code == 200, response.text
    assert response.json()["total"] == 3
    assert all("assignedAgentId" not in row for row in response.json()["items"])
    denied = portfolio.http.get("/api/v1/clients", headers=portfolio.headers("root"),
                                params={"search": "Searchfixture"})
    assert denied.status_code == 403 and denied.json()["detail"]["code"] == "FORBIDDEN_ROLE"


def test_data_api_search_avoids_the_observed_backslash_quote_binding_hazard(cloud):
    create_client(cloud)
    response = cloud.http.get("/api/v1/clients", params={"search": "Ada"}, headers=cloud.headers("agentA"))
    assert response.status_code == 200, response.text
    statements = [sql for sql in cloud.rds.statements if "LOWER(" in sql]
    assert len(statements) == 2  # count and paginated results
    # Aurora logged $1/$2 followed by unbound :p2/:p3/:p4 after ESCAPE '\'.
    # SQLite accepts the old query, so assert this SDK-facing compatibility rule too.
    assert all("ESCAPE '\\'" not in sql for sql in statements)
    assert all(sql.count("ESCAPE '!'") == 4 and ":p4" in sql for sql in statements)
