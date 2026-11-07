"""Real local media providers. Private bytes stay local; model weights are cached.

Executed in a bounded child process so decoding/inference never holds SQL locks.
OCR field mapping is deliberately narrow: labelled lines, never client projection.
"""
import csv
import hashlib
import io
import json
import math
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import warnings
import wave

MAX_PAGES = 10
MAX_PIXELS = 20_000_000
MAX_TEXT = 64_000
MAX_AUDIO_SECONDS = 600
FIELD_LABELS = {"first name": "firstName", "given name": "firstName", "given names": "firstName",
                "last name": "lastName", "surname": "lastName", "address": "address",
                "city": "city", "state": "state", "postal code": "postalCode",
                "postcode": "postalCode", "country": "country",
                "full name": "fullName", "account holder": "fullName", "beneficiary": "fullName",
                "date of birth": "dateOfBirth", "birth date": "dateOfBirth", "nationality": "nationality",
                "passport number": "documentNumber", "document number": "documentNumber", "id number": "documentNumber",
                "expiry date": "expiryDate", "date of expiry": "expiryDate", "issue date": "issueDate", "bill date": "issueDate",
                "employer": "employer", "job title": "jobTitle", "employment status": "employmentStatus", "employment": "employmentStatus",
                "employment date": "employmentDate", "annual income": "incomeAmount", "gross income": "incomeAmount",
                "monthly gross income": "incomeAmount", "basic salary": "monthlyBaseSalary", "net pay": "monthlyNetPay",
                "monthly allowance": "monthlyAllowance", "monthly gross pay": "monthlyGrossPay",
                "portfolio value": "portfolioValue", "investment value": "portfolioValue", "institution": "institution",
                "statement date": "statementDate", "sale price": "propertySaleAmount", "sale amount": "propertySaleAmount",
                "net proceeds": "propertyProceedsAmount", "transaction date": "transactionDate", "completion date": "transactionDate",
                "property details": "propertyDetails", "property address": "propertyDetails",
                "company name": "companyName", "shareholder": "ownerName", "owner": "ownerName", "seller": "ownerName",
                "ownership percentage": "ownershipPercent", "ownership": "ownershipPercent",
                "annual revenue": "companyRevenue", "net profit": "companyProfit", "inheritance amount": "inheritanceAmount",
                "gift amount": "inheritanceAmount", "net distribution amount": "inheritanceAmount", "estate": "inheritanceSource", "inheritance source": "inheritanceSource",
                "company": "companyName", "revenue": "companyRevenue", "profit after tax": "companyProfit",
                "annual recurring gross income (12 months)": "incomeAmount",
                "source of wealth": "sourceOfWealth", "source of funds": "sourceOfFunds"}
LABEL_PATTERN = re.compile(r"(?<![A-Za-z])(" + "|".join(
    re.escape(label) for label in sorted(FIELD_LABELS, key=len, reverse=True)) + r")(?![A-Za-z])", re.I)


class MediaError(Exception):
    def __init__(self, code, message):
        self.code, self.message = code, message
        super().__init__(message)


def ocr_page(image, number, psm="3"):
    image = image.convert("RGB")
    if image.width * image.height > MAX_PIXELS:
        raise MediaError("DOCUMENT_LIMIT", "Document page exceeds 20 million pixels.")
    buf = io.BytesIO(); image.save(buf, format="PNG")
    run = subprocess.run(["tesseract", "stdin", "stdout", "-l", "eng", "--psm", psm, "tsv"],
                         input=buf.getvalue(), capture_output=True, timeout=40)
    if run.returncode:
        raise MediaError("OCR_FAILED", "Tesseract could not read this page.")
    grouped = {}
    for word in csv.DictReader(io.StringIO(run.stdout.decode("utf-8")), delimiter="\t"):
        if word["level"] != "5" or not word["text"].strip():
            continue
        key = (word["block_num"], word["par_num"], word["line_num"])
        grouped.setdefault(key, []).append(word)
        if sum(len(words) for words in grouped.values()) > 12000:
            raise MediaError("DOCUMENT_LIMIT", "Page contains too many OCR words.")
    lines = []
    for words in grouped.values():
        x = min(int(w["left"]) for w in words); y = min(int(w["top"]) for w in words)
        right = max(int(w["left"]) + int(w["width"]) for w in words)
        bottom = max(int(w["top"]) + int(w["height"]) for w in words)
        lines.append({"text": " ".join(w["text"] for w in words),
                      "boundingBox": {"left": x, "top": y, "width": right-x, "height": bottom-y},
                      "confidencePercent": round(sum(max(0, float(w["conf"])) for w in words)/len(words), 1)})
    page = {"pageNumber": number, "width": image.width, "height": image.height,
            "text": "\n".join(line["text"] for line in lines), "lines": lines}
    if psm == "3" and re.search(r"\bshareholder\b|\bmonthly\s+payslip\b", page["text"], re.I):
        page["tableLines"] = ocr_page(image, number, psm="6")["lines"]
    return page


