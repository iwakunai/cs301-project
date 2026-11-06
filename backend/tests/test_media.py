"""Actual OCR provider runs when native Tesseract is installed (Docker default)."""
import hashlib
import shutil
import subprocess
import pytest
from app import media


def test_transcription_exposes_review_notice_without_claiming_calibrated_accuracy(tmp_path, monkeypatch):
    import wave
    from types import SimpleNamespace
    path = tmp_path / 'synthetic.wav'
    with wave.open(str(path), 'wb') as audio:
        audio.setnchannels(1); audio.setsampwidth(2); audio.setframerate(16000)
        audio.writeframes(b'\0\0' * 16000)
    class Speech:
        def transcribe(self, samples, **kwargs):
            return iter([SimpleNamespace(start=0,end=1,text='Please send the bill.',avg_logprob=-1.5,no_speech_prob=.1)]), SimpleNamespace(language='en',language_probability=.91)
    monkeypatch.setattr(media,'whisper_model',lambda:Speech())
    result=media.transcribe(path,1)
    assert result['transcribedText']=='Please send the bill.'
    assert result['transcriptionQuality']['reviewSegmentCount']==1
    assert 'Replay' in result['transcriptionNotice']


def test_label_mapping_uses_document_text_and_never_invents_profile_values():
    page = {"pageNumber": 2, "lines": [{"text": "First name: Different", "confidencePercent": 93,
        "boundingBox": {"left": 10, "top": 20, "width": 200, "height": 40}},
        {"text": "Savings balance: 9000", "confidencePercent": 99, "boundingBox": {}}]}
    candidates = media.mapped_candidates({"pages": [page]}, {"firstName": "Approved"}, {"sha256": "digest", "acceptedVersion": 1})
    assert len(candidates) == 1
    assert candidates[0]["extractedValue"] == "Different"
    assert candidates[0]["currentApprovedValue"] == "Approved"
    assert candidates[0]["isMismatch"] and not candidates[0]["fixtureOnly"]
    assert candidates[0]["pageNumber"] == 2 and candidates[0]["sourceQuote"] == "First name: Different"
    assert not media.mapped_candidates({"pages": [{"pageNumber": 1, "lines": []}]}, {"firstName": "Never manufacture this"}, {"sha256": "x", "acceptedVersion": 1})


def test_document_columns_are_separate_low_confidence_review_candidates():
    page = {"pageNumber": 1, "lines": [{"text": "Address 24 Demo Crescent | Postal code 018888",
        "confidencePercent": 96, "boundingBox": {"left": 10, "top": 20, "width": 800, "height": 30}}]}
    result = media.mapped_candidates({"pages": [page]}, {}, {"sha256": "actual", "acceptedVersion": 1})
    assert [(x["fieldKey"], x["extractedValue"]) for x in result] == [("address", "24 Demo Crescent"), ("postalCode", "018888")]
    assert all(x["isLowConfidence"] and x["disposition"] == "PENDING_REVIEW" for x in result)
    assert all(x["sourceQuote"] == page["lines"][0]["text"] for x in result)


def test_vertical_document_label_keeps_value_and_combined_original_bounds():
    page = {"pageNumber": 1, "lines": [
        {"text": "FIRST NAME", "confidencePercent": 97, "boundingBox": {"left": 10, "top": 20, "width": 100, "height": 20}},
        {"text": "Daniel", "confidencePercent": 95, "boundingBox": {"left": 10, "top": 50, "width": 90, "height": 25}},
        {"text": "LAST NAME", "confidencePercent": 94, "boundingBox": {"left": 10, "top": 80, "width": 100, "height": 20}}]}
    result = media.mapped_candidates({"pages": [page]}, {"lastName": "Do not invent"}, {"sha256": "actual", "acceptedVersion": 1})
    assert len(result) == 1 and result[0]["extractedValue"] == "Daniel"
    assert result[0]["sourceQuote"] == "FIRST NAME\nDaniel"
    assert result[0]["boundingBox"] == {"left": 10, "top": 20, "width": 100, "height": 55}


