"""Run inside worker container: actual synthetic image/PDF + spoken WAV providers.

docker compose exec -T worker python /tmp/media-smoke.py after docker cp this
script into the worker. No real clients, APIs, accounts or external speech data.
"""
import sys
sys.path.insert(0, "/app")
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import time
import os
import resource
import shutil
from PIL import Image, ImageDraw, ImageFont
from app import media

with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    image = Image.new("RGB", (1300, 400), "white")
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 38)
    ImageDraw.Draw(image).multiline_text((40, 40), "First name: Synthetic\nLast name: Person\nAddress: 10 Synthetic Street", fill="black", font=font, spacing=24)
    receipts = []
    for name, mime in [("document.png", "image/png"), ("document.pdf", "application/pdf"), ("document.jpg", "image/jpeg"), ("document.tiff", "image/tiff")]:
        path = root / name; image.save(path)
        started = time.monotonic()
        result = media.process("DOCUMENT", path, mime)
        assert "First name: Synthetic" in result["rawText"] and "10 Synthetic Street" in result["rawText"], result
        assert result["sourceSha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
        receipts.append({"format": mime, "provider": result["provider"], "actualText": result["rawText"], "pages": len(result["pages"]), "elapsedSeconds": round(time.monotonic()-started,2)})
    wav = root / "synthetic.wav"
    spoken = "Hello. This is a synthetic bank training recording. Please schedule a follow up meeting next week."
    subprocess.run(["espeak-ng", "-v", "en-us", "-s", "140", "-w", str(wav), spoken], check=True)
    for name, mime in [("synthetic.wav", "audio/wav"), ("synthetic.webm", "audio/webm"), ("synthetic.ogg", "audio/ogg")]:
        path = root / name
        if path != wav:
            subprocess.run(["ffmpeg", "-v", "error", "-i", str(wav), "-c:a", "libopus", str(path)], check=True)
        started = time.monotonic()
        result = media.process("AUDIO", path, mime)
        assert "synthetic" in result["transcribedText"].lower(), result
        assert "meeting" in result["transcribedText"].lower(), result
        assert result["sourceSha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
        receipts.append({"format": mime, "provider": result["provider"], "model": result["model"], "actualTranscript": result["transcribedText"], "durationSeconds": result["durationSeconds"], "segmentCount": len(result["transcriptSegments"]), "elapsedSeconds": round(time.monotonic()-started,2)})
    receipt = {"passed": True, "syntheticOnly": True, "awsCalls": False, "offlineModelCacheOnly": os.getenv("MEDIA_OFFLINE")=="1", "peakChildRssMiB": round(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss/1024,1), "checks": receipts}
    if os.getenv("MEDIA_SAMPLE_DIR"):
        samples=Path(os.environ["MEDIA_SAMPLE_DIR"]); samples.mkdir(parents=True,exist_ok=True)
        for sample in root.iterdir(): shutil.copy2(sample,samples/sample.name)
    if os.getenv("MEDIA_RECEIPT_PATH"):
        Path(os.environ["MEDIA_RECEIPT_PATH"]).write_text(json.dumps(receipt,indent=2))
    print(json.dumps(receipt, indent=2))