def document(path, mime):
    from PIL import Image, ImageSequence
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    pages = []
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            if mime == "application/pdf":
                import pypdfium2 as pdfium
                with pdfium.PdfDocument(str(path)) as pdf:
                    if not 1 <= len(pdf) <= MAX_PAGES:
                        raise MediaError("DOCUMENT_LIMIT", "Use a document with 1–10 pages.")
                    for index in range(len(pdf)):
                        page = pdf[index]
                        try:
                            width, height = page.get_size()
                            if width * height * 2.5**2 > MAX_PIXELS:
                                raise MediaError("DOCUMENT_LIMIT", "PDF page exceeds the render size bound.")
                            bitmap = page.render(scale=2.5)
                            try: pages.append(ocr_page(bitmap.to_pil(), index + 1))
                            finally: bitmap.close()
                        finally: page.close()
            else:
                with Image.open(path) as image:
                    if getattr(image, "n_frames", 1) > MAX_PAGES:
                        raise MediaError("DOCUMENT_LIMIT", "Use a document with at most 10 pages.")
                    for index, frame in enumerate(ImageSequence.Iterator(image)):
                        pages.append(ocr_page(frame.copy(), index + 1))
    except MediaError:
        raise
    except Exception as exc:
        raise MediaError("INVALID_DOCUMENT", "Document is corrupt, encrypted, unsupported or cannot be decoded.") from exc
    text = "\n\n".join(page["text"] for page in pages)
    if len(text) > MAX_TEXT:
        raise MediaError("DOCUMENT_LIMIT", "OCR text exceeds 64,000 characters.")
    if not text.strip():
        raise MediaError("NO_DOCUMENT_TEXT", "No readable text found. Upload a clearer image or use manual evidence review.")
    return {"provider": "TESSERACT_LOCAL", "rawText": text, "pages": pages,
            "notice": "Real local OCR; field mapping uses explicit labels only. OCR does not authenticate documents."}


