"""Real local media providers. Private bytes stay local; model weights are cached.

Executed in a bounded child process so decoding/inference never holds SQL locks.
OCR field mapping is deliberately narrow: labelled lines, never client projection.
"""
import csv
import hashlib
import io
import json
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
                "fixed allowance": "allowanceAmount", "allowance": "allowanceAmount", "monthly fixed allowance": "allowanceAmount", "monthly allowance": "allowanceAmount",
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
    if psm == "3" and re.search(r"\bshareholder\b", page["text"], re.I):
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


def mapped_candidates(result, client, evidence):
    from . import reconciliation
    candidates = []
    for page in result["pages"]:
        currencies = set(re.findall(r"\b(?:SGD|USD|EUR|GBP|AUD)\b", page.get("text", "")))
        page_currency = next(iter(currencies)) if len(currencies) == 1 else None
        source_lines = page.get("formLines", []) + page.get("tableLines", []) + page["lines"]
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
                quote = line["text"]
                confidence = line["confidencePercent"]
                box = line["boundingBox"]
                # A layout may put an explicit field label above its value.
                # Never derive that value from the approved profile.
                if not value and (field in reconciliation.DATE_FIELDS or (len(matches) == 1 and line["text"].strip(" :").lower() == label.lower())) and index + 1 < len(source_lines):
                    following = source_lines[index + 1]
                    if not LABEL_PATTERN.search(following["text"]):
                        value = following["text"].strip()
                        quote += "\n" + following["text"]
                        confidence = min(confidence, following["confidencePercent"])
                        other = following["boundingBox"]
                        left, top = min(box["left"], other["left"]), min(box["top"], other["top"])
                        right = max(box["left"] + box["width"], other["left"] + other["width"])
                        bottom = max(box["top"] + box["height"], other["top"] + other["height"])
                        box = {"left": left, "top": top, "width": right-left, "height": bottom-top}
                if not value:
                    continue
                # Colon-free document layouts are less certain than labelled
                # form lines; surface them for review rather than hiding this.
                if not line["text"][match.end():].lstrip().startswith(":"):
                    confidence = min(confidence, 80)
                value = value[:400]
                value_type, canonical, currency, parse_issue = reconciliation.typed_value(field, value, page_currency)
                if parse_issue and field not in reconciliation.DATE_FIELDS and not line["text"][match.end():].lstrip().startswith(":"):
                    continue
                current = client.get(field, client.get("approvedOnboardingFacts", {}).get(field, {}).get("value", ""))
                candidates.append({"fieldKey": field, "fieldLabel": label.strip(), "extractedValue": value,
                "currentApprovedValue": current, "confidencePercent": confidence,
                "valueType": value_type, "normalizedValue": canonical, "currency": currency, "parseIssue": parse_issue,
                "documentType": evidence.get("documentType"),
                "incomePeriod": ("ANNUAL" if label.lower().startswith("annual") else "MONTHLY" if label.lower().startswith("monthly") else "UNKNOWN") if field == "incomeAmount" else None,
                "pageNumber": page["pageNumber"], "boundingBox": box,
                "sourceBlockIds": line.get("sourceBlockIds", [line["blockId"]] if line.get("blockId") else []),
                "boundingBoxLabel": "OCR source-line pixels: " + str(box), "sourceQuote": quote,
                "isMismatch": bool(current) and reconciliation.comparable(field, value, currency) != reconciliation.comparable(field, current, currency),
                "isLowConfidence": confidence < 85 or bool(parse_issue), "disposition": "PENDING_REVIEW",
                "sourceSha256": evidence["sha256"], "sourceVersion": evidence["acceptedVersion"], "fixtureOnly": False})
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
                        "confidencePercent": min(80, line["confidencePercent"]), "pageNumber": page["pageNumber"],
                        "boundingBox": line["boundingBox"], "sourceQuote": line["text"], "isMismatch": False,
                        "isLowConfidence": True, "disposition": "PENDING_REVIEW",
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
                        "parseIssue": issue, "documentType": evidence["documentType"], "confidencePercent": min(75, line["confidencePercent"]),
                        "pageNumber": page["pageNumber"], "boundingBox": line["boundingBox"], "sourceQuote": line["text"],
                        "isMismatch": False, "isLowConfidence": True, "disposition": "PENDING_REVIEW",
                        "sourceSha256": evidence["sha256"], "sourceVersion": evidence["acceptedVersion"], "fixtureOnly": False})
        if evidence.get("documentType") == "PAYSLIP":
            for line in page.get("tableLines", []) + page["lines"]:
                text = line["text"].strip()
                if not any(c["fieldKey"] == "monthlyBaseSalary" and c["pageNumber"] == page["pageNumber"] for c in candidates):
                    match = re.search(r"\b(?:basic salary|monthly basic salary)\s+(?:(SGD|USD|EUR|GBP|AUD)\s*)?([0-9]+(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)", text, re.I)
                    if match:
                        val = match[2]
                        curr = match[1] or page_currency
                        kind, canonical, currency, issue = reconciliation.typed_value("monthlyBaseSalary", val, curr)
                        current = client.get("monthlyBaseSalary", client.get("approvedOnboardingFacts", {}).get("monthlyBaseSalary", {}).get("value", ""))
                        candidates.append({
                            "fieldKey": "monthlyBaseSalary", "fieldLabel": "Basic salary", "extractedValue": val,
                            "currentApprovedValue": current, "confidencePercent": line["confidencePercent"],
                            "valueType": kind, "normalizedValue": canonical, "currency": currency, "parseIssue": issue,
                            "documentType": evidence.get("documentType"), "incomePeriod": None,
                            "pageNumber": page["pageNumber"], "boundingBox": line["boundingBox"],
                            "sourceBlockIds": line.get("sourceBlockIds", [line["blockId"]] if line.get("blockId") else []),
                            "boundingBoxLabel": "OCR source-line pixels: " + str(line["boundingBox"]), "sourceQuote": line["text"],
                            "isMismatch": bool(current) and reconciliation.comparable("monthlyBaseSalary", val, currency) != reconciliation.comparable("monthlyBaseSalary", current, currency),
                            "isLowConfidence": line["confidencePercent"] < 85 or bool(issue), "disposition": "PENDING_REVIEW",
                            "sourceSha256": evidence["sha256"], "sourceVersion": evidence["acceptedVersion"], "fixtureOnly": False
                        })
                if not any(c["fieldKey"] == "allowanceAmount" and c["pageNumber"] == page["pageNumber"] for c in candidates):
                    match = re.search(r"\b(?:fixed allowance|allowance|monthly fixed allowance|monthly allowance)\s+(?:(SGD|USD|EUR|GBP|AUD)\s*)?([0-9]+(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)", text, re.I)
                    if match:
                        val = match[2]
                        curr = match[1] or page_currency
                        kind, canonical, currency, issue = reconciliation.typed_value("allowanceAmount", val, curr)
                        current = client.get("allowanceAmount", client.get("approvedOnboardingFacts", {}).get("allowanceAmount", {}).get("value", ""))
                        candidates.append({
                            "fieldKey": "allowanceAmount", "fieldLabel": "Fixed allowance", "extractedValue": val,
                            "currentApprovedValue": current, "confidencePercent": line["confidencePercent"],
                            "valueType": kind, "normalizedValue": canonical, "currency": currency, "parseIssue": issue,
                            "documentType": evidence.get("documentType"), "incomePeriod": None,
                            "pageNumber": page["pageNumber"], "boundingBox": line["boundingBox"],
                            "sourceBlockIds": line.get("sourceBlockIds", [line["blockId"]] if line.get("blockId") else []),
                            "boundingBoxLabel": "OCR source-line pixels: " + str(line["boundingBox"]), "sourceQuote": line["text"],
                            "isMismatch": bool(current) and reconciliation.comparable("allowanceAmount", val, currency) != reconciliation.comparable("allowanceAmount", current, currency),
                            "isLowConfidence": line["confidencePercent"] < 85 or bool(issue), "disposition": "PENDING_REVIEW",
                            "sourceSha256": evidence["sha256"], "sourceVersion": evidence["acceptedVersion"], "fixtureOnly": False
                        })
                if not any(c["fieldKey"] == "incomeAmount" and c.get("incomePeriod") == "MONTHLY" and c["pageNumber"] == page["pageNumber"] for c in candidates):
                    match = re.search(r"\b(?:total gross|gross salary|total earnings|total)\s+(?:(SGD|USD|EUR|GBP|AUD)\s*)?([0-9]+(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)", text, re.I)
                    if match and not re.search(r"\bnet\b", text, re.I):
                        val = match[2]
                        curr = match[1] or page_currency
                        kind, canonical, currency, issue = reconciliation.typed_value("incomeAmount", val, curr)
                        current = client.get("incomeAmount", client.get("approvedOnboardingFacts", {}).get("incomeAmount", {}).get("value", ""))
                        candidates.append({
                            "fieldKey": "incomeAmount", "fieldLabel": "Monthly gross income", "extractedValue": val,
                            "currentApprovedValue": current, "confidencePercent": line["confidencePercent"],
                            "valueType": kind, "normalizedValue": canonical, "currency": currency, "parseIssue": issue,
                            "documentType": evidence.get("documentType"), "incomePeriod": "MONTHLY",
                            "pageNumber": page["pageNumber"], "boundingBox": line["boundingBox"],
                            "sourceBlockIds": line.get("sourceBlockIds", [line["blockId"]] if line.get("blockId") else []),
                            "boundingBoxLabel": "OCR source-line pixels: " + str(line["boundingBox"]), "sourceQuote": line["text"],
                            "isMismatch": bool(current) and reconciliation.comparable("incomeAmount", val, currency) != reconciliation.comparable("incomeAmount", current, currency),
                            "isLowConfidence": line["confidencePercent"] < 85 or bool(issue), "disposition": "PENDING_REVIEW",
                            "sourceSha256": evidence["sha256"], "sourceVersion": evidence["acceptedVersion"], "fixtureOnly": False
                        })
    # A Textract form pair and its LINE blocks describe the same printed value.
    # Prefer the form's explicit relationship; retain genuinely repeated fields.
    form_keys = {(c["fieldKey"], " ".join(c["extractedValue"].split()).casefold(), c["pageNumber"])
                 for c in candidates if len(c.get("sourceBlockIds", [])) > 1}
    candidates = [c for c in candidates if len(c.get("sourceBlockIds", [])) > 1 or
                  (c["fieldKey"], " ".join(c["extractedValue"].split()).casefold(), c["pageNumber"]) not in form_keys]
    unique = []
    seen = set()
    for c in candidates:
        key = (c["fieldKey"], " ".join(c["extractedValue"].split()).casefold(), c["pageNumber"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(c)
    candidates = unique
    # Duplicate labelled values are ambiguous. Require explicit staff disposition.
    for candidate in candidates:
        candidate.setdefault("boundingBoxLabel", "OCR source-line pixels: " + str(candidate["boundingBox"]))
        if sum(c["fieldKey"] == candidate["fieldKey"] for c in candidates) > 1:
            candidate["isLowConfidence"] = True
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
