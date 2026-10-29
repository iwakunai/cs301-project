"""Refresh portable demo documentation and hash inventory; no runtime writes."""
import hashlib
import json
from pathlib import Path
import urllib.request
ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / ("demo-pack" if (ROOT / "demo-pack").is_dir() else "Scrooge-CRM-Demo-Pack")

history = PACK / "09-verification-history"
history.mkdir(exist_ok=True)
old = PACK / "asset-validation-receipt.json"
if old.exists():
    old.replace(history / old.name)
(history / "README.md").write_text("# Earlier asset checks\n\nThese receipts describe earlier document/audio versions before redesign or December 2026 regeneration. Check input hashes; historical checks do not certify changed assets. They are historical, not acceptance of the current passport/document pixels. Current checks are passport-ocr-receipt.json, document-ocr-receipt.json, UHNW receipts and the neural audio receipts.\n", encoding="utf-8")

readme = PACK / "README.md"
text = readme.read_text(encoding="utf-8")
for broken, corrected in [("â€”", "—"), ("â€“", "–"), ("â€™", "’"), ("â€œ", "“"), ("â€\u009d", "”")]:
    text = text.replace(broken, corrected)
if "## Presentation and verification" not in text:
    text += """
## Presentation and verification

Open INDEX.html, then the 15-minute presentation plan and input/KYC test matrix in 08-demo-guides. They explain what to upload, what code consumes it, what should be flagged and which rows have actual test receipts. The AWS migration guide is included too; code-file references require the application checkout.

Meeting recordings, calls and voice memos belong in **Interactions & AI**. Follow-Up Tasks holds approved actions that arise afterward, linked to the interaction. The long recording is an input conversation; its reference transcript is not an approved meeting note. Natural dates and speaker labels require human review because the current transcription provider does not diarize speakers.

The four passport pages use the invented Republic of Meridia and visibly say NOT VALID. Their residence panel is explicitly CRM test data, not a real passport field standard. Supporting documents have distinct issuer-appropriate layouts. Use JPEG or a small PDF for chat attachments; a large passport PNG and the four-minute meeting belong in direct uploads because chat attachments have a 1 MiB combined limit.

Current real tests include actual chat text/voice/image intake and actual good/contradictory KYC HTTP workflows. The earlier explicit reset restored clean starting data. Later actual uploaded/approved test outcomes are retained; no final reset erases the prepared rehearsal. Rehearse through the real UI/API, never insert successful outcomes directly.
"""
readme.write_text(text, encoding="utf-8")

day = "2026-10-07"
with urllib.request.urlopen(f"http://127.0.0.1:8001/exports/{day}", timeout=10) as response:
    manifest = json.load(response)
with urllib.request.urlopen(f"http://127.0.0.1:8001/objects/{day}/{manifest['version']}", timeout=10) as response:
    data = response.read()
if hashlib.sha256(data).hexdigest() != manifest["sha256"]:
    raise RuntimeError("Actual source bytes did not match manifest")
source = PACK / "05-mainframe-source"
source.mkdir(exist_ok=True)
(source / f"complete-export-{day}.json").write_bytes(data)
(source / f"manifest-{day}.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
(source / "README.md").write_text("# Independent source examples\n\ncomplete-export-2026-10-07.json and its manifest were retrieved from the actual local independent source and SHA-256 checked. The other JSON is the seed source reference. The Admin import worker fetches a completed day through the source API; the UI does not offer an arbitrary JSON upload. These are synthetic balances/transactions, never money movement.\n", encoding="utf-8")
excluded = {"asset-inventory.json", "FILE-INVENTORY.json", "INDEX.html"}
files = [{"path": p.relative_to(PACK).as_posix(), "bytes": p.stat().st_size,
          "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in sorted(PACK.rglob("*"))
         if p.is_file() and p.name not in excluded]
(PACK / "asset-inventory.json").write_text(json.dumps({"syntheticOnly": True,
    "generatedForDate": "2026-10-08", "excludedGeneratedFiles": sorted(excluded), "files": files}, indent=2), encoding="utf-8")
print(json.dumps({"files": len(files), "sourceHashVerified": True}))