def payslip_earnings_lines(page):
    """Map explicit monthly earnings cells; never calculate annual income."""
    if not re.search(r"\bmonthly\b", page.get("text", ""), re.I):
        return []
    mapped = []
    headers = {}
    local_header_pattern = r"Item\s+Earnings\s*\((?:SGD|USD|EUR|GBP|AUD)\)\s+Deduction\s*\((?:SGD|USD|EUR|GBP|AUD)\)"
    # Page segmentation can read the header more clearly than the table pass.
    # Reuse only one explicit header on this page, with its real source box.
    local_headers = [line for line in page.get("lines", []) if re.fullmatch(local_header_pattern, line["text"], re.I)]
    if len(local_headers) == 1:
        headers["local"] = (1, local_headers[0])
    amount = r"(?:SGD|USD|EUR|GBP|AUD)?\s*[0-9][0-9,]*(?:\.[0-9]{1,2})?"
    labels = {"basic salary": "Basic salary", "fixed allowance": "Monthly allowance",
              "allowance": "Monthly allowance", "total": "Monthly gross pay",
              "total gross": "Monthly gross pay", "gross pay": "Monthly gross pay"}
    for row in page.get("tableLines", []):
        cells = row.get("cells", [])
        if any(type(cell.get("column")) is not int or cell["column"] < 1 for cell in cells):
            continue
        table = row.get("tableId", "local")
        earnings = [c for c in cells if re.fullmatch(r"earnings\s*(?:\((?:SGD|USD|EUR|GBP|AUD)\))?", c["text"].strip(), re.I)]
        if earnings:
            # More than one earnings column is ambiguous (e.g. monthly/YTD).
            headers[table] = (earnings[0]["column"], row) if len(earnings) == 1 else None
            continue
        header = headers.get(table)
        label, value = None, None
        if cells and header:
            column, header_row = header
            left = [c["text"].strip().lower() for c in cells
                    if c["column"] != column and c["text"].strip().lower() in labels]
            values = [c["text"].strip() for c in cells if c["column"] == column]
            if len(left) == 1 and left[0] in labels and len(values) == 1 and re.fullmatch(amount, values[0], re.I):
                label, value = labels[left[0]], values[0]
        elif not cells:
            # Local OCR has complete row text rather than Textract CELL links.
            # Only the explicit Earnings-before-Deduction header permits Total.
            if re.fullmatch(local_header_pattern, row["text"], re.I):
                headers[table] = (1, row)
                continue
            if header and row["boundingBox"]["top"] <= header[1]["boundingBox"]["top"]:
                continue
            match = re.fullmatch(r"(Basic salary|Fixed allowance|Allowance|Total|Total gross|Gross pay)\s+(" + amount + r")(?:\s+(" + amount + r"))?", row["text"], re.I)
            if match and (match[1].lower() != "total" or header):
                label, value = labels[match[1].lower()], match[2]
        if not label or not value:
            continue
        context = [header[1], row] if header else [row]
        currency = set(re.findall(r"\b(?:SGD|USD|EUR|GBP|AUD)\b", " ".join(r["text"] for r in context)))
        if len(currency) > 1:
            continue
        boxes = [r["boundingBox"] for r in context]
        left, top = min(b["left"] for b in boxes), min(b["top"] for b in boxes)
        right = max(b["left"] + b["width"] for b in boxes)
        bottom = max(b["top"] + b["height"] for b in boxes)
        mapped.append({**row, "text": label + ": " + (next(iter(currency)) + " " if currency and not re.search(r"[A-Z]{3}", value) else "") + value,
                       "sourceQuote": "\n".join(r["text"] for r in context),
                       "sourceBlockIds": [identity for r in context for identity in r.get("sourceBlockIds", [])],
                       "boundingBox": {"left": left, "top": top, "width": right-left, "height": bottom-top},
                       "confidencePercent": min(r["confidencePercent"] for r in context)})
    return mapped


def nearby_value(label, value):
    """A next LINE is usable only immediately below in the same column."""
    a, b = label.get("boundingBox", {}), value.get("boundingBox", {})
    if any(type(box.get(key)) not in (int, float) or not math.isfinite(box[key])
           for box in (a, b) for key in ("left", "top", "width", "height")):
        return False
    if min(a["width"], b["width"], a["height"], b["height"]) <= 0:
        return False
    height = max(a["height"], b["height"])
    gap = b["top"] - (a["top"] + a["height"])
    overlap = min(a["left"] + a["width"], b["left"] + b["width"]) - max(a["left"], b["left"])
    return (0 <= gap <= 2 * height and abs(a["left"] - b["left"]) <= height
            and overlap >= .5 * min(a["width"], b["width"])
            and .5 <= b["height"] / a["height"] <= 1.75)


def source_blocks(line):
    return line.get("sourceBlockIds", [line["blockId"]] if line.get("blockId") else [])


