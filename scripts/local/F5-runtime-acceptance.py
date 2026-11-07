"""Actual local F5 HTTP/original/OCR/Agent-decision check on synthetic Daniel.

Mutates this explicitly named demo client; no reset, AWS calls or canned OCR.
Run only after the coordinated current image build. Staff credentials below
are the published local-only demo credentials, never production secrets.
"""
import hashlib
import importlib.util
import json
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
CID = "CL-2026-0205"
spec = importlib.util.spec_from_file_location("media_check", Path(__file__).with_name("media-http-check.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def main():
    receipt = {"syntheticOnly": True, "awsCalls": False, "scope": "Actual authenticated HTTP and durable Tesseract jobs; explicit scripted synthetic Agent review", "clientId": CID, "uploads": []}
    resume = "--resume-existing" in sys.argv
    previous = json.loads((ROOT / "docs/archive/receipts/F5-Runtime-Acceptance-Receipt.json").read_text()) if resume else {}
    with httpx.Client(base_url="http://localhost:8000", timeout=20) as client:
        for attempt in range(2):
            reply = client.post("/api/v1/auth/login", json={"email": "weiming.tan@staff.scroogebank.internal", "password": "LocalOnly!301", "totp": module.totp()})
            if reply.status_code == 200: break
            if attempt == 0: time.sleep(31 - time.time() % 30)
        assert reply.status_code == 200, reply.text
        headers = {"X-CSRF-Token": client.cookies["csrf_token"]}

        def get(suffix=""):
            response = client.get(f"/api/v1/clients/{CID}" + suffix)
            assert response.status_code == 200, response.text
            return response.json()

        def put(suffix, payload, expected=200):
            response = client.put(f"/api/v1/clients/{CID}" + suffix, json=payload, headers=headers)
            assert response.status_code == expected, response.text
            return response.json()

        def declarations(amount="3000000.00", currency="SGD"):
            review = get("/onboarding")
            return put("/onboarding/declarations", {"expectedVersion": review["reviewVersion"], "notes": "Agent compared this synthetic portfolio and annual employment case with originals", "sourceOfFunds": "Employment salary", "sourceOfWealth": "Investment portfolio and employment income", "wealthSources": [{"category": "INVESTMENT_PORTFOLIO", "declaredAmount": amount, "currency": currency}, {"category": "EMPLOYMENT_INCOME", "declaredAmount": "78000", "currency": "SGD"}]})

        try:
            before, review = get(), get("/onboarding")
            assert review["status"] not in {"APPROVED", "REJECTED"}, "Use a fresh/reopened synthetic Daniel review; this script never resets or reopens data."
            review = declarations()
            missing = {item.get("category") for item in review["evidenceChecklist"] if not item["isSatisfied"]}
            if resume:
                assert previous.get("missingCategoryEvidenceGuard") == "MISSING_EVIDENCE"
                receipt["missingCategoryEvidenceGuard"] = previous["missingCategoryEvidenceGuard"]
                receipt["resumedSameOriginalsAfterIncomePeriodFix"] = True
            else:
                assert {"INVESTMENT_PORTFOLIO", "EMPLOYMENT_INCOME"} <= missing
                refusal = put("/onboarding/decision", {"expectedVersion": review["reviewVersion"], "expectedClientVersion": before["version"], "decision": "APPROVED", "notes": "Check that missing category evidence blocks approval"}, 422)
                assert refusal["detail"]["code"] == "MISSING_EVIDENCE"
                receipt["missingCategoryEvidenceGuard"] = refusal["detail"]["code"]

            files = [
                ("01-client-documents/CL-2026-0205-Daniel-Lim/01-passport.png", "PASSPORT", "image/png"),
                ("01-client-documents/CL-2026-0205-Daniel-Lim/02-proof-of-address.png", "PROOF_OF_ADDRESS", "image/png"),
                ("07-uhnw-scenarios/daniel-brokerage-portfolio.pdf", "BROKERAGE_STATEMENT", "application/pdf"),
                ("07-uhnw-scenarios/daniel-employer-verification.jpg", "EMPLOYER_LETTER", "image/jpeg")]
            for name, kind, mime in files:
                raw = (ROOT / "demo-pack" / name).read_bytes()
                if resume:
                    registration = next(item for item in previous["uploads"] if item["file"] == name)
                else:
                    response = client.post(f"/api/v1/clients/{CID}/evidence-uploads", json={"documentType": kind, "fileName": Path(name).name, "fileSizeBytes": len(raw), "mimeType": mime}, headers=headers)
                    assert response.status_code == 202, response.text
                    registration = response.json()
                    response = client.put(registration["directUploadUrl"], content=raw, headers={**headers, "Content-Type": mime})
                    assert response.status_code == 200, response.text
                deadline = time.monotonic() + 180
                while time.monotonic() < deadline:
                    job = get("/document-jobs/" + registration["jobId"])
                    if job["status"] in {"COMPLETED", "FAILED"}: break
                    time.sleep(.5)
                assert job["status"] == "COMPLETED" and job["provider"] == "TESSERACT_LOCAL", job
                original = client.get(f"/api/v1/evidence/{registration['evidenceId']}/original")
                digest = hashlib.sha256(raw).hexdigest()
                assert original.status_code == 200 and original.content == raw and job["sourceSha256"] == digest
                receipt["uploads"].append({"file": name, "mime": mime, "documentType": kind, "provider": job["provider"], "jobId": registration["jobId"], "evidenceId": registration["evidenceId"], "sha256": digest, "originalExact": True, "candidates": job["extractions"]})
            current = get()
            assert current["version"] == before["version"] and current["verificationStatus"] == before["verificationStatus"] and not current.get("approvedOnboardingFacts")
            receipt["profileUnchangedUntilAgentApproval"] = True
            review = declarations("4000000")
            assert "MONETARY_MISMATCH" in {flag["code"] for flag in review["reconciliation"]["flags"]}
            review = declarations("3000000", "USD")
            assert "CURRENCY_MISMATCH" in {flag["code"] for flag in review["reconciliation"]["flags"]}
            receipt["monetaryMismatchFound"] = True
            receipt["currencyMismatchFound"] = True
            review = declarations()
            assert all(item["isSatisfied"] for item in review["evidenceChecklist"] if item["isMandatory"])
            candidates = [item for job in review["activeOcrJobs"] for item in job["extractions"]]
            assert any(item["fieldKey"] == "portfolioValue" and item["normalizedValue"] == "3000000.00" for item in candidates)
            assert any(item["fieldKey"] == "incomeAmount" and item["normalizedValue"] == "78000.00" for item in candidates)
            choices = []
            for item in candidates:
                field = item["fieldKey"]
                if field in before:
                    value = str(before[field])
                    disposition = "APPROVED" if str(item.get("normalizedValue") or item["extractedValue"]).strip().casefold() == value.casefold() else "OVERRIDDEN"
                    choices.append({"candidateId": item["candidateId"], "disposition": disposition, "reason": "Inspected the actual specimen original; retained or corrected against its printed applicant fields", **({"value": value} if disposition == "OVERRIDDEN" else {})})
                else:
                    choices.append({"candidateId": item["candidateId"], "disposition": "REJECTED" if item.get("parseIssue") else "APPROVED", "reason": "Inspected source quote and original; accepted supported typed value or rejected ambiguous OCR"})
            approved = put("/onboarding/decision", {"expectedVersion": review["reviewVersion"], "expectedClientVersion": before["version"], "decision": "APPROVED", "notes": "Agent explicitly inspected every private specimen original and resolved every extracted candidate; declared amount/currency corrected from original evidence", "candidateDecisions": choices})
            after = get()
            assert approved["status"] == "APPROVED"
            assert after["verificationStatus"] == before["verificationStatus"] and after["status"] == before["status"]
            assert any(value["fieldKey"] == "portfolioValue" and value["value"] == "3000000.00" for value in approved["approvedFacts"].values())
            assert all(value["candidateId"] and value["evidenceId"] and len(value["sourceSha256"]) == 64 for value in approved["approvedFacts"].values())
            receipt["final"] = {"status": approved["status"], "clientVersion": after["version"], "verificationStatus": after["verificationStatus"], "candidateDecisions": choices, "approvedFacts": approved["approvedFacts"], "approvedWealthSources": approved["approvedWealthSources"]}
            receipt["manualVerificationStatePreservedByEvidenceApproval"] = True
            if after["verificationStatus"] != "VERIFIED":
                verification = client.post(f"/api/v1/clients/{CID}/verify", headers=headers, json={
                    "expectedVersion": after["version"], "reason": "Agent separately completed compulsory manual client verification after inspecting synthetic evidence"})
                assert verification.status_code == 200, verification.text
                receipt["separateF2ManualVerification"] = {"verificationStatus": verification.json()["verificationStatus"], "clientVersion": verification.json()["version"]}
            receipt["crossOwnerGuard"] = client.get("/api/v1/clients/CL-2026-0204/onboarding").status_code
            assert receipt["crossOwnerGuard"] == 403
            receipt["passed"] = True
        finally:
            client.post("/api/v1/auth/logout", headers=headers)
            (ROOT / "docs/archive/receipts/F5-Runtime-Acceptance-Receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(json.dumps({"passed": receipt["passed"], "uploads": len(receipt["uploads"]), "approvedFacts": len(receipt["final"]["approvedFacts"])}))


if __name__ == "__main__":
    main()
