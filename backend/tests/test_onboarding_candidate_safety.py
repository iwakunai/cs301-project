"""Synthetic OCR geometry and transactional approval regressions; no provider calls."""
import pytest

from app import db, media, records, reconciliation
from test_features import api  # noqa: F401
from test_reconciliation import upload, declare, decide


def line(text, *, left=10, top=10, width=300, height=20, confidence=95, identity="line"):
    return {"text": text, "confidencePercent": confidence, "blockId": identity,
            "boundingBox": {"left": left, "top": top, "width": width, "height": height}}


def mapped(lines, *, forms=(), pages=None):
    return media.mapped_candidates({"pages": pages or [{"pageNumber": 1, "lines": lines, "formLines": list(forms)}]},
        {"firstName": "Caleb", "lastName": "Tan"},
        {"documentType": "PROOF_OF_ADDRESS", "sha256": "a" * 64, "acceptedVersion": "original-version"})


@pytest.mark.parametrize("value", [
    line("Mock utility statement TEST ONLY", top=850),
    line("Other column heading", left=650, top=40),
    line("Heading above the label", top=0, height=8),
    line("Large heading", top=40, height=55),
    line("Another label: different", top=40, width=0),
])
def test_blank_account_holder_does_not_borrow_unrelated_text(value):
    assert mapped([line("Account holder:"), value]) == []


def test_nearby_vertical_value_retains_both_blocks_and_real_confidence():
    result = mapped([line("Account holder:", width=130, identity="label"),
                     line("Caleb Tan", top=40, width=100, confidence=97, identity="value")])
    assert len(result) == 1
    candidate = result[0]
    assert candidate["extractedValue"] == "Caleb Tan"
    assert candidate["sourceBlockIds"] == ["label", "value"]
    assert candidate["sourceQuote"] == "Account holder:\nCaleb Tan"
    assert candidate["boundingBox"]["height"] == 50
    assert candidate["confidencePercent"] == 95 and not candidate["isLowConfidence"]
    assert candidate["reviewReasons"] == ["LAYOUT_REVIEW"]


def test_no_pairing_across_pages_or_form_line_boundary():
    assert mapped([], pages=[{"pageNumber": 1, "lines": [line("Account holder:")]},
                            {"pageNumber": 2, "lines": [line("Caleb Tan", top=40)]}]) == []
    assert mapped([line("Caleb Tan", top=40)], forms=[line("Account holder:")]) == []


def test_explicit_form_pair_is_preferred_only_for_the_same_source_occurrence():
    form = {**line("Account holder: Caleb Tan"), "sourceBlockIds": ["key", "value"]}
    result = mapped([line("Account holder: Caleb Tan"),
                     line("Account holder: Caleb Tan", top=850, identity="separate")], forms=[form])
    assert len(result) == 2
    assert result[0]["sourceBlockIds"] == ["key", "value"]
    assert result[1]["sourceBlockIds"] == ["separate"]
    assert all(c["reviewReasons"] == ["REPEATED_FIELD"] and not c["isLowConfidence"] for c in result)


@pytest.mark.parametrize("other,reason", [("CALEB TAN", "REPEATED_FIELD"),
                                        ("Mock utility statement TEST ONLY", "CONFLICTING_VALUES")])
def test_repeated_or_conflicting_names_do_not_lower_recognition_confidence(other, reason):
    result = mapped([line("Account holder: Caleb Tan"), line("Account holder: " + other, top=50)])
    assert len(result) == 2
    assert all(c["confidencePercent"] == 95 and not c["isLowConfidence"] for c in result)
    assert all(c["reviewReasons"] == [reason] and c["disposition"] == "PENDING_REVIEW" for c in result)
    review = {"structuredDeclarations": {}, "evidenceChecklist": [], "activeOcrJobs": [
        {"jobId": "synthetic-job", "evidenceId": "synthetic-original", "extractions": result}]}
    flags = reconciliation.evaluate({"firstName": "Caleb", "lastName": "Tan", "version": 1}, review)["flags"]
    assert not any(f["code"] == "LOW_CONFIDENCE" for f in flags)
    assert not result[0]["isMismatch"]
    if reason == "CONFLICTING_VALUES":
        assert result[1]["isMismatch"]
        assert any(f["code"] == "CONFLICTING_DOCUMENT_VALUES" for f in flags)


def test_real_low_score_and_parse_issue_have_independent_reasons():
    result = mapped([line("First name: Caleb", confidence=74), line("Expiry date: 04/05/2031", top=50)])
    assert result[0]["reviewReasons"] == ["LOW_OCR_CONFIDENCE"]
    assert result[0]["confidencePercent"] == 74 and result[0]["isLowConfidence"]
    assert result[1]["reviewReasons"] == ["PARSE_ISSUE"]
    assert result[1]["parseIssue"] and not result[1]["isLowConfidence"]