def mapped_candidates(result, client, evidence):
    from . import reconciliation
    candidates = []
    forms = []
    for page in result["pages"]:
        currencies = set(re.findall(r"\b(?:SGD|USD|EUR|GBP|AUD)\b", page.get("text", "")))
        page_currency = next(iter(currencies)) if len(currencies) == 1 else None
        table_lines = payslip_earnings_lines(page) if evidence.get("documentType") == "PAYSLIP" else []
        source_lines = page.get("formLines", []) + page["lines"] + table_lines
        for index, line in enumerate(source_lines):
            matches = list(LABEL_PATTERN.finditer(line["text"]))
            matches = [match for match in matches if line["text"][match.end():].lstrip().startswith(":")
                       or FIELD_LABELS[match[1].lower()] in reconciliation.PROFILE_FIELDS
                       or FIELD_LABELS[match[1].lower()] in reconciliation.DATE_FIELDS | {"documentNumber", "nationality"}
                       or (FIELD_LABELS[match[1].lower()] in reconciliation.MONEY_FIELDS and re.match(r"\s+(?:SGD|USD|EUR|GBP|AUD|[0-9])", line["text"][match.end():]))]
            # A narrative mention of "sale amount" is not a labelled value.
            # Require the first label at the line's beginning (ornament aside).
            if matches and line["text"][:matches[0].start()].strip(" |\t"):
                continue
            for position, match in enumerate(matches):
                label = match.group(1)
                field = FIELD_LABELS[label.lower()]
                end = matches[position + 1].start() if position + 1 < len(matches) else len(line["text"])
                value = line["text"][match.end():end].strip(" :|\t")
                quote = line.get("sourceQuote", line["text"])
                confidence = line["confidencePercent"]
                box = line["boundingBox"]
                blocks = source_blocks(line)
                reasons = ["LAYOUT_REVIEW"] if line in table_lines else []
                # A layout may put an explicit field label above its value.
                # Never derive that value from the approved profile.
                # Do not pair across form/LINE/table boundaries or borrow a value
                # for one of several labels on a multi-column source line.
                if (not value and len(matches) == 1 and line["text"].strip(" :").lower() == label.lower()
                        and len(page.get("formLines", [])) <= index < len(page.get("formLines", [])) + len(page["lines"]) - 1):
                    following = source_lines[index + 1]
                    if not LABEL_PATTERN.search(following["text"]) and nearby_value(line, following):
                        value = following["text"].strip()
                        quote += "\n" + following["text"]
                        confidence = min(confidence, following["confidencePercent"])
                        blocks = list(dict.fromkeys(blocks + source_blocks(following)))
                        reasons.append("LAYOUT_REVIEW")
                        other = following["boundingBox"]
                        left, top = min(box["left"], other["left"]), min(box["top"], other["top"])
                        right = max(box["left"] + box["width"], other["left"] + other["width"])
                        bottom = max(box["top"] + box["height"], other["top"] + other["height"])
                        box = {"left": left, "top": top, "width": right-left, "height": bottom-top}
                if not value:
                    continue
                # Colon-free layouts need mapping review, independently of OCR.
                if not line["text"][match.end():].lstrip().startswith(":"):
                    reasons.append("LAYOUT_REVIEW")
                value = value[:400]
                value_type, canonical, currency, parse_issue = reconciliation.typed_value(field, value, page_currency)
                if parse_issue and field not in reconciliation.DATE_FIELDS and not line["text"][match.end():].lstrip().startswith(":"):
                    continue
                current = client.get(field, client.get("approvedOnboardingFacts", {}).get(field, {}).get("value", ""))
                income_period = (("ANNUAL" if label.lower().startswith("annual") else "MONTHLY" if label.lower().startswith("monthly") else "UNKNOWN")
                                 if field == "incomeAmount" else "MONTHLY" if field.startswith("monthly") else None)
                if line in table_lines and canonical is not None and any(
                        c["fieldKey"] == field and c["normalizedValue"] == canonical and c["currency"] == currency
                        and c["incomePeriod"] == income_period and c["pageNumber"] == page["pageNumber"] for c in candidates):
                    continue  # A LINE/form already mapped this same printed table value.
                candidates.append({"fieldKey": field, "fieldLabel": label.strip(), "extractedValue": value,
                "currentApprovedValue": current, "confidencePercent": confidence,
                "valueType": value_type, "normalizedValue": canonical, "currency": currency, "parseIssue": parse_issue,
                "documentType": evidence.get("documentType"),
                "incomePeriod": income_period,
                "pageNumber": page["pageNumber"], "boundingBox": box,
                "sourceBlockIds": blocks, "reviewReasons": reasons,
                "boundingBoxLabel": "OCR source-line pixels: " + str(box), "sourceQuote": quote,
                "isMismatch": bool(current) and reconciliation.comparable(field, value, currency) != reconciliation.comparable(field, current, currency),
                "isLowConfidence": confidence < 85, "disposition": "PENDING_REVIEW",
                "sourceSha256": evidence["sha256"], "sourceVersion": evidence["acceptedVersion"], "fixtureOnly": False})
                if index < len(page.get("formLines", [])):
                    forms.append(candidates[-1])
        # Bounded cap-table row: select the explicitly printed current applicant,
        # not another shareholder or the total. Shares are not wealth value.
        if evidence.get("documentType") == "BUSINESS_OWNERSHIP_DOC":
            applicant = f"{client.get('firstName', '')} {client.get('lastName', '')}".strip()
            for line in page.get("tableLines", page["lines"]):
                match = re.fullmatch(re.escape(applicant) + r"\s+[0-9,]+\s+([0-9]+(?:\.[0-9]+)?)%", line["text"], re.I)
                if match:
                    candidates.append({"fieldKey": "ownershipPercent", "fieldLabel": "Ownership for " + applicant,
                        "extractedValue": match[1] + "%", "currentApprovedValue": "", "valueType": "PERCENT",
                        "normalizedValue": match[1], "currency": None, "parseIssue": None,
                        "documentType": evidence["documentType"], "subjectName": applicant,
                        "confidencePercent": line["confidencePercent"], "reviewReasons": ["LAYOUT_REVIEW"], "pageNumber": page["pageNumber"],
                        "boundingBox": line["boundingBox"], "sourceQuote": line["text"], "isMismatch": False,
                        "isLowConfidence": line["confidencePercent"] < 85, "disposition": "PENDING_REVIEW",
                        "sourceSha256": evidence["sha256"], "sourceVersion": evidence["acceptedVersion"], "fixtureOnly": False})
                    owner = {**candidates[-1], "fieldKey": "ownerName", "fieldLabel": "Applicant shareholder",
                             "extractedValue": line["text"][:len(applicant)], "normalizedValue": line["text"][:len(applicant)], "valueType": "TEXT"}
                    candidates.append(owner)
        if evidence.get("documentType") == "EMPLOYER_LETTER":
            # One bounded demonstration letter grammar. No role/employer is
            # guessed when the original uses a different layout or wording.
            for line in page["lines"]:
                extracted = []
                role = re.search(r"is employed as (?:a|an) (.+?) on a (full-time|part-time)\b", line["text"], re.I)
                if role: extracted = [("jobTitle", role[1]), ("employmentStatus", role[2])]
                start = re.search(r"employment start date is (\d{4}-\d{2}-\d{2})", line["text"], re.I)
                if start: extracted.append(("employmentDate", start[1]))
                if re.fullmatch(r"[A-Za-z ]+ Pte Ltd", line["text"].strip()): extracted.append(("employer", line["text"].strip()))
                for field, value in extracted:
                    kind, canonical, unit, issue = reconciliation.typed_value(field, value)
                    candidates.append({"fieldKey": field, "fieldLabel": field, "extractedValue": value,
                        "currentApprovedValue": "", "valueType": kind, "normalizedValue": canonical, "currency": unit,
                        "parseIssue": issue, "documentType": evidence["documentType"], "confidencePercent": line["confidencePercent"], "reviewReasons": ["LAYOUT_REVIEW"],
                        "pageNumber": page["pageNumber"], "boundingBox": line["boundingBox"], "sourceQuote": line["text"],
                        "isMismatch": False, "isLowConfidence": line["confidencePercent"] < 85, "disposition": "PENDING_REVIEW",
                        "sourceSha256": evidence["sha256"], "sourceVersion": evidence["acceptedVersion"], "fixtureOnly": False})
    # A Textract form pair and its LINE blocks describe the same printed value.
    # Prefer the form's explicit relationship; retain genuinely repeated fields.
    def same_occurrence(candidate, form):
        if (candidate["fieldKey"], reconciliation.normalized(candidate["extractedValue"]), candidate["pageNumber"]) != (
                form["fieldKey"], reconciliation.normalized(form["extractedValue"]), form["pageNumber"]):
            return False
        a, b = candidate["boundingBox"], form["boundingBox"]
        area = min(a["width"] * a["height"], b["width"] * b["height"])
        overlap = (max(0, min(a["left"] + a["width"], b["left"] + b["width"]) - max(a["left"], b["left"]))
                   * max(0, min(a["top"] + a["height"], b["top"] + b["height"]) - max(a["top"], b["top"])))
        return area > 0 and overlap / area >= .8
    candidates = [c for c in candidates if any(c is form for form in forms) or
                  not any(same_occurrence(c, form) for form in forms)]
    # OCR confidence, layout ambiguity and repeated/conflicting values are
    # separate findings. Matching the profile never raises provider confidence.
    groups = {}
    for candidate in candidates:
        groups.setdefault((candidate["fieldKey"], candidate.get("incomePeriod")), []).append(candidate)
    for candidate in candidates:
        candidate.setdefault("boundingBoxLabel", "OCR source-line pixels: " + str(candidate["boundingBox"]))
        reasons = list(candidate["reviewReasons"])
        candidate["isLowConfidence"] = candidate["confidencePercent"] < 85
        if candidate["isLowConfidence"]:
            reasons.append("LOW_OCR_CONFIDENCE")
        if candidate.get("parseIssue"):
            reasons.append("PARSE_ISSUE")
        group = groups[(candidate["fieldKey"], candidate.get("incomePeriod"))]
        if len(group) > 1:
            values = {reconciliation.comparable(c["fieldKey"], c["extractedValue"], c.get("currency"))
                      or ("UNPARSED", reconciliation.normalized(c["extractedValue"]), c.get("currency")) for c in group}
            reasons.append("CONFLICTING_VALUES" if len(values) > 1 else "REPEATED_FIELD")
        candidate["reviewReasons"] = list(dict.fromkeys(reasons))
    return candidates


