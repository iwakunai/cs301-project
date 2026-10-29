"""Risk boundaries/provenance, not AML or country-screening acceptance."""
from datetime import date

import pytest

from app import risk

TODAY = date(2026, 10, 8)
CLIENT = {"id": "synthetic-client", "version": 3, "verificationStatus": "VERIFIED"}
ONBOARDING = {"reviewVersion": 7, "status": "APPROVED", "evidenceChecklist": [
    {"type": "PASSPORT", "isMandatory": True, "isSatisfied": True}]}


def inputs(**changes):
    return {"version": 2, "clientVersion": 3, "onboardingVersion": 7,
            "confirmedBy": "synthetic-agent", "confirmedAt": "2026-10-08T09:00:00+08:00",
            "notes": "Inspected current synthetic declaration and approved originals",
            **dict.fromkeys(risk.FACTOR_RULES, False), **changes}


@pytest.mark.parametrize("score,band", [(0, "LOW"), (1, "LOW"), (2, "MEDIUM"),
                                       (4, "MEDIUM"), (5, "HIGH"), (11, "HIGH")])
def test_example_policy_boundaries(score, band):
    assert risk.classify(score) == band


def test_explained_example_pep_ownership_and_wealth_is_six_high():
    result = risk.evaluate(CLIENT, inputs(pepIndicator=True, complexOwnership=True,
                                         multipleWealthSources=True), ONBOARDING, TODAY)
    assert result["calculatedScore"] == 6
    assert result["suggestedBand"] == "HIGH"
    assert result["nextReviewDate"] == "2026-11-07"
    assert not result["isProvisional"]
    assert {f["factorCode"] for f in result["factors"]} == {"PEP_INDICATOR", "COMPLEX_OWNERSHIP", "MULTIPLE_WEALTH_SOURCES"}


def test_absent_input_is_unknown_not_six_false_factors():
    result = risk.evaluate(CLIENT, onboarding=ONBOARDING, as_of=TODAY)
    assert result["isProvisional"]
    assert result["riskInputStatus"] == "INCOMPLETE"
    assert all(f["value"] is None for f in result["factorInputs"].values())
    assert result["missingOrStaleInputs"]


@pytest.mark.parametrize("changes", [{"clientVersion": 2}, {"onboardingVersion": 6},
    {"confirmedBy": ""}, {"notes": ""}, {"confirmedAt": "2025-01-01"},
    {"confirmedAt": "2026-10-09"}, {"confirmedAt": "invalid"}])
def test_stale_or_unconfirmed_values_are_not_trusted(changes):
    result = risk.evaluate(CLIENT, inputs(pepIndicator=True, **changes), ONBOARDING, TODAY)
    assert result["isProvisional"]
    assert result["factorInputs"]["pepIndicator"]["value"] is None
    assert result["calculatedScore"] == 0


def test_unverified_profile_does_not_make_manual_factors_trustworthy():
    result = risk.evaluate({**CLIENT, "verificationStatus": "UNVERIFIED"}, inputs(pepIndicator=True), ONBOARDING, TODAY)
    assert result["isProvisional"]
    assert result["factorInputs"]["pepIndicator"]["value"] is None


@pytest.mark.parametrize("value", ["false", "true", 0, 1, None])
def test_coercible_or_unknown_values_are_not_boolean_evidence(value):
    result = risk.evaluate(CLIENT, inputs(pepIndicator=value), ONBOARDING, TODAY)
    assert result["factorInputs"]["pepIndicator"]["value"] is None
    assert result["isProvisional"]


def test_current_absent_required_original_cannot_be_overridden_false():
    evidence = {**ONBOARDING, "evidenceChecklist": [
        {"type": "PASSPORT", "isMandatory": True, "isSatisfied": False}]}
    result = risk.evaluate(CLIENT, inputs(), evidence, TODAY)
    assert result["calculatedScore"] == 1
    assert result["factorInputs"]["missingImportantEvidence"] == {
        "value": True, "source": "CURRENT_EVIDENCE_CHECKLIST", "determinedBy": None, "determinedAt": None}


def test_same_snapshots_are_reproducible_and_version_changes_invalidate():
    original = risk.evaluate(CLIENT, inputs(), ONBOARDING, TODAY)
    assert original["inputFingerprint"] == risk.evaluate(CLIENT, inputs(), ONBOARDING, TODAY)["inputFingerprint"]
    assert original["inputFingerprint"] != risk.evaluate(CLIENT, inputs(version=3), ONBOARDING, TODAY)["inputFingerprint"]
    assert original["inputFingerprint"] != risk.evaluate(CLIENT, inputs(), {**ONBOARDING, "reviewVersion": 8}, TODAY)["inputFingerprint"]


def test_intervals_and_response_window_are_operator_configurable(monkeypatch):
    monkeypatch.setenv("KYC_REVIEW_DAYS_LOW", "60")
    monkeypatch.setenv("KYC_RESPONSE_DAYS", "21")
    assert risk.next_review_date("LOW", TODAY) == "2026-12-07"
    assert risk.response_days() == 21
    assert risk.evaluate(CLIENT, inputs(), ONBOARDING, TODAY)["intervalDays"]["LOW"] == 60


@pytest.mark.parametrize("value", ["0", "731", "garbage"])
def test_bad_interval_configuration_fails_explicitly(monkeypatch, value):
    monkeypatch.setenv("KYC_REVIEW_DAYS_LOW", value)
    with pytest.raises(ValueError):
        risk.review_intervals()


def test_bad_max_age_configuration_is_not_misreported_as_missing_input(monkeypatch):
    monkeypatch.setenv("KYC_RISK_INPUT_MAX_AGE_DAYS", "invalid")
    with pytest.raises(ValueError):
        risk.evaluate(CLIENT, inputs(), ONBOARDING, TODAY)


def test_determination_timestamp_is_aged_on_singapore_day():
    # The UTC recording is still Oct 7, but the confirmed project day is Oct 8.
    result = risk.evaluate(CLIENT, inputs(confirmedAt="2026-10-07T19:00:00+00:00"), ONBOARDING, TODAY)
    assert not result["isProvisional"]
    result = risk.evaluate(CLIENT, inputs(confirmedAt="2026-10-08T19:00:00+00:00"), ONBOARDING, TODAY)
    assert result["isProvisional"]


def test_default_policy_clock_is_explicitly_singapore(monkeypatch):
    from datetime import datetime, timezone
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 10, 7, 19, 0, tzinfo=timezone.utc).astimezone(tz)
    monkeypatch.setattr(risk, "datetime", Clock)
    assert risk.project_today() == TODAY
    assert risk.next_review_date("HIGH") == "2026-11-07"