def test_applicant_name_conflict_does_not_contaminate_ownership_percentage_reason():
    result = media.mapped_candidates({"pages": [{"pageNumber": 1, "lines": [
        line("Owner: Another Person"), line("Caleb Tan 100 60%", top=50)]}]},
        {"firstName": "Caleb", "lastName": "Tan"},
        {"documentType": "BUSINESS_OWNERSHIP_DOC", "sha256": "b" * 64, "acceptedVersion": "v1"})
    percent = next(c for c in result if c["fieldKey"] == "ownershipPercent")
    assert percent["reviewReasons"] == ["LAYOUT_REVIEW"]
    assert all("CONFLICTING_VALUES" in c["reviewReasons"] for c in result if c["fieldKey"] == "ownerName")


def test_reading_legacy_candidate_does_not_invent_reasons_or_rewrite_it(api):
    original = upload(api, "PASSPORT", ["First name: Synthetic"])
    with db.tx() as conn:
        job = records.load(conn, "ocr", original["jobId"])
        job["extractions"][0].pop("reviewReasons")
        job["extractions"][0]["isLowConfidence"] = True
        records.save(conn, "ocr", job, "client-1", expected=job["version"])
        before = records.load(conn, "ocr", original["jobId"])
    view = api.get("/api/v1/clients/client-1/onboarding").json()["activeOcrJobs"][0]["extractions"][0]
    assert "reviewReasons" not in view and view["isLowConfidence"] and view["confidencePercent"] == 93
    with db.tx() as conn:
        assert records.load(conn, "ocr", original["jobId"]) == before


@pytest.mark.parametrize("currencies", [("SGD", "USD"), ("USD", "SGD")])
def test_approval_refuses_equal_numbers_in_different_currencies_atomically(api, currencies):
    upload(api, "PASSPORT", ["First name: Synthetic"])
    upload(api, "PROOF_OF_ADDRESS", ["Address: 10 Synthetic Street"])
    original = upload(api, "PROPERTY_SALE_DOC", [f"Sale amount: {currency} 100.00" for currency in currencies])
    review = declare(api)
    candidates = [c for job in review["activeOcrJobs"] for c in job["extractions"]]
    choices = [{"candidateId": c["candidateId"], "disposition": "APPROVED", "reason": "Inspected synthetic original"}
               for c in candidates]
    response = decide(api, review, choices)
    assert response.status_code == 422 and response.json()["detail"]["code"] == "CONFLICTING_CANDIDATES"
    with db.tx() as conn:
        assert records.load(conn, "client", "client-1").get("approvedOnboardingFacts") is None
        assert all(c["disposition"] == "PENDING_REVIEW" for c in records.load(conn, "ocr", original["jobId"])["extractions"])
    assert api.get("/api/v1/clients/client-1/onboarding").json()["reviewVersion"] == review["reviewVersion"]
    reject_id = next(c["candidateId"] for c in candidates if c.get("currency") == currencies[1])
    next(c for c in choices if c["candidateId"] == reject_id)["disposition"] = "REJECTED"
    response = decide(api, review, choices)
    assert response.status_code == 200, response.text
    fact = next(f for f in response.json()["approvedFacts"].values() if f["fieldKey"] == "propertySaleAmount")
    assert (fact["value"], fact["currency"]) == ("100.00", currencies[0])


def test_equivalent_same_currency_values_still_approve_and_reasons_are_public(api):
    upload(api, "PASSPORT", ["First name: Synthetic"])
    upload(api, "PROOF_OF_ADDRESS", ["Address: 10 Synthetic Street"])
    upload(api, "PROPERTY_SALE_DOC", ["Sale amount: SGD 100", "Sale amount: SGD 100.00"])
    review = declare(api)
    candidates = [c for job in review["activeOcrJobs"] for c in job["extractions"]]
    money = [c for c in candidates if c["fieldKey"] == "propertySaleAmount"]
    assert all(c["reviewReasons"] == ["REPEATED_FIELD"] and not c["isLowConfidence"] for c in money)
    assert all("sourceBlockIds" not in c and "sourceSha256" not in c for c in candidates)
    response = decide(api, review, [{"candidateId": c["candidateId"], "disposition": "APPROVED",
                                   "reason": "Equivalent printed amounts inspected"} for c in candidates])
    assert response.status_code == 200, response.text
    fact = next(f for f in response.json()["approvedFacts"].values() if f["fieldKey"] == "propertySaleAmount")
    assert (fact["value"], fact["currency"]) == ("100.00", "SGD")
