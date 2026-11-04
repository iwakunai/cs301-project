#!/usr/bin/env python3
"""Seed the cloud CRM database through the Data API (operator laptop, deploy role).

Two explicit actions; nothing runs without one:

  --bootstrap-root --sub <cognito sub> --email <root email> --name "<name>"
      Insert the first ROOT staff record and its staff_identities mapping. The Cognito user
      must already exist (aws cognito-idp admin-create-user ...; admin-get-user for the sub).

  --demo-data --owner-a <Agent A user id>
      Load the demo pack's clients and accounts (backend/fixtures/demo-seed.json), all
      assigned to Agent A, who must already be an ACTIVE Agent provisioned through the CRM.

Fixture staff and their published local credentials are never read or written: no
LOCAL_PASSWORD / LOCAL_TOTP reaches the cloud. Existing records are skipped (idempotent).
Needs AWS_ADAPTERS_ENABLED=1, AURORA_CLUSTER_ARN, AURORA_SECRET_ARN and AURORA_DATABASE.
"""
import argparse
import json
import re
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "backend" / "fixtures" / "demo-seed.json"


def bootstrap_root(c, records, sub, email, name):
    uuid.UUID(sub)
    email = email.strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email) or email.endswith(".internal"):
        raise SystemExit("Use a deliverable synthetic email you control, not a published fixture address.")
    if c.execute("SELECT user_id FROM staff_identities WHERE sub=?", (sub,)).fetchone():
        print("Root mapping already exists; nothing changed.")
        return None
    if any(u["role"] == "ROOT" for u in records.list_records(c, "user")):
        raise SystemExit("A ROOT staff record already exists. Further staff are created through the CRM.")
    stamp = records.now()
    user = {"id": str(uuid.uuid4()), "name": name, "email": email, "role": "ROOT", "status": "ACTIVE",
            "version": 1, "lastLoginAt": "Never", "createdAt": stamp, "updatedAt": stamp, "assignedClientCount": 0}
    records.save(c, "user", user)
    c.execute("INSERT INTO staff_identities(sub,user_id,created_at) VALUES(?,?,?)", (sub, user["id"], int(time.time())))
    return user


def demo_data(c, records, owner_id, seed=SEED):
    owner = records.load(c, "user", owner_id)
    if owner["role"] != "AGENT" or owner["status"] != "ACTIVE":
        raise SystemExit("--owner-a must be an ACTIVE Agent provisioned through the CRM.")
    if not c.execute("SELECT sub FROM staff_identities WHERE user_id=?", (owner_id,)).fetchone():
        raise SystemExit("--owner-a has no Cognito mapping; provision Agents through the CRM.")
    data = json.loads(Path(seed).read_text(encoding="utf-8"))
    added = {"client": 0, "account": 0}
    for client in data["INITIAL_CLIENTS"]:
        if c.execute("SELECT id FROM records WHERE kind='client' AND id=?", (client["id"],)).fetchone():
            continue
        records.save(c, "client", {**client, "assignedAgentId": owner["id"], "assignedAgentName": owner["name"]},
                     owner_id=owner["id"])
        added["client"] += 1
    for account in data["INITIAL_ACCOUNTS"]:
        if c.execute("SELECT id FROM records WHERE kind='account' AND id=?", (account["id"],)).fetchone():
            continue
        records.save(c, "account", {**account, "isStaleSnapshot": True})
        added["account"] += 1
    return added


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--bootstrap-root", action="store_true")
    action.add_argument("--demo-data", action="store_true")
    parser.add_argument("--sub")
    parser.add_argument("--email")
    parser.add_argument("--name")
    parser.add_argument("--owner-a")
    args = parser.parse_args(argv)
    import os
    os.environ["APP_ENV"] = "aws"
    sys.path.insert(0, str(ROOT / "backend"))
    from app import db, records
    with db.tx() as c:
        if args.bootstrap_root:
            if not (args.sub and args.email and args.name):
                parser.error("--bootstrap-root needs --sub, --email and --name")
            user = bootstrap_root(c, records, args.sub, args.email, args.name)
            if user:
                print(f"ROOT staff {user['id']} mapped to Cognito sub {args.sub}.")
        else:
            if not args.owner_a:
                parser.error("--demo-data needs --owner-a")
            print("added:", demo_data(c, records, args.owner_a))
    return 0


if __name__ == "__main__":
    sys.exit(main())
