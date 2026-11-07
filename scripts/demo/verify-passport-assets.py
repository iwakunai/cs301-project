"""Format conversion and actual OCR checks for image-generated specimens.

Run in the backend Docker image with the project mounted at /work.
Original PNG pixels are unchanged. No runtime database writes.
"""
import hashlib
import json
import sys
from pathlib import Path
from PIL import Image
sys.path.insert(0, "/app")
from app import media

ROOT = Path(__file__).resolve().parents[2]
checks = []
for profile in json.loads((ROOT / "demo-pack/client-profiles.json").read_text()):
    name = f'{profile["clientId"]}-{profile["firstName"]}-{profile["lastName"]}'
    folder = ROOT / "demo-pack/01-client-documents" / name
    png = folder / "01-passport.png"
    with Image.open(png) as original:
        image = original.convert("RGB")
        image.save(folder / "01-passport.jpg", quality=95)
        image.save(folder / "01-passport.pdf", resolution=150)
    result = media.document(png, "image/png")
    text = result["rawText"]
    for expected in (profile["firstName"], profile["lastName"], profile["address"], "1990-04-15"):
        if expected.casefold() not in text.casefold():
            raise RuntimeError(f'{name}: OCR did not preserve {expected!r}')
    candidates = media.mapped_candidates(result, profile, {"sha256": hashlib.sha256(png.read_bytes()).hexdigest(), "acceptedVersion": 1})
    checks.append({"file": str(png.relative_to(ROOT / "demo-pack")), "provider": result["provider"],
        "actualText": text, "candidates": candidates, "sourceSha256": hashlib.sha256(png.read_bytes()).hexdigest(),
        "mappedFields": [item["fieldKey"] for item in candidates],
        "generator": "built-in image generation", "fictionalIssuingCountry": "Republic of Meridia"})
(ROOT / "demo-pack/passport-ocr-receipt.json").write_text(json.dumps({"passed": True,
    "checks": checks, "scope": "four new original PNG scans; format conversion; explicit-label review candidates",
    "notice": "No travel validity or bank verification; portrait/background noise and layout candidates require human review."}, indent=2))
print(json.dumps({"passed": True, "passports": len(checks), "mappedFields": [x["mappedFields"] for x in checks]}))
