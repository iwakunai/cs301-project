"""Evidence/declaration integrity tests. OCR inputs here are explicit test doubles."""
import hashlib
import pytest
from fastapi import HTTPException

from test_features import api
from app import db, features, jobs, records


def upload(api, kind, lines):
    raw = b"%PDF-1.4\n% Synthetic domain-test original\n%%EOF"
    registered = api.post("/api/v1/clients/client-1/evidence-uploads", json={
        "documentType": kind, "fileName": "synthetic.pdf", "fileSizeBytes": len(raw), "mimeType": "application/pdf"})
    assert registered.status_code == 202, registered.text
    registered = registered.json()
    assert api.put(registered["directUploadUrl"], content=raw, headers={"Content-Type": "application/pdf"}).status_code == 200
    with db.tx() as conn:
        features.execute_job(conn, jobs.get(conn, registered["jobId"]), media_result={
            "provider": "TEST_OCR_ADAPTER", "sourceSha256": hashlib.sha256(raw).hexdigest(),
            "rawText": "\n".join(lines), "pages": [{"pageNumber": 1, "lines": [
                {"text": line, "confidencePercent": 93, "boundingBox": {"left": 0, "top": 0, "width": 100, "height": 20}}
                for line in lines]}]})
    return registered


def declare(api, **extra):
    review = api.get("/api/v1/clients/client-1/onboarding").json()
    reply = api.put("/api/v1/clients/client-1/onboarding/declarations", json={
        "expectedVersion": review["reviewVersion"], "notes": "Agent reviewed the synthetic declarations",
        "sourceOfFunds": "Employment salary", "sourceOfWealth": "Savings", **extra})
    assert reply.status_code == 200, reply.text
    return reply.json()


def decide(api, review, candidates, **extra):
    return api.put("/api/v1/clients/client-1/onboarding/decision", json={
        "expectedVersion": review["reviewVersion"], "expectedClientVersion": 1,
        "decision": "APPROVED", "notes": "Agent inspected exact originals and resolved review findings",
        "candidateDecisions": candidates, **extra})


def test_structured_declarations_compare_explicit_document_text(api):
    upload(api, "IDENTITY_CARD", ["First name: Synthetic", "Source of funds: Inheritance"])
    upload(api, "PROOF_OF_ADDRESS", ["Address: 99 Changed Synthetic Street", "Postal code: 123456"])
    review = declare(api, declaredFields={"address": "99 Changed Synthetic Street"})
    assert review["evidenceChecklist"][0]["isSatisfied"]
    assert review["evidenceChecklist"][0]["acceptedTypes"] == ["PASSPORT", "IDENTITY_CARD"]
    assert any(flag["code"] == "DECLARATION_SOURCE_MISMATCH" for flag in review["reconciliation"]["flags"])
    address = next(c for j in review["activeOcrJobs"] for c in j["extractions"] if c["fieldKey"] == "address")
    assert not address["isMismatch"]
    assert address["currentApprovedValue"] == "10 Synthetic Street"
    assert address["declaredValue"] == "99 Changed Synthetic Street"
    assert address["candidateId"] and address["evidenceId"]


def test_cross_document_candidate_ids_prevent_merged_approval(api):
    upload(api, "PASSPORT", ["First name: Synthetic"])
    upload(api, "IDENTITY_CARD", ["First name: Different"])
    upload(api, "PROOF_OF_ADDRESS", ["Address: 10 Synthetic Street", "Postal code: 123456"])
    review = declare(api)
    candidates = [candidate for job in review["activeOcrJobs"] for candidate in job["extractions"]]
    assert len({c["candidateId"] for c in candidates}) == len(candidates)
    assert any(flag["code"] == "CONFLICTING_DOCUMENT_VALUES" for flag in review["reconciliation"]["flags"])
    response = decide(api, review, [], candidateOverrides={"firstName": "Synthetic"})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "AMBIGUOUS_CANDIDATE"
    decisions = [{"candidateId": c["candidateId"], "disposition": "APPROVED", "reason": "Exact original inspected"} for c in candidates]
    response = decide(api, review, decisions)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "CONFLICTING_CANDIDATES"
    for decision, candidate in zip(decisions, candidates):
        if candidate["extractedValue"] == "Different":
            decision["disposition"] = "REJECTED"
            decision["reason"] = "Conflicting second document requires rejection"
    response = decide(api, review, decisions)
    assert response.status_code == 200, response.text
    with db.tx() as conn:
        assert records.load(conn, "client", "client-1")["firstName"] == "Synthetic"
        saved = [c for row in records.list_records(conn, "ocr", "client-1") for c in row["extractions"]]
        assert next(c for c in saved if c["extractedValue"] == "Different")["disposition"] == "REJECTED"