def whisper_model():
    from faster_whisper import WhisperModel
    name = os.getenv("WHISPER_MODEL", "small")
    if name not in {"tiny", "base", "small", "tiny.en", "base.en", "small.en"}:
        raise MediaError("MODEL_CONFIG", "Choose a supported tiny/base/small local speech model.")
    try:
        return WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=4,
                            download_root=os.getenv("MODEL_CACHE", "/data/models"),
                            local_files_only=os.getenv("MEDIA_OFFLINE", "0") == "1")
    except Exception as exc:
        raise MediaError("SPEECH_MODEL_UNAVAILABLE", "Speech model unavailable. Warm the model cache with internet, then retry.") from exc


def audio(path):
    # Browser MediaRecorder WebM often omits duration metadata. Decode into a
    # bounded mono WAV instead of trusting container metadata or allocating an
    # arbitrarily long decoded array. The extra second detects over-limit audio.
    with tempfile.TemporaryDirectory() as directory:
        decoded = Path(directory) / "decoded.wav"
        try:
            run = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "file,pipe,crypto",
                                  "-i", str(path), "-t", "601", "-ac", "1", "-ar", "16000", str(decoded)],
                                 capture_output=True, timeout=45)
            if run.returncode: raise ValueError("decoder failed")
            with wave.open(str(decoded)) as wav: duration = wav.getnframes() / wav.getframerate()
        except Exception as exc:
            raise MediaError("INVALID_AUDIO", "Audio cannot be decoded safely; upload a valid recording.") from exc
        return transcribe(decoded, duration)


