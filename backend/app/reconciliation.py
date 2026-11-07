"""Deterministic evidence findings, never identity/fraud certification."""
import hashlib
import re
from datetime import datetime
from decimal import Decimal

PROFILE_FIELDS = {"firstName", "lastName", "dateOfBirth", "address", "city", "state", "postalCode", "country"}
DATE_FIELDS = {"dateOfBirth", "expiryDate", "issueDate", "statementDate", "transactionDate", "employmentDate"}
MONEY_FIELDS = {"incomeAmount", "monthlyBaseSalary", "monthlyAllowance", "monthlyGrossPay", "monthlyNetPay", "portfolioValue", "propertySaleAmount", "propertyProceedsAmount", "inheritanceAmount", "companyRevenue", "companyProfit"}
FACT_FIELDS = DATE_FIELDS | MONEY_FIELDS | {"fullName", "nationality", "documentNumber", "employer", "jobTitle", "employmentStatus", "companyName", "ownerName", "ownershipPercent", "institution", "propertyDetails", "inheritanceSource", "sourceOfWealth", "sourceOfFunds"}
CANDIDATE_FIELDS = PROFILE_FIELDS | FACT_FIELDS
SOURCE_TYPES = {
    "EMPLOYMENT_INCOME": ["PAYSLIP", "EMPLOYER_LETTER"],
    "INVESTMENT_PORTFOLIO": ["BROKERAGE_STATEMENT"],
    "PROPERTY_SALE": ["PROPERTY_SALE_DOC"],
    "BUSINESS_OWNERSHIP": ["BUSINESS_OWNERSHIP_DOC", "INCORPORATION_DOC"],
    "INHERITANCE_GIFT": ["INHERITANCE_GIFT_DOC"],
    "OTHER": ["SOURCE_OF_WEALTH_DECLARATION"]}
SOURCE_MONEY = {"EMPLOYMENT_INCOME": "incomeAmount", "INVESTMENT_PORTFOLIO": "portfolioValue", "PROPERTY_SALE": "propertySaleAmount", "INHERITANCE_GIFT": "inheritanceAmount"}


def typed_value(field, value, currency=None):
    """Conservative label-bound parsing. Invalid/ambiguous values stay visible."""
    text = str(value).strip()
    if field in DATE_FIELDS:
        for pattern in ("%Y-%m-%d", "%d %B %Y", "%d %b %Y"):
            try:
                return "DATE", datetime.strptime(text, pattern).date().isoformat(), None, None
            except ValueError:
                pass
        return "DATE", None, None, "Unrecognized or ambiguous date; supply an ISO date after original review."
    if field in MONEY_FIELDS or field == "ownershipPercent":
        text = re.sub(r",\s+(?=[0-9]{3}(?:[,\.]|$))", ",", text)
        match = re.fullmatch(r"(?:(SGD|USD|EUR|GBP|AUD)\s*)?([0-9]+(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)\s*(%|million|m)?", text, re.I)
        if not match:
            return "PERCENT" if field == "ownershipPercent" else "MONEY", None, currency, "Unrecognized monetary/percentage value; review exact original."
        amount = Decimal(match[2].replace(",", ""))
        if (field in MONEY_FIELDS and match[3] == "%") or (field == "ownershipPercent" and (match[1] or (match[3] or "").lower() in {"million", "m"})):
            return "MONEY" if field in MONEY_FIELDS else "PERCENT", None, currency, "Incompatible monetary/percentage units; inspect original."
        if (match[3] or "").lower() in {"million", "m"}: amount *= 1_000_000
        if field == "ownershipPercent":
            if amount > 100: return "PERCENT", None, None, "Ownership must be between zero and 100 percent."
            return "PERCENT", format(amount.normalize(), "f"), None, None
        chosen = (match[1] or currency or "").upper()
        return "MONEY", format(amount, ".2f"), chosen or None, None if chosen else "Currency is missing; do not compare or sum currencies."
    return "TEXT", text, None, None


