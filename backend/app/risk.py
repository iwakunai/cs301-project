"""Explainable student-prototype risk suggestions, never automated compliance.

Inputs are explicit Agent determinations with source/version provenance. OCR or
AI output is not a determination; unknown does not mean false. HTTP ownership,
optimistic locking, confirmation and audit remain the Core adapter's concerns.
"""
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import os

POLICY_VERSION = "LOCAL-PROTOTYPE-2026.2"
FACTOR_RULES = {
    "pepIndicator": ("PEP_INDICATOR", "Agent-confirmed PEP indicator", 3),
    "highRiskGeography": ("HIGH_RISK_GEOGRAPHY", "Agent-confirmed high-risk geography", 2),
    "complexOwnership": ("COMPLEX_OWNERSHIP", "Agent-confirmed complex ownership structure", 2),
    "multipleWealthSources": ("MULTIPLE_WEALTH_SOURCES", "Agent-confirmed multiple or complex wealth sources", 1),
    "materialUnresolvedDiscrepancy": ("MATERIAL_UNRESOLVED_DISCREPANCY", "Agent-confirmed material unresolved wealth discrepancy", 2),
    "missingImportantEvidence": ("MISSING_IMPORTANT_EVIDENCE", "Important required evidence is missing", 1),
}
DEFAULT_INTERVALS = {"LOW": 180, "MEDIUM": 90, "HIGH": 30}
PROJECT_TIMEZONE = timezone(timedelta(hours=8))


def project_today():
    """Singapore policy day, independent of Docker/AWS host timezone."""
    return datetime.now(PROJECT_TIMEZONE).date()


def configured_days(name, default):
    """Bad operator configuration fails explicitly instead of changing policy."""
    value = int(os.getenv(name, str(default)))
    if not 1 <= value <= 730:
        raise ValueError(f"{name} must be between 1 and 730 days")
    return value


def review_intervals():
    return {band: configured_days(f"KYC_REVIEW_DAYS_{band}", days)
            for band, days in DEFAULT_INTERVALS.items()}


def response_days():
    return configured_days("KYC_RESPONSE_DAYS", 14)


def next_review_date(band, as_of=None):
    return ((as_of or project_today()) + timedelta(days=review_intervals()[band])).isoformat()


def classify(score):
    return "HIGH" if score >= 5 else "MEDIUM" if score >= 2 else "LOW"


def _snapshot(inputs, client, onboarding, today):
    reasons = []
    max_age = configured_days("KYC_RISK_INPUT_MAX_AGE_DAYS", 180)
    if client.get("verificationStatus") != "VERIFIED":
        reasons.append("Client information has not been Agent verified")
    if not inputs.get("confirmedBy") or len(str(inputs.get("notes", "")).strip()) < 5:
        reasons.append("Agent factor determination and evidence notes are missing")
    if inputs.get("clientVersion") != client.get("version"):
        reasons.append("Risk factors reference a missing or earlier client version")
    if onboarding is not None and inputs.get("onboardingVersion") != onboarding.get("reviewVersion"):
        reasons.append("Risk factors reference a missing or earlier onboarding version")
    try:
        parsed = datetime.fromisoformat(inputs["confirmedAt"].replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        stamp = parsed.astimezone(PROJECT_TIMEZONE).date()
        age = (today - stamp).days
        if age < 0 or age > max_age:
            reasons.append("Agent factor determination is future-dated or stale")
    except (KeyError, TypeError, ValueError, AttributeError):
        reasons.append("Agent factor determination date is missing or invalid")
    return reasons


def evaluate(client, risk_inputs=None, onboarding=None, as_of=None):
    """Return a proposal with known score, factor provenance and missing inputs.

    Every manual factor needs a literal bool plus current Agent provenance.
    Missing configured checklist originals can establish the missing-evidence
    factor, but their presence cannot establish verified completeness. Nothing
    infers PEP/country/ownership risk from a name, nationality, AI or raw OCR.
    """
    today = as_of or project_today()
    inputs = risk_inputs or {}
    missing = _snapshot(inputs, client, onboarding, today)
    provenance_valid = not missing
    factors, factor_inputs = [], {}
    for key, (code, label, weight) in FACTOR_RULES.items():
        raw = inputs.get(key)
        value = raw if provenance_valid and type(raw) is bool else None
        source = "AGENT_DETERMINATION"
        if key == "missingImportantEvidence" and onboarding is not None:
            missing_documents = [item.get("type", "UNSPECIFIED")
                                 for item in onboarding.get("evidenceChecklist", [])
                                 if item.get("isMandatory") and not item.get("isSatisfied")]
            if missing_documents:
                # Known absent originals cannot be overridden to false by a UI.
                value, source = True, "CURRENT_EVIDENCE_CHECKLIST"
        factor_inputs[key] = {"value": value, "source": source,
                              "determinedBy": inputs.get("confirmedBy") if source == "AGENT_DETERMINATION" else None,
                              "determinedAt": inputs.get("confirmedAt") if source == "AGENT_DETERMINATION" else None}
        if value is None:
            missing.append(f"{label}: unknown; record a current Agent determination")
        elif value:
            factors.append({"factorCode": code, "description": label,
                            "impact": "HIGH" if weight >= 3 else "MEDIUM" if weight == 2 else "LOW",
                            "scoreContribution": weight, "inputKey": key, "source": source})
    score = sum(factor["scoreContribution"] for factor in factors)
    band = classify(score)
    intervals = review_intervals()
    source_versions = {"clientVersion": client.get("version"),
                       "onboardingVersion": onboarding.get("reviewVersion") if onboarding is not None else None,
                       "riskInputVersion": inputs.get("version")}
    snapshot = {"policyVersion": POLICY_VERSION, "sourceVersions": source_versions,
                "factorInputs": factor_inputs, "intervalDays": intervals,
                "inputMaxAgeDays": configured_days("KYC_RISK_INPUT_MAX_AGE_DAYS", 180)}
    fingerprint = hashlib.sha256(json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {"clientId": client["id"], "policyVersion": POLICY_VERSION,
            "inputClientVersion": client["version"], "inputOnboardingVersion": source_versions["onboardingVersion"],
            "riskInputVersion": inputs.get("version"), "inputFingerprint": fingerprint,
            "calculatedScore": score, "scoreMaximum": sum(rule[2] for rule in FACTOR_RULES.values()),
            "suggestedBand": band, "factors": factors, "factorInputs": factor_inputs,
            "missingOrStaleInputs": missing, "isProvisional": bool(missing),
            "riskInputStatus": "INCOMPLETE" if missing else "CURRENT",
            "isConfirmedByStaff": False, "intervalDays": intervals,
            "nextReviewDate": (today + timedelta(days=intervals[band])).isoformat(),
            "notice": "Prototype assumptions, not regulatory scoring, screening or fraud detection. "
                      "A provisional band is based on known factors only; unknown factors are not negative findings."}