def test_new_evidence_cycle_preserves_decision_and_excludes_old_originals(api):
    old = upload(api, "IDENTITY_CARD", ["First name: Synthetic", "Last name: Person"])
    upload(api, "PROOF_OF_ADDRESS", ["Address: 10 Synthetic Street", "Postal code: 123456"])
    review = declare(api)
    decisions = [{"candidateId": c["candidateId"], "disposition": "APPROVED", "reason": "Exact original inspected"}
                 for job in review["activeOcrJobs"] for c in job["extractions"]]
    approved = decide(api, review, decisions)
    assert approved.status_code == 200, approved.text
    review = approved.json()
    raw = b"%PDF-1.4\nnew"
    assert api.post("/api/v1/clients/client-1/evidence-uploads", json={"documentType": "PASSPORT", "fileName": "new.pdf",
                    "fileSizeBytes": len(raw), "mimeType": "application/pdf"}).status_code == 409
    reopened = api.post("/api/v1/clients/client-1/onboarding/reopen", json={
        "expectedVersion": review["reviewVersion"], "reason": "Periodic KYC needs new synthetic evidence"})
    assert reopened.status_code == 200, reopened.text
    review = reopened.json()
    assert review["reviewCycle"] == 2 and review["activeOcrJobs"] == []
    assert "excludedEvidenceIds" not in review
    assert review["declarationStatus"] == "MISSING"
    assert all(not item["isSatisfied"] for item in review["evidenceChecklist"])
    assert api.get(f"/api/v1/evidence/{old['evidenceId']}/access").status_code == 200
    with db.tx() as conn:
        assert old["evidenceId"] in records.load(conn, "onboarding", "client-1")["excludedEvidenceIds"]
        assert len(records.list_records(conn, "decision", "client-1")) == 2
        assert records.load(conn, "client", "client-1")["verificationStatus"] == "VERIFIED"


def test_approval_requires_structured_declarations_and_explicit_candidates(api):
    upload(api, "PASSPORT", ["First name: Synthetic"])
    upload(api, "PROOF_OF_ADDRESS", ["Address: 10 Synthetic Street"])
    review = api.get("/api/v1/clients/client-1/onboarding").json()
    submitted = api.put("/api/v1/clients/client-1/onboarding/declarations", json={
        "expectedVersion": review["reviewVersion"], "notes": "Free text alone is not structured data"}).json()
    response = decide(api, submitted, [])
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "INCOMPLETE_DECLARATIONS"
    review = declare(api)
    response = decide(api, review, [])
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "UNRESOLVED_CANDIDATES"
    wrong = decide(api, review, [{"candidateId": "different-client-candidate", "disposition": "APPROVED", "reason": "Attempt invalid binding"}])
    assert wrong.status_code == 422


