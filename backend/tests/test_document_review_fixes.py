"""Bounded document regressions with synthetic records/provider relationships only."""
import copy
import hashlib
from pathlib import Path
import shutil
import pytest

from app import db, features, media, records
from app.auth import current_user
from app.aws.providers import _ocr_relationship_lines
from test_features import api  # noqa: F401
from test_reconciliation import upload, declare, decide


def test_failed_document_advice_uses_available_review_actions(api):
    with db.tx() as conn:
        result = features.ocr_view(conn, {"jobId": "failed", "clientId": "client-1", "status": "FAILED",
                                         "error": "PRIVATE_PROVIDER_ERROR", "extractions": []})
    assert "reject this review and open a new cycle" in result["errorMessage"]
    assert "retry" not in result["errorMessage"].lower()
    assert "PRIVATE_PROVIDER_ERROR" not in str(result)


def test_previous_originals_and_decisions_remain_read_only_and_scoped(api):
    identity = upload(api, "PASSPORT", ["Date of birth: 1990-01-01"])
    upload(api, "PROOF_OF_ADDRESS", ["Address: 10 Synthetic Street"])
    review = declare(api)
    decisions = [{"candidateId": c["candidateId"], "disposition": "APPROVED", "reason": "Compared the exact original"}
                 for job in review["activeOcrJobs"] for c in job["extractions"]]
    approved = decide(api, review, decisions)
    assert approved.status_code == 200, approved.text
    reopened = api.post("/api/v1/clients/client-1/onboarding/reopen", json={
        "reason": "New periodic evidence requested", "expectedVersion": approved.json()["reviewVersion"]})
    assert reopened.status_code == 200, reopened.text
    with db.tx() as conn:
        before = copy.deepcopy(records.list_records(conn, "evidence", "client-1"))
        review_before = copy.deepcopy(records.load(conn, "onboarding", "client-1"))
    history = api.get("/api/v1/clients/client-1/onboarding/history").json()
    assert len(history["items"]) == 2
    assert {item["reviewCycle"] for item in history["items"]} == {1}
    assert {item["decision"] for item in history["decisions"]} == {"APPROVED", "REOPENED"}
    assert not any(key in str(history) for key in ("sourceSha256", "actorId", "s3Key", "excludedEvidenceIds"))
    old_job = api.get(f"/api/v1/clients/client-1/document-jobs/{identity['jobId']}").json()
    assert old_job["extractions"][0]["disposition"] == "APPROVED"
    assert old_job["extractions"][0]["decisionReason"] == "Compared the exact original"
    access = api.get(f"/api/v1/evidence/{identity['evidenceId']}/access")
    assert access.status_code == 200
    original = api.get(access.json()["accessUrl"])
    assert original.content == b"%PDF-1.4\n% Synthetic domain-test original\n%%EOF"
    current = api.get("/api/v1/clients/client-1/onboarding").json()
    assert current["activeOcrJobs"] == []
    assert not any(item["isSatisfied"] for item in current["evidenceChecklist"])
    assert api.get("/api/v1/clients/client-2/onboarding/history").status_code == 403
    api.app.dependency_overrides[current_user] = lambda: {"id": "admin", "role": "ADMIN", "status": "ACTIVE"}
    assert api.get("/api/v1/clients/client-1/onboarding/history").status_code == 403
    with db.tx() as conn:
        assert records.list_records(conn, "evidence", "client-1") == before
        assert records.load(conn, "onboarding", "client-1") == review_before
    api.app.dependency_overrides[current_user] = lambda: {"id": "agent-1", "role": "AGENT", "status": "ACTIVE"}
    with db.tx() as conn:
        client = records.load(conn, "client", "client-1")
        client["assignedAgentId"] = "agent-2"
        records.save(conn, "client", client, "client-1", client["version"])
    assert api.get("/api/v1/clients/client-1/onboarding/history").status_code == 403
    assert api.get(access.json()["accessUrl"]).status_code == 403


def test_legacy_history_is_not_assigned_a_guessed_cycle_and_is_paged(api):
    with db.tx() as conn:
        review = features.onboarding(conn, "client-1")
        excluded = []
        for i in range(23):
            identity = f"old-{i:02}"
            excluded.append(identity)
            records.save(conn, "evidence", {"id": identity, "clientId": "client-1", "fileName": identity + ".pdf",
                "documentType": "PASSPORT", "kind": "DOCUMENT", "uploadStatus": "UPLOADED", "sha256": "a" * 64,
                "uploadedAt": "2026-10-01T00:00:00Z"}, "client-1")
        review.update(reviewCycle=4, excludedEvidenceIds=excluded)
        features.save_review(conn, "onboarding", review, "client-1", review["reviewVersion"])
    replies = [api.get(f"/api/v1/clients/client-1/onboarding/history?page={i}").json() for i in [1, 2, 3]]
    assert [len(r["items"]) for r in replies] == [10, 10, 3]
    assert [r["hasMore"] for r in replies] == [True, True, False]
    assert len({item["evidenceId"] for r in replies for item in r["items"]}) == 23
    assert all(item["reviewCycle"] is None for r in replies for item in r["items"])
    assert api.get("/api/v1/clients/client-1/onboarding/history?page=0").status_code == 422