@pytest.mark.skipif(not shutil.which("tesseract"), reason="Native Tesseract required; run Docker media smoke")
def test_real_ocr_reads_synthetic_png_and_pdf(tmp_path):
    from PIL import Image, ImageDraw, ImageFont
    image = Image.new("RGB", (1300, 400), "white")
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 38)
    ImageDraw.Draw(image).multiline_text((40, 40), "First name: Synthetic\nLast name: Person\nAddress: 10 Synthetic Street", fill="black", font=font, spacing=24)
    for name, mime in [("test.png", "image/png"), ("test.pdf", "application/pdf")]:
        path = tmp_path / name; image.save(path)
        result = media.document(path, mime)
        assert result["provider"] == "TESSERACT_LOCAL"
        assert "First name: Synthetic" in result["rawText"]
        assert "10 Synthetic Street" in result["rawText"]
        assert result["pages"][0]["lines"][0]["boundingBox"]["width"] > 0
        candidates = media.mapped_candidates(result, {"firstName": "Existing"}, {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "acceptedVersion": 1})
        assert any(c["fieldKey"] == "firstName" and c["extractedValue"] == "Synthetic" for c in candidates)


def test_corrupt_document_fails_without_fixture_fallback(tmp_path):
    path = tmp_path / "broken.png"; path.write_bytes(b"\x89PNG\r\n\x1a\nnot a real image")
    with pytest.raises(media.MediaError) as caught:
        media.document(path, "image/png")
    assert caught.value.code == "INVALID_DOCUMENT"


def test_provider_timeout_is_explicit(monkeypatch):
    def timeout(*args, **kwargs): raise subprocess.TimeoutExpired(args[0], 600)
    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(media.MediaError) as caught: media.process("AUDIO", "private-source", "audio/wav")
    assert caught.value.code == "MEDIA_TIMEOUT"


def test_audio_length_rejected_before_loading_model():
    with pytest.raises(media.MediaError) as caught: media.transcribe("unused", 601)
    assert caught.value.code == "AUDIO_LIMIT"


def test_typed_mapping_ignores_narrative_labels_and_retains_units():
    lines = ["Sale amount: SGD 3,500,000.00", "Source of wealth: Business ownership",
             "Intentional scenario: declared gross sale amount SGD 4,000,000.00", "Expiry date: 04/05/2031"]
    page = {"pageNumber": 1, "text": "\n".join(lines), "lines": [{"text": line, "confidencePercent": 96,
        "boundingBox": {"left": 0, "top": index * 30, "width": 600, "height": 25}} for index, line in enumerate(lines)]}
    candidates = media.mapped_candidates({"pages": [page]}, {}, {"sha256": "actual", "acceptedVersion": 1, "documentType": "PROPERTY_SALE_DOC"})
    assert [c["fieldKey"] for c in candidates] == ["propertySaleAmount", "sourceOfWealth", "expiryDate"]
    assert candidates[0]["normalizedValue"] == "3500000.00" and candidates[0]["currency"] == "SGD"
    assert candidates[1]["extractedValue"] == "Business ownership"
    assert candidates[2]["parseIssue"] and candidates[2]["normalizedValue"] is None


def test_vertical_date_beside_other_column_and_garbled_expiry_are_visible():
    lines = ["DATE OF BIRTH STATE Singapore", "1990-04-15", "EXPIRY DATE Zosetas Country Singapore"]
    page = {"pageNumber": 1, "lines": [{"text": line, "confidencePercent": 90,
        "boundingBox": {"left": 0, "top": index * 30, "width": 500, "height": 25}} for index, line in enumerate(lines)]}
    candidates = media.mapped_candidates({"pages": [page]}, {}, {"sha256": "actual", "acceptedVersion": 1, "documentType": "PASSPORT"})
    birth = next(c for c in candidates if c["fieldKey"] == "dateOfBirth")
    expiry = next(c for c in candidates if c["fieldKey"] == "expiryDate")
    assert birth["normalizedValue"] == "1990-04-15" and "STATE Singapore\n1990" in birth["sourceQuote"]
    assert expiry["parseIssue"] and expiry["isLowConfidence"] and expiry["normalizedValue"] is None