def transcribe(path, duration):
    if not 0 < duration <= MAX_AUDIO_SECONDS:
        raise MediaError("AUDIO_LIMIT", "Local transcription accepts recordings up to 10 minutes.")
    # Already normalized PCM16 mono/16kHz. Pass bounded samples directly to
    # Whisper; avoids decoding twice and PyAV version-dependent input handling.
    import numpy as np
    with wave.open(str(path)) as wav:
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    segments, info = whisper_model().transcribe(samples, beam_size=5, vad_filter=True,
                                               condition_on_previous_text=False)
    transcript = []
    review_count = 0
    for segment in segments:
        # Recognition diagnostics are indicators for replay, not calibrated
        # correctness probabilities or evidence of missing speech.
        logprob, silence = getattr(segment, "avg_logprob", None), getattr(segment, "no_speech_prob", None)
        review = (isinstance(logprob, (int,float)) and logprob < -1) or (isinstance(silence, (int,float)) and silence > .6)
        review_count += int(review)
        transcript.append({"startSeconds": round(segment.start, 2), "endSeconds": round(segment.end, 2), "text": segment.text.strip()})
        if sum(len(s["text"]) for s in transcript) > 32000 or len(transcript) > 2000:
            raise MediaError("AUDIO_LIMIT", "Transcript exceeds the supported output bound.")
    text = " ".join(segment["text"] for segment in transcript)
    if not text.strip():
        raise MediaError("NO_SPEECH", "No intelligible speech found. Check the recording or enter a manual interaction.")
    return {"provider": "FASTER_WHISPER_LOCAL", "transcribedText": text, "transcriptSegments": transcript,
            "transcriptionQuality": {"reviewSegmentCount": review_count,
                "languageProbability": round(info.language_probability, 3) if isinstance(getattr(info, "language_probability", None), (int,float)) and 0 <= info.language_probability <= 1 else None},
            "transcriptionNotice": "Some passages may need correction. Replay the recording before approving a summary." if review_count else None,
            "language": info.language, "durationSeconds": round(duration, 2), "model": os.getenv("WHISPER_MODEL", "small"),
            "notice": "Real CPU speech recognition; Agent must inspect errors. No speaker identification or cloud call."}


