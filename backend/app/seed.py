import os
import json
from pathlib import Path
from . import db, records
from .auth import LOCAL_PASSWORD, LOCAL_TOTP, password_hash

KINDS = {"INITIAL_USERS":"user", "INITIAL_CLIENTS":"client", "INITIAL_ACCOUNTS":"account",
    "INITIAL_TRANSACTIONS":"transaction", "INITIAL_IMPORT_RUNS":"import", "INITIAL_INTERACTIONS":"source",
    "INITIAL_AI_PROPOSALS":"proposal", "INITIAL_APPROVED_INTERACTIONS":"approved", "INITIAL_TASKS":"task",
    "INITIAL_EVIDENCE":"evidence", "INITIAL_OCR_JOBS":"ocr", "INITIAL_ONBOARDING_REVIEWS":"onboarding",
    "INITIAL_KYC_REVIEWS":"kyc"}


def initialize():
    db.initialize()
    with db.tx() as c:
        if c.execute("SELECT id FROM records WHERE kind='user' LIMIT 1").fetchone():
            return
        data = json.loads((Path(__file__).resolve().parents[1]/"fixtures"/("demo-seed.json" if os.getenv("SEED_PROFILE")=="demo" else "seed.json")).read_text(encoding="utf-8"))
        for key,kind in KINDS.items():
            values = data.get(key, [])
            for obj in values.values() if isinstance(values,dict) else values:
                # Synthetic browser examples remain fixtures, not provider evidence.
                if kind == "evidence":
                    obj["uploadStatus"] = "REGISTERED"
                    obj.pop("viewAccessUrl", None)
                if kind == "account":
                    obj["isStaleSnapshot"] = True
                records.save(c,kind,obj)
        for user in data["INITIAL_USERS"]:
            c.execute("INSERT INTO credentials(user_id,email,password_hash,totp_secret) VALUES(?,?,?,?)",
                (user["id"],user["email"].lower(),password_hash(LOCAL_PASSWORD),LOCAL_TOTP))