def test_duplicate_detection_uses_exact_bytes_not_matching_profile_text():
    from app import reconciliation
    review = {"structuredDeclarations": {"sourceOfFunds": "Salary", "sourceOfWealth": "Savings"},
        "evidenceChecklist": [], "activeOcrJobs": [
        {"jobId": "a", "evidenceId": "first", "sourceSha256": "same-bytes", "extractions": []},
        {"jobId": "b", "evidenceId": "second", "sourceSha256": "same-bytes", "extractions": []},
        {"jobId": "c", "evidenceId": "third", "sourceSha256": "different-bytes", "extractions": []}]}
    result = reconciliation.evaluate({"version": 1}, review)
    assert result["flags"] == [{"code": "DUPLICATE_DOCUMENT_BYTES", "evidenceIds": ["first", "second"],
        "message": "The same original bytes were submitted more than once; inspect whether both submissions are needed."}]
    review["activeOcrJobs"][1]["sourceSha256"] = "other-bytes"
    assert not reconciliation.evaluate({"version": 1}, review)["flags"]


def test_category_checklist_amount_and_currency_findings(api):
    upload(api, "PROPERTY_SALE_DOC", ["Sale amount: SGD 3,500,000.00", "Completion date: 2026-10-02"])
    review = declare(api, wealthSources=[{"category": "PROPERTY_SALE", "declaredAmount": "4000000", "currency": "SGD"}, {"category": "INVESTMENT_PORTFOLIO", "declaredAmount": "3000000", "currency": "SGD"}])
    assert any(item["category"] == "PROPERTY_SALE" and item["isSatisfied"] for item in review["evidenceChecklist"] if "category" in item)
    assert any(item["category"] == "INVESTMENT_PORTFOLIO" and not item["isSatisfied"] for item in review["evidenceChecklist"] if "category" in item)
    assert any(flag["code"] == "MONETARY_MISMATCH" for flag in review["reconciliation"]["flags"])
    review = declare(api, wealthSources=[{"category": "PROPERTY_SALE", "declaredAmount": "3500000", "currency": "USD"}])
    assert any(flag["code"] == "CURRENCY_MISMATCH" for flag in review["reconciliation"]["flags"])
    assert decide(api, review, []).json()["detail"]["code"] == "MISSING_EVIDENCE"


def test_typed_facts_require_decisions_and_retained_lineage(api):
    upload(api, "PASSPORT", ["Date of birth: 15 April 1990", "Nationality: Meridian", "Passport number: DEMO-P-001", "Expiry date: 2031-04-15"])
    upload(api, "PROOF_OF_ADDRESS", ["Address: 10 Synthetic Street"])
    review = declare(api)
    with db.tx() as conn:
        assert records.load(conn, "client", "client-1").get("approvedOnboardingFacts") is None
    decisions = [{"candidateId": c["candidateId"], "disposition": "APPROVED", "reason": "Inspected the exact specimen original"} for job in review["activeOcrJobs"] for c in job["extractions"]]
    approved = decide(api, review, decisions)
    assert approved.status_code == 200, approved.text
    with db.tx() as conn:
        client = records.load(conn, "client", "client-1")
    assert client["dateOfBirth"] == "1990-04-15"
    assert client["approvedOnboardingFacts"]["nationality"]["value"] == "Meridian"
    facts = approved.json()["approvedFacts"]
    passport = next(fact for fact in facts.values() if fact["fieldKey"] == "documentNumber")
    assert passport["value"] == "DEMO-P-001" and "sourceVersion" not in passport and "sourceSha256" not in passport
    original = next(fact for fact in client["approvedOnboardingFacts"].values() if fact["fieldKey"] == "documentNumber")
    assert original["sourceVersion"] == 1 and len(original["sourceSha256"]) == 64
    assert all("sourceSha256" not in job and "sourceVersion" not in job for job in review["activeOcrJobs"])
    assert all("sourceSha256" not in candidate and "sourceVersion" not in candidate
               for job in review["activeOcrJobs"] for candidate in job["extractions"])


def test_unparsed_date_cannot_be_approved(api):
    upload(api, "PASSPORT", ["Expiry date: 04/05/2031"])
    upload(api, "PROOF_OF_ADDRESS", ["Address: 10 Synthetic Street"])
    review = declare(api)
    decisions = [{"candidateId": c["candidateId"], "disposition": "APPROVED", "reason": "Inspected the original document"} for job in review["activeOcrJobs"] for c in job["extractions"]]
    result = decide(api, review, decisions)
    assert result.status_code == 422 and result.json()["detail"]["code"] == "INVALID_CANDIDATE"
    assert any(flag["code"] == "UNPARSED_VALUE" for flag in review["reconciliation"]["flags"])


