"""Explicit evidence projections hide internal lineage without altering storage."""
import json

from app import db, features, records
from test_features import api
from test_reconciliation import upload, declare, decide


PRIVATE_KEYS = {"recordedBy", "reviewedBy", "sourceSha256", "sourceVersion", "provider", "model",
    "fixtureOnly", "rawError", "diagnostics", "internalFutureField", "reconciliationAcknowledgement",
    "excludedEvidenceIds"}


def assert_no_private_fields(value):
    if isinstance(value, dict):
        assert PRIVATE_KEYS.isdisjoint(value), PRIVATE_KEYS.intersection(value)
        for child in value.values():
            assert_no_private_fields(child)
    elif isinstance(value, list):
        for child in value:
            assert_no_private_fields(child)


def add_internal_fields():
    with db.tx() as conn:
        for job in records.list_records(conn, "ocr", "client-1"):
            job["internalFutureField"] = "private-job-sentinel"
            for candidate in job["extractions"]:
                candidate.update(internalFutureField="private-candidate-sentinel", reviewedBy="agent-1",
                    diagnostics={"actorId": "private-debug-principal"})
            records.save(conn, "ocr", job, client_id="client-1", expected=job["version"])
        review = records.load(conn, "onboarding", "client-1")
        review["internalFutureField"] = "private-review-sentinel"
        review["structuredDeclarations"]["internalFutureField"] = "private-declaration-sentinel"
        review["structuredDeclarations"]["declaredFields"]["internalFutureField"] = "private-declared-value"
        for source in review["structuredDeclarations"].get("wealthSources", []):
            source["internalFutureField"] = "private-wealth-sentinel"
        records.save(conn, "onboarding", review, "client-1", expected=review["version"])


def test_document_and_onboarding_reads_mutations_minimize_nested_fields(api):
    passport = upload(api, "PASSPORT", ["Date of birth: 15 April 1990", "Nationality: Meridian",
        "Passport number: DEMO-P-001", "Expiry date: 2031-04-15"])
    upload(api, "PROOF_OF_ADDRESS", ["Address: 10 Synthetic Street"])
    declared = declare(api, declaredFields={"address": "10 Synthetic Street"})
    assert_no_private_fields(declared)
    with db.tx() as conn:
        assert records.load(conn, "onboarding", "client-1")["structuredDeclarations"]["recordedBy"] == "agent-1"
    add_internal_fields()
    before = api.get("/api/v1/clients/client-1/onboarding")
    assert before.status_code == 200, before.text
    review = before.json()
    assert_no_private_fields(review)
    assert "version" not in review and "id" not in review
    assert review["structuredDeclarations"]["declaredFields"]["address"] == "10 Synthetic Street"
    job_reply = api.get(f"/api/v1/clients/client-1/document-jobs/{passport['jobId']}")
    assert job_reply.status_code == 200, job_reply.text
    job = job_reply.json()
    assert_no_private_fields(job)
    assert "version" not in job
    assert job["fileName"] == "synthetic.pdf" and job["rawText"]
    assert all(row["candidateId"] and row["evidenceId"] for row in job["extractions"])
    assert all(row["sourceQuote"] and row["pageNumber"] for row in job["extractions"])
    with db.tx() as conn:
        stored_before = records.load(conn, "onboarding", "client-1")
        jobs_before = records.list_records(conn, "ocr", "client-1")
    # Public GET/projection must not delete ownership or original binding fields.
    api.get("/api/v1/clients/client-1/onboarding")
    with db.tx() as conn:
        assert records.load(conn, "onboarding", "client-1") == stored_before
        assert records.list_records(conn, "ocr", "client-1") == jobs_before
    decisions = [{"candidateId": row["candidateId"], "disposition": "APPROVED",
        "reason": "Inspected exact synthetic original"}
        for item in review["activeOcrJobs"] for row in item["extractions"]]
    approved = decide(api, review, decisions)
    assert approved.status_code == 200, approved.text
    assert_no_private_fields(approved.json())
    assert approved.json()["status"] == "APPROVED"
    assert any(fact["value"] == "DEMO-P-001" for fact in approved.json()["approvedFacts"].values())
    with db.tx() as conn:
        saved = records.load(conn, "onboarding", "client-1")
        assert saved["structuredDeclarations"]["recordedBy"] == "agent-1"
        assert saved["reconciliationAcknowledgement"]["reviewedBy"] == "agent-1"
        assert saved["internalFutureField"] == "private-review-sentinel"
        assert all(fact["reviewedBy"] == "agent-1" and fact["sourceVersion"] == 1
            and len(fact["sourceSha256"]) == 64 for fact in saved["approvedFacts"].values())
        assert all(row["reviewedBy"] == "agent-1" and row["sourceVersion"] == 1
            and row["internalFutureField"] == "private-candidate-sentinel"
            for item in records.list_records(conn, "ocr", "client-1") for row in item["extractions"])
        assert records.load(conn, "client", "client-1")["assignedAgentId"] == "agent-1"
        assert records.list_records(conn, "decision", "client-1")[0]["actorId"] == "agent-1"
    after = api.get("/api/v1/clients/client-1/onboarding")
    assert after.status_code == 200
    assert_no_private_fields(after.json())


def test_onboarding_allowlists_checklists_wealth_and_facts_without_mutation(api):
    # Future stored properties are denied even inside current business structures.
    base = {"clientId": "client-1", "reviewVersion": 3, "status": "APPROVED",
        "internalFutureField": "private-top", "evidenceChecklist": [{"type": "PASSPORT", "label": "ID",
            "isMandatory": True, "isSatisfied": True, "evidenceId": "original-1", "internalFutureField": "private-checklist"}],
        "activeOcrJobs": [], "structuredDeclarations": {"sourceOfFunds": "Salary", "sourceOfWealth": "Savings",
            "recordedBy": "agent-1", "wealthSources": [{"category": "EMPLOYMENT_INCOME", "currency": "SGD",
                "declaredAmount": "123.45", "internalFutureField": "private-wealth"}]},
        "approvedFacts": {"income": {"fieldKey": "incomeAmount", "value": "123.45", "valueType": "MONEY",
            "currency": "SGD", "evidenceId": "original-1", "candidateId": "candidate-1", "reviewedBy": "agent-1",
            "sourceVersion": 1, "sourceSha256": "private-digest", "internalFutureField": "private-fact"}},
        "approvedWealthSources": [{"category": "EMPLOYMENT_INCOME", "declaredAmount": "123.45", "recordedBy": "agent-1"}],
        "reconciliation": {"inputClientVersion": 8, "internalFutureField": "private-reconciliation",
            "flags": [{"code": "LOW_CONFIDENCE", "message": "Review amount", "candidateIds": ["candidate-1"], "internalFutureField": "private-flag"}]}}
    original = json.dumps(base, sort_keys=True)
    with db.tx() as conn:
        result = features.onboarding_view(conn, base)
    assert_no_private_fields(result)
    assert json.dumps(base, sort_keys=True) == original
    assert result["structuredDeclarations"]["wealthSources"][0]["declaredAmount"] == "123.45"
    assert result["approvedFacts"]["income"]["evidenceId"] == "original-1"
    assert result["reconciliation"]["flags"][0]["candidateIds"] == ["candidate-1"]