def payslip_page(*, monthly=True, reverse=False):
    """Exact reported specimen amounts, represented as explicit Textract CELL links."""
    blocks = {}
    rows = [["Item", "Earnings (SGD)", "Deduction (SGD)"], ["Basic salary", "6,000.00", ""],
            ["Fixed allowance", "500.00", ""], ["Employee contribution", "", "900.00"], ["Total", "6,500.00", "900.00"]]
    ids = []
    for row_index, row in enumerate(rows, 1):
        if reverse:
            row = [row[0], row[2], row[1]]
        for column, text in enumerate(row, 1):
            cell_id, word_id = f"c{row_index}-{column}", f"w{row_index}-{column}"
            blocks[word_id] = {"Id": word_id, "BlockType": "WORD", "Text": text}
            blocks[cell_id] = {"Id": cell_id, "BlockType": "CELL", "Page": 1, "RowIndex": row_index,
                "ColumnIndex": column, "Confidence": 97, "Geometry": {"BoundingBox": {
                    "Left": .1 + column * .15, "Top": .2 + row_index * .04, "Width": .14, "Height": .035}},
                "Relationships": [{"Type": "CHILD", "Ids": [word_id]}]}
            ids.append(cell_id)
    blocks['table'] = {"Id": "table", "BlockType": "TABLE", "Relationships": [{"Type": "CHILD", "Ids": ids}]}
    page = {"pageNumber": 1, "width": 1000, "height": 1400, "text": ("MONTHLY" if monthly else "WEEKLY") + " PAYSLIP Currency: SGD",
            "lines": [{"text": "Net pay: SGD 5,600.00", "confidencePercent": 98,
                       "boundingBox": {"left": 10, "top": 100, "width": 200, "height": 20}}]}
    _ocr_relationship_lines(blocks, {1: page})
    return page


def test_payslip_earnings_cells_preserve_reported_values_period_and_source():
    for reverse in [False, True]:
        candidates = media.mapped_candidates({"pages": [payslip_page(reverse=reverse)]}, {},
            {"documentType": "PAYSLIP", "sha256": "b" * 64, "acceptedVersion": 1})
        amounts = {c["fieldKey"]: (c["normalizedValue"], c["currency"], c["incomePeriod"]) for c in candidates}
        assert amounts == {"monthlyBaseSalary": ("6000.00", "SGD", "MONTHLY"),
            "monthlyAllowance": ("500.00", "SGD", "MONTHLY"), "monthlyGrossPay": ("6500.00", "SGD", "MONTHLY"),
            "monthlyNetPay": ("5600.00", "SGD", "MONTHLY")}
        gross = next(c for c in candidates if c["fieldKey"] == "monthlyGrossPay")
        assert "Earnings (SGD)" in gross["sourceQuote"] and "900.00" in gross["sourceQuote"]
        assert gross["sourceBlockIds"] and gross["sourceSha256"] == "b" * 64
        assert gross["disposition"] == "PENDING_REVIEW" and not gross["isLowConfidence"]
        assert gross["confidencePercent"] == 97 and "LAYOUT_REVIEW" in gross["reviewReasons"]
        assert "incomeAmount" not in amounts  # Annual income was never printed or calculated.


def test_ambiguous_or_non_monthly_tables_do_not_become_monthly_income():
    evidence = {"documentType": "PAYSLIP", "sha256": "c" * 64, "acceptedVersion": 1}
    weekly = media.mapped_candidates({"pages": [payslip_page(monthly=False)]}, {}, evidence)
    assert not any(c["fieldKey"] in {"monthlyGrossPay", "monthlyAllowance"} for c in weekly)
    page = payslip_page()
    page["tableLines"][0]["cells"][2]["text"] = "Earnings (SGD)"
    assert media.payslip_earnings_lines(page) == []
    other = media.mapped_candidates({"pages": [payslip_page()]}, {}, {**evidence, "documentType": "BANK_STATEMENT"})
    assert not any(c["fieldKey"] in {"monthlyGrossPay", "monthlyAllowance"} for c in other)


@pytest.mark.skipif(not shutil.which("tesseract"), reason="Native Tesseract required; also checked in isolated media container")
def test_real_reported_payslip_maps_basic_allowance_gross_and_net_without_annual_invention():
    specimen = Path(__file__).resolve().parents[2] / "Scrooge-CRM-Demo-Pack/01-client-documents/CL-2026-0204-Amelia-Tan/04-payslip.png"
    result = media.document(specimen, "image/png")
    candidates = media.mapped_candidates(result, {}, {"documentType": "PAYSLIP", "acceptedVersion": 1,
        "sha256": hashlib.sha256(specimen.read_bytes()).hexdigest()})
    amounts = {c["fieldKey"]: c["normalizedValue"] for c in candidates}
    assert {key: amounts.get(key) for key in ("monthlyBaseSalary", "monthlyAllowance", "monthlyGrossPay", "monthlyNetPay")} == {
        "monthlyBaseSalary": "6000.00", "monthlyAllowance": "500.00", "monthlyGrossPay": "6500.00", "monthlyNetPay": "5600.00"}
    assert "incomeAmount" not in amounts