def test_semantic_percent_and_unrelated_document_dates():
    from app import reconciliation
    assert reconciliation.comparable("ownershipPercent", "60.00%") == reconciliation.comparable("ownershipPercent", "60")
    review = {"structuredDeclarations": {"sourceOfFunds": "Salary", "sourceOfWealth": "Savings"}, "evidenceChecklist": [], "activeOcrJobs": []}
    for index, kind in enumerate(("PASSPORT", "BANK_STATEMENT")):
        candidate = {"fieldKey": "issueDate", "fieldLabel": "Issue date", "extractedValue": f"2026-10-0{index + 1}", "isLowConfidence": False, "documentType": kind}
        review["activeOcrJobs"].append({"jobId": str(index), "evidenceId": str(index), "extractions": [candidate]})
    assert not reconciliation.evaluate({"version": 1}, review)["flags"]


def test_monthly_income_never_compared_as_annual_gross(api):
    upload(api, "EMPLOYER_LETTER", ["Monthly gross income: SGD 6,500.00"])
    review = declare(api, wealthSources=[{"category": "EMPLOYMENT_INCOME", "declaredAmount": "78000", "currency": "SGD"}])
    codes = {flag["code"] for flag in review["reconciliation"]["flags"]}
    assert "UNCOMPARABLE_PERIOD" in codes and "MONETARY_MISMATCH" not in codes


def test_monthly_and_annual_gross_are_distinct_approved_facts(api):
    upload(api, "PASSPORT", ["First name: Synthetic"])
    upload(api, "PROOF_OF_ADDRESS", ["Address: 10 Synthetic Street"])
    upload(api, "EMPLOYER_LETTER", ["Monthly gross income: SGD 6,500.00", "Annual income: SGD 78,000.00"])
    review = declare(api, wealthSources=[{"category": "EMPLOYMENT_INCOME", "declaredAmount": "78000", "currency": "SGD"}])
    codes = {flag["code"] for flag in review["reconciliation"]["flags"]}
    assert not {"CONFLICTING_DOCUMENT_VALUES", "MONETARY_MISMATCH", "UNCOMPARABLE_PERIOD"} & codes
    choices = [{"candidateId": c["candidateId"], "disposition": "APPROVED", "reason": "Compared both explicit periods against original"} for j in review["activeOcrJobs"] for c in j["extractions"]]
    reply = decide(api, review, choices)
    assert reply.status_code == 200, reply.text
    incomes = [value for value in reply.json()["approvedFacts"].values() if value["fieldKey"] == "incomeAmount"]
    assert {(value["incomePeriod"], value["value"]) for value in incomes} == {("MONTHLY", "6500.00"), ("ANNUAL", "78000.00")}