def comparable(field, value, currency=None):
    kind, canonical, unit, issue = typed_value(field, value, currency)
    if issue: return None
    return (kind, normalized(canonical), unit)


def checklist(declarations):
    rows = [
        {"type": "PASSPORT", "label": "Government photo ID (passport or identity card)", "acceptedTypes": ["PASSPORT", "IDENTITY_CARD"], "isMandatory": True},
        {"type": "PROOF_OF_ADDRESS", "label": "Proof of address", "acceptedTypes": ["PROOF_OF_ADDRESS"], "isMandatory": True}]
    for source in declarations.get("wealthSources", []):
        category = source["category"]
        rows.append({"type": "SOW_" + category, "category": category, "label": category.replace("_", " ").title() + " supporting evidence", "acceptedTypes": SOURCE_TYPES[category], "isMandatory": True})
    return rows


def normalized(value):
    return " ".join(str(value).strip().casefold().split())


def identify_candidates(job):
    for index, candidate in enumerate(job.get("extractions", [])):
        candidate.setdefault("candidateId", hashlib.sha256(
            f"{job['jobId']}:{job['evidenceId']}:{index}:{candidate.get('sourceSha256', '')}".encode()).hexdigest())
        candidate["evidenceId"] = job["evidenceId"]


def evaluate(client, review):
    flags = []
    declarations = review.get("structuredDeclarations", {})
    for key, label in (("sourceOfFunds", "source of funds"), ("sourceOfWealth", "source of wealth")):
        if not declarations.get(key):
            flags.append({"code": "MISSING_" + key.upper(), "message": f"Record the client's declared {label}."})
    for item in review["evidenceChecklist"]:
        if item["isMandatory"] and not item["isSatisfied"]:
            flags.append({"code": "MISSING_EVIDENCE", "message": f"Upload and inspect {item['label']}.", "fieldKey": item["type"]})
    by_field = {}
    originals = {}
    for job in review["activeOcrJobs"]:
        digest = job.get("sourceSha256")
        if digest:
            originals.setdefault(digest, set()).add(job["evidenceId"])
        identify_candidates(job)
        for candidate in job.get("extractions", []):
            field = candidate["fieldKey"]
            current = client.get(field, client.get("approvedOnboardingFacts", {}).get(field, {}).get("value", ""))
            if field == "fullName": current = f"{client.get('firstName', '')} {client.get('lastName', '')}".strip()
            candidate["currentApprovedValue"] = current
            declared = declarations.get("declaredFields", {}).get(field, current)
            candidate["declaredValue"] = declared
            candidate["isMismatch"] = bool(declared) and comparable(field, candidate["extractedValue"], candidate.get("currency")) != comparable(field, declared, candidate.get("currency"))
            # Evidence-specific dates/numbers/companies need not agree across
            # unrelated documents; only common applicant/profile facts do.
            common = field in PROFILE_FIELDS | {"fullName", "nationality"}
            key = field if common else (field, candidate.get("documentType"), candidate.get("currency"), candidate.get("incomePeriod"))
            by_field.setdefault(key, []).append(candidate)
            if candidate["isMismatch"] or candidate["isLowConfidence"]:
                flags.append({"code": "CANDIDATE_MISMATCH" if candidate["isMismatch"] else "LOW_CONFIDENCE",
                              "message": f"Inspect {candidate['fieldLabel']} against the exact original and declaration.",
                              "fieldKey": field, "candidateIds": [candidate["candidateId"]]})
            if candidate.get("parseIssue"):
                flags.append({"code": "UNPARSED_VALUE", "fieldKey": field, "candidateIds": [candidate["candidateId"]], "message": candidate["parseIssue"]})
            for reason, message in (("LAYOUT_REVIEW", "Check the field mapping against the original."),
                                    ("REPEATED_FIELD", "This field appears more than once; inspect each occurrence.")):
                if reason in candidate.get("reviewReasons", []):
                    flags.append({"code": reason, "fieldKey": field, "candidateIds": [candidate["candidateId"]], "message": message})
        # Compare only explicit labelled source text. Absence is not invented
        # evidence and OCR text is not a verified financial/legal fact.
        for key, label in (("sourceOfFunds", "source of funds"), ("sourceOfWealth", "source of wealth")):
            for line in job.get("rawText", "").splitlines():
                name, separator, value = line.partition(":")
                if separator and normalized(name) == label and declarations.get(key) and normalized(value) != normalized(declarations[key]):
                    flags.append({"code": "DECLARATION_SOURCE_MISMATCH", "fieldKey": key,
                                  "evidenceId": job["evidenceId"],
                                  "message": f"The document's labelled {label} differs from the declaration; explain the disposition."})
    for evidence_ids in originals.values():
        if len(evidence_ids) > 1:
            flags.append({"code": "DUPLICATE_DOCUMENT_BYTES", "evidenceIds": sorted(evidence_ids),
                          "message": "The same original bytes were submitted more than once; inspect whether both submissions are needed."})
    for key, candidates in by_field.items():
        field = key if isinstance(key, str) else key[0]
        if len({comparable(field, c["extractedValue"], c.get("currency")) or normalized(c["extractedValue"]) for c in candidates}) > 1:
            flags.append({"code": "CONFLICTING_DOCUMENT_VALUES", "fieldKey": field,
                          "candidateIds": [c["candidateId"] for c in candidates],
                          "message": f"Documents disagree on {field}; decide each candidate separately."})
    for source in declarations.get("wealthSources", []):
        category = source["category"]
        relevant = [c for job in review["activeOcrJobs"] for c in job.get("extractions", []) if c.get("documentType") in SOURCE_TYPES[category]]
        for field, declared in ((SOURCE_MONEY.get(category), source.get("declaredAmount")), ("ownerName", source.get("ownerName")), ("ownershipPercent", source.get("ownershipPercent"))):
            if not field or declared is None: continue
            matches = [c for c in relevant if c["fieldKey"] == field]
            if category == "EMPLOYMENT_INCOME" and any(c.get("incomePeriod") == "ANNUAL" for c in matches):
                matches = [c for c in matches if c.get("incomePeriod") == "ANNUAL"]
            if not matches:
                flags.append({"code": "MISSING_FIELD", "fieldKey": field, "category": category, "message": f"No labelled {field} extracted for {category}; inspect or request evidence."})
            for candidate in matches:
                if category == "EMPLOYMENT_INCOME" and field == "incomeAmount" and candidate.get("incomePeriod") != "ANNUAL":
                    flags.append({"code": "UNCOMPARABLE_PERIOD", "fieldKey": field, "category": category, "candidateIds": [candidate["candidateId"]], "message": "Declared employment amount is annual gross income; evidence period is different or ambiguous. Do not compare monthly/net income as annual gross."})
                    continue
                actual = comparable(field, candidate["extractedValue"], candidate.get("currency"))
                expected = comparable(field, declared, source.get("currency"))
                if not actual or not expected:
                    code = "UNCOMPARABLE_VALUE"
                elif field in MONEY_FIELDS and actual[2] != expected[2]:
                    code = "CURRENCY_MISMATCH"
                elif actual == expected: continue
                else: code = "MONETARY_MISMATCH" if field in MONEY_FIELDS else "OWNERSHIP_MISMATCH"
                flags.append({"code": code, "fieldKey": field, "category": category, "candidateIds": [candidate["candidateId"]], "message": f"Compare declared {declared} {source.get('currency', '')} with the source {candidate['extractedValue']}; Agent must resolve."})
    return {"policyVersion": "LOCAL-RECONCILIATION-2026.2", "inputClientVersion": client["version"],
            "flags": flags, "notice": "Deterministic review findings, not document authenticity or fraud detection."}
