"""Actual local model check using the actual recognized meeting transcript."""
import hashlib
import os
import json
import sys
import time
from pathlib import Path
sys.path.insert(0, "/app")
from app import ai
ROOT = Path(os.getenv("DEMO_INPUT_ROOT", str(Path(__file__).resolve().parents[1] / "demo-pack")))
receipt = json.loads((ROOT / "long-meeting-transcription-receipt.json").read_text())
text = receipt["transcribedText"]
client = json.loads((ROOT / "client-profiles.json").read_text())[0]
start = time.monotonic()
try:
    result = ai.process({"transcribedText": text}, client)
    minimized = ai.minimize(text, client)
    if not all(quote in minimized for quote in result["sourceEvidenceQuotes"]):
        raise RuntimeError("Output quote was not grounded in the minimized source")
    categories = {item["category"] for item in result["structuredFacts"]}
    checks = {"allQuotesGrounded": True, "concernCaptured": "CONCERN" in categories,
        "requestCaptured": "REQUEST" in categories,
        "commitmentCaptured": bool(categories & {"AGENT_COMMITMENT", "CLIENT_COMMITMENT", "UNATTRIBUTED_COMMITMENT"}),
        "explicitDeadlineCaptured": "DEADLINE" in categories,
        "followUpPreservedWithoutInventedDate": bool(result.get("proposedUndatedTasks")),
        "unlabelledSpeakersRemainUnknown": all(item.get("speaker", "UNKNOWN") == "UNKNOWN" for item in result["structuredFacts"])}
    report = {"passed": True, "coverageChecks": checks, "coverageChecksPassed": all(checks.values()),
        "semanticQualityApproved": False,
        "scope": "actual local model over actual Whisper transcript, not HTTP approval",
        "transcriptSha256": hashlib.sha256(text.encode()).hexdigest(),
        "elapsedSeconds": round(time.monotonic()-start, 2), "result": result,
        "notice": "Successful inference/grounded quotes/category presence are not semantic acceptance. Review coverageChecks and actual output. Unknown speakers and yearless dates require explicit Agent clarification."}
except Exception as exc:
    report = {"passed": False, "scope": "actual local provider test", "error": type(exc).__name__,
        "message": str(exc), "elapsedSeconds": round(time.monotonic()-start, 2),
        "notice": "No substitute fixture result. Use the supported retry/manual-review path."}
(ROOT / "long-meeting-ai-receipt.json").write_text(json.dumps(report, indent=2))
print(json.dumps({"passed": report["passed"], "coverageChecksPassed": report.get("coverageChecksPassed", False), "semanticQualityApproved": False, "elapsedSeconds": report["elapsedSeconds"]}))