@pytest.mark.parametrize("state", ["PENDING", "RUNNING", "FAILED"])
def test_accepted_optional_document_without_result_blocks_approval(api, state):
    upload(api, "PASSPORT", ["First name: Synthetic"])
    upload(api, "PROOF_OF_ADDRESS", ["Address: 10 Synthetic Street"])
    review = declare(api)
    raw = b"%PDF-1.4\n% Controlled pending original\n%%EOF"
    extra = api.post("/api/v1/clients/client-1/evidence-uploads", json={
        "documentType": "BANK_STATEMENT", "fileName": "pending.pdf",
        "fileSizeBytes": len(raw), "mimeType": "application/pdf"}).json()
    assert api.put(extra["directUploadUrl"], content=raw, headers={"Content-Type": "application/pdf"}).status_code == 200
    with db.tx() as conn:
        conn.execute("UPDATE jobs SET status=? WHERE id=?", (state, extra["jobId"]))
    review = api.get("/api/v1/clients/client-1/onboarding").json()
    decisions = [{"candidateId": c["candidateId"], "disposition": "APPROVED",
                  "reason": "Inspected controlled synthetic original"}
                 for job in review["activeOcrJobs"] for c in job["extractions"]]
    denied = decide(api, review, decisions)
    assert denied.status_code == 422 and denied.json()["detail"]["code"] == "EXTRACTION_NOT_READY"
    with db.tx() as conn:
        assert records.load(conn, "client", "client-1")["version"] == 1
        assert records.load(conn, "onboarding", "client-1")["status"] != "APPROVED"
        # A controlled completed result now permits a fresh explicit decision;
        # this test double does not claim OCR provider accuracy.
        features.execute_job(conn, jobs.get(conn, extra["jobId"]), media_result={
            "provider": "TEST_OCR_ADAPTER", "sourceSha256": hashlib.sha256(raw).hexdigest(),
            "rawText": "No mapped fields", "pages": [{"pageNumber": 1, "lines": []}]})
    current = api.get("/api/v1/clients/client-1/onboarding").json()
    assert decide(api, current, decisions).status_code == 200


@pytest.mark.parametrize("closed", ["APPROVED", "REJECTED"])
def test_late_document_result_cannot_enroll_in_closed_cycle(api, closed):
    raw = b"%PDF-1.4\n% Controlled late original\n%%EOF"
    registration = api.post("/api/v1/clients/client-1/evidence-uploads", json={
        "documentType": "BANK_STATEMENT", "fileName": "late.pdf",
        "fileSizeBytes": len(raw), "mimeType": "application/pdf"}).json()
    assert api.put(registration["directUploadUrl"], content=raw, headers={"Content-Type": "application/pdf"}).status_code == 200
    with db.tx() as conn:
        review = features.onboarding(conn, "client-1")
        review["status"] = closed
        records.save(conn, "onboarding", review, "client-1")
        version = review["reviewVersion"]
    with pytest.raises(HTTPException) as denied, db.tx() as conn:
        features.execute_job(conn, jobs.get(conn, registration["jobId"]), media_result={
            "provider": "TEST_OCR_ADAPTER", "sourceSha256": hashlib.sha256(raw).hexdigest(),
            "rawText": "No mapped fields", "pages": [{"pageNumber": 1, "lines": []}]})
    assert denied.value.status_code == 409 and denied.value.detail["code"] == "REVIEW_CLOSED"
    with db.tx() as conn:
        assert not records.list_records(conn, "ocr", "client-1")
        assert records.load(conn, "onboarding", "client-1")["reviewVersion"] == version


def test_evidence_approval_preserves_separate_manual_verification(api):
    from app import core
    api.app.include_router(core.router)
    with db.tx() as conn:
        client = records.load(conn, "client", "client-1")
        client.update(verificationStatus="UNVERIFIED", status="INACTIVE")
        records.save(conn, "client", client)
        before_version = client["version"]
    upload(api, "PASSPORT", ["First name: Synthetic"])
    upload(api, "PROOF_OF_ADDRESS", ["Address: 10 Synthetic Street"])
    review = declare(api)
    choices = [{"candidateId": c["candidateId"], "disposition": "APPROVED",
                "reason": "Inspected original candidate evidence"}
               for job in review["activeOcrJobs"] for c in job["extractions"]]
    assert decide(api, review, choices, expectedClientVersion=before_version).status_code == 200
    approved_client = api.get("/api/v1/clients/client-1").json()
    assert approved_client["verificationStatus"] == "UNVERIFIED"
    assert approved_client["status"] == "INACTIVE"
    verified = api.post("/api/v1/clients/client-1/verify", json={
        "expectedVersion": approved_client["version"], "reason": "Agent separately completed compulsory manual profile verification"})
    assert verified.status_code == 200
    assert verified.json()["verificationStatus"] == "VERIFIED" and verified.json()["status"] == "ACTIVE"