def test_inference_releases_sql_and_rechecks_owner_before_commit(tmp_path, monkeypatch):
    from app import db, jobs, records, seed, storage, worker
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "media.db"))
    seed.initialize()
    raw = b"synthetic input for worker orchestration test, not OCR accuracy"
    path = tmp_path / "original"; path.write_bytes(raw)
    digest = hashlib.sha256(raw).hexdigest()
    with db.tx() as conn:
        client = records.list_records(conn, "client")[0]
        actor = records.load(conn, "user", client["assignedAgentId"])
        other = next(u for u in records.list_records(conn, "user") if u["role"]=="AGENT" and u["id"]!=actor["id"])
        registration = storage.register_upload(conn, actor, client["id"], {"fileName":"test.png", "fileSizeBytes":len(raw), "mimeType":"image/png", "documentType":"PASSPORT"}, "DOCUMENT")
        evidence = records.load(conn, "evidence", registration["evidenceId"])
        evidence.update(uploadStatus="UPLOADED", sha256=digest, acceptedVersion=1)
        records.save(conn, "evidence", evidence, expected=evidence["version"])
        conn.execute("UPDATE uploads SET accepted_path=?,digest=?,accepted_at=? WHERE id=?", (str(path),digest,records.now(),evidence["id"]))
        conn.execute("UPDATE jobs SET status='PENDING' WHERE id=?", (registration["jobId"],))
    job = worker.claim()
    def change_owner_during_inference(*args):
        # A second transaction can complete, proving the model call holds no
        # write lock. Results must be rejected after that ownership change.
        with db.tx() as conn:
            current = records.load(conn,"client",client["id"])
            current["assignedAgentId"] = other["id"]
            records.save(conn,"client",current,expected=current["version"])
        return {"provider":"TEST_OCR_ADAPTER", "sourceSha256":digest, "rawText":"First name: Test", "pages":[]}
    monkeypatch.setattr(media,"process",change_owner_during_inference)
    with pytest.raises(media.MediaError) as caught: worker.execute(job)
    assert caught.value.code == "STALE_JOB_OWNER"
    with db.tx() as conn:
        assert not any(ocr["evidenceId"]==evidence["id"] for ocr in records.list_records(conn,"ocr",client["id"]))
        assert conn.execute("SELECT result FROM execution_results WHERE id=?",(job["id"],)).fetchone() is None


def test_payslip_table_mapping_extracts_all_monetary_components():
    text = """SYNTHETIC DEMO
Monthly payslip
First name: Amelia
Last name: Tan
Address: 24 Demo Crescent
City: Singapore
State: Singapore
Postal code: 018888
Country: Singapore
Employee: DEMO-EMP-0204
Pay period: September 2026
Payment date: 2026-09-30
Employment: Full-time
Currency: SGD
Item Earnings (SGD) Deduction (SGD)
Basic salary 6,000.00
Fixed allowance 500.00
Synthetic employee contribution 900.00
Total 6,500.00 900.00
Net pay SGD 5,600.00
Source of funds: Employment salary
"""
    page = {
        "pageNumber": 1,
        "width": 794,
        "height": 1123,
        "text": text,
        "lines": [{"text": line, "confidencePercent": 98.0, "boundingBox": {"left": 10, "top": 10, "width": 100, "height": 20}} for line in text.strip().split("\n")],
        "tableLines": [
            {"text": "Item Earnings (SGD) Deduction (SGD)", "confidencePercent": 98.0, "boundingBox": {"left": 10, "top": 10, "width": 100, "height": 20}},
            {"text": "Basic salary 6,000.00", "confidencePercent": 98.0, "boundingBox": {"left": 10, "top": 30, "width": 100, "height": 20}},
            {"text": "Fixed allowance 500.00", "confidencePercent": 98.0, "boundingBox": {"left": 10, "top": 50, "width": 100, "height": 20}},
            {"text": "Synthetic employee contribution 900.00", "confidencePercent": 98.0, "boundingBox": {"left": 10, "top": 70, "width": 100, "height": 20}},
            {"text": "Total 6,500.00 900.00", "confidencePercent": 98.0, "boundingBox": {"left": 10, "top": 90, "width": 100, "height": 20}},
        ]
    }
    evidence = {"documentType": "PAYSLIP", "sha256": "0" * 64, "acceptedVersion": 1}
    client = {"firstName": "Amelia", "lastName": "Tan", "version": 1}
    candidates = media.mapped_candidates({"pages": [page]}, client, evidence)

    by_field = {c["fieldKey"]: c for c in candidates}
    assert "monthlyBaseSalary" in by_field
    assert by_field["monthlyBaseSalary"]["extractedValue"] == "6,000.00"
    assert by_field["monthlyBaseSalary"]["currency"] == "SGD"

    assert "allowanceAmount" in by_field
    assert by_field["allowanceAmount"]["extractedValue"] == "500.00"
    assert by_field["allowanceAmount"]["currency"] == "SGD"

    assert "incomeAmount" in by_field
    assert by_field["incomeAmount"]["extractedValue"] == "6,500.00"
    assert by_field["incomeAmount"]["currency"] == "SGD"
    assert by_field["incomeAmount"]["incomePeriod"] == "MONTHLY"

    assert "monthlyNetPay" in by_field
    assert "5,600" in by_field["monthlyNetPay"]["extractedValue"]

    # Grounded extraction: never infer annual gross salary
    assert not any(c.get("incomePeriod") == "ANNUAL" for c in candidates)

