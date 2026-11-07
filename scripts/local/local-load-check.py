"""Bounded HTTP load against a disposable local PostgreSQL schema and API.

Run with the project's backend requirements installed. No live CRM records are
used or deleted. This checks HTTP service behavior, NOT browser-rendered latency
or Lambda/Aurora autoscaling. Credentials must never be printed into receipts.
"""
import argparse
import concurrent.futures
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import Request, urlopen
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))


def http(url, method="GET", body=None, cookie=None, timeout=30):
    headers = {"Accept": "application/json"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if cookie:
        headers["Cookie"] = cookie
    started = time.perf_counter()
    req = Request(url, data=json.dumps(body).encode() if body is not None else None,
                  method=method, headers=headers)
    try:
        with urlopen(req, timeout=timeout) as response:
            payload = json.loads(response.read())
            cookies = "; ".join(v.split(";", 1)[0] for v in response.headers.get_all("Set-Cookie", []))
            return response.status, payload, cookies, time.perf_counter() - started
    except HTTPError as error:
        # Do not retain response bodies containing client identifiers/values.
        error.read()
        return error.code, None, "", time.perf_counter() - started


def percentile(values, percent):
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, int((len(ordered) - 1) * percent))] * 1000, 2)


def populate(conn, clients, staff):
    from app.auth import LOCAL_PASSWORD, LOCAL_TOTP, password_hash
    stamp = "2026-10-07T00:00:00Z"
    shared_hash = password_hash(LOCAL_PASSWORD)
    users = []
    credentials = []
    for n in range(staff):
        uid = f"load-agent-{n:04d}"
        email = f"load-agent-{n:04d}@synthetic.example"
        data = {"id": uid, "name": f"Synthetic Agent {n}", "email": email,
                "role": "AGENT", "status": "ACTIVE", "version": 1,
                "createdAt": stamp, "updatedAt": stamp, "assignedClientCount": 0}
        users.append(("user", uid, None, None, 1, json.dumps(data)))
        credentials.append((uid, email, shared_hash, LOCAL_TOTP))
    rows = []
    identities = []
    for n in range(clients):
        uid = f"load-client-{n:06d}"
        owner = f"load-agent-{n % min(100, staff):04d}"
        data = {"id": uid, "firstName": "Synthetic", "lastName": "Client",
                "dateOfBirth": "1990-01-01", "gender": "Prefer not to say",
                "email": f"load-client-{n:06d}@synthetic.example",
                "phone": f"+65{n:010d}", "address": "Synthetic test street",
                "city": "Singapore", "state": "Singapore", "country": "Singapore",
                "postalCode": "123456", "assignedAgentId": owner,
                "assignedAgentName": "Synthetic Agent", "status": "ACTIVE",
                "verificationStatus": "VERIFIED", "riskBand": "MEDIUM",
                "version": 1, "createdAt": stamp, "updatedAt": stamp}
        rows.append(("client", uid, uid, owner, 1, json.dumps(data)))
        identities.append((uid, data["email"], data["phone"]))
    with conn.cursor() as cursor:
        cursor.executemany("INSERT INTO records(kind,id,client_id,owner_id,version,data) VALUES(%s,%s,%s,%s,%s,%s)", users + rows)
        cursor.executemany("INSERT INTO credentials(user_id,email,password_hash,totp_secret) VALUES(%s,%s,%s,%s)", credentials)
        cursor.executemany("INSERT INTO client_identities(id,email,phone) VALUES(%s,%s,%s)", identities)
    conn.commit()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", default=os.getenv("TEST_DATABASE_URL"), required=not os.getenv("TEST_DATABASE_URL"))
    parser.add_argument("--clients", type=int, default=40000)
    parser.add_argument("--staff", type=int, default=1000)
    parser.add_argument("--concurrent", type=int, default=100)
    parser.add_argument("--rps", type=int, default=100)
    parser.add_argument("--seconds", type=int, default=10)
    parser.add_argument("--output", type=Path, default=ROOT / "docs" / "archive" / "receipts" / "Local-HTTP-Load-Receipt.json")
    args = parser.parse_args()
    if urlparse(args.database_url).hostname not in {"localhost", "127.0.0.1", "::1"}:
        parser.error("Only a loopback PostgreSQL host is allowed for this disposable test.")
    if not (1 <= args.clients <= 40000 and 100 <= args.staff <= 1000 and
            1 <= args.concurrent <= 100 and 1 <= args.rps <= 100 and 1 <= args.seconds <= 60):
        parser.error("Bounds: clients1–40000, staff100–1000, concurrency/rps1–100, duration1–60sec.")
    import psycopg
    from psycopg import sql
    from app.auth import LOCAL_PASSWORD, totp
    schema = "crm_load_" + uuid.uuid4().hex
    temporary = Path(tempfile.mkdtemp(prefix="crm-load-"))
    server = None
    receipt = {"scope": "isolated PostgreSQL + native API HTTP read workload",
               "clientsRequested": args.clients, "staffRequested": args.staff,
               "activeIdentities": args.concurrent, "configuredMaxConcurrent": args.concurrent,
               "targetRequestsPerSecond": args.rps, "durationSeconds": args.seconds,
               "browserRenderedLatencyMeasured": False, "awsCalls": False,
               "awsAutoscalingAcceptance": False, "passed": False}
    try:
        with psycopg.connect(args.database_url, autocommit=True) as conn:
            conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        env = {**os.environ, "APP_ENV": "local", "DATABASE_URL": args.database_url,
               "PGOPTIONS": "-c search_path=" + schema, "OBJECT_ROOT": str(temporary / "objects")}
        # Omit server stdout/stderr: a raw dependency error can contain a DSN.
        server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host",
                                   "127.0.0.1", "--port", str(port), "--no-access-log"],
                                  cwd=ROOT / "backend", env=env,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = f"http://127.0.0.1:{port}"
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            try:
                if http(base + "/health", timeout=2)[0] == 200:
                    break
            except Exception:
                if server.poll() is not None:
                    raise RuntimeError("Disposable API exited during startup; inspect local dependencies.")
            time.sleep(.2)
        else:
            raise RuntimeError("Disposable API did not start within30seconds.")
        with psycopg.connect(args.database_url, options="-c search_path=" + schema) as conn:
            populate(conn, args.clients, args.staff)

        def login(n):
            code, _, cookie, _ = http(base + "/api/v1/auth/login", "POST",
                                      {"email": f"load-agent-{n:04d}@synthetic.example",
                                       "password": LOCAL_PASSWORD, "totp": totp()})
            if code != 200 or not cookie:
                raise RuntimeError("Synthetic Agent login failed.")
            return cookie

        with concurrent.futures.ThreadPoolExecutor(max_workers=20) as executor:
            cookies = list(executor.map(login, range(args.concurrent)))
        # The workload starts after authentication. It is not a login storm.
        started = time.perf_counter()
        pending = set()
        completed = []
        dropped = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrent) as executor:
            for n in range(args.rps * args.seconds):
                wait = started + n / args.rps - time.perf_counter()
                if wait > 0:
                    time.sleep(wait)
                done = {future for future in pending if future.done()}
                completed.extend(future.result() for future in done)
                pending -= done
                if len(pending) >= args.concurrent:
                    dropped += 1
                    continue
                cookie = cookies[n % len(cookies)]
                expected_owner = f"load-agent-{n % len(cookies):04d}"

                def request_read(cookie=cookie, expected_owner=expected_owner):
                    try:
                        code, data, _, elapsed = http(base + "/api/v1/clients?page=1&pageSize=20", cookie=cookie)
                        return {"status": code, "seconds": elapsed,
                                "correctShape": bool(data and "items" in data and len(data["items"]) <= 20
                                                      and all(row["assignedAgentId"] == expected_owner for row in data["items"]))}
                    except Exception:
                        return {"status": 0, "seconds": 30, "correctShape": False}

                pending.add(executor.submit(request_read))
            completed.extend(future.result() for future in concurrent.futures.as_completed(pending))
        elapsed = time.perf_counter() - started
        times = [row["seconds"] for row in completed]
        errors = sum(row["status"] != 200 or not row["correctShape"] for row in completed)
        receipt.update(requestsCompleted=len(completed), schedulerDropped=dropped, errors=errors,
                       elapsedSeconds=round(elapsed, 3), achievedRequestsPerSecond=round(len(completed) / elapsed, 2),
                       httpP50Ms=percentile(times, .50), httpP95Ms=percentile(times, .95),
                       httpP99Ms=percentile(times, .99), httpMaxMs=round(max(times) * 1000, 2),
                       passed=errors == 0 and dropped == 0,
                       notice="Pass means all scheduled HTTP reads returned valid pages; no five-second rendered-UI, cloud scaling, availability or write-load acceptance is implied.")
    except Exception:
        receipt["failure"] = "Test setup or execution failed; no acceptance claimed. Check local dependencies and bounds."
        raise
    finally:
        if server is not None:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)
        # This exact UUID schema was created above; never clean public/live CRM.
        with psycopg.connect(args.database_url, autocommit=True) as conn:
            conn.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema)))
        if (temporary.is_dir() and temporary.name.startswith("crm-load-") and
                temporary.resolve().parent == Path(tempfile.gettempdir()).resolve()):
            shutil.rmtree(temporary)
        receipt["disposableSchemaRemoved"] = True
        receipt["finishedAtEpochSeconds"] = int(time.time())
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