def process(kind, path, mime):
    # The timeout is below the media claim's lease. Child output is bounded by
    # document/audio limits; TemporaryFile avoids an unbounded stdout RAM buffer.
    with tempfile.TemporaryFile() as output:
        try:
            run = subprocess.run([sys.executable, "-m", "app.media"],
                input=json.dumps({"kind": kind, "path": str(path), "mime": mime}).encode(),
                stdout=output, stderr=subprocess.DEVNULL, timeout=600)
        except subprocess.TimeoutExpired as exc:
            raise MediaError("MEDIA_TIMEOUT", "Local media processing exceeded 10 minutes. Use a shorter or clearer source.") from exc
        if output.tell() > 4_000_000:
            raise MediaError("MEDIA_OUTPUT_LIMIT", "Provider output exceeds the supported size.")
        output.seek(0)
        try: result = json.load(output)
        except Exception as exc:
            raise MediaError("MEDIA_PROCESS_FAILED", "Local media decoder exited unexpectedly. Check installed providers and available RAM.") from exc
    if run.returncode or result.get("errorCode"):
        raise MediaError(result.get("errorCode", "MEDIA_PROCESS_FAILED"), result.get("error", "Local media processing failed."))
    return result


if __name__ == "__main__":
    try:
        if len(sys.argv) > 1 and sys.argv[1] == "warmup":
            whisper_model(); result = {"ready": True, "model": os.getenv("WHISPER_MODEL", "small")}
        else:
            request = json.load(sys.stdin)
            path = Path(request["path"])
            result = document(path, request["mime"]) if request["kind"] == "DOCUMENT" else audio(path)
            result["sourceSha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        print(json.dumps(result)); sys.exit(0)
    except MediaError as exc:
        print(json.dumps({"errorCode": exc.code, "error": exc.message})); sys.exit(1)
    except Exception:
        print(json.dumps({"errorCode": "MEDIA_PROCESS_FAILED", "error": "Local media processing failed without producing a valid result."})); sys.exit(1)
