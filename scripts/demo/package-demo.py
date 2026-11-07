"""Build a browseable, verified ZIP of synthetic demonstration inputs only."""
import hashlib
import html
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[2]
PACK = ROOT / ("demo-pack" if (ROOT / "demo-pack").is_dir() else "Scrooge-CRM-Demo-Pack")
GENERATED = {"INDEX.html", "FILE-INVENTORY.json"}


def build():
    if not PACK.is_dir():
        raise SystemExit("Generate demo-pack before packaging it.")
    files = sorted(p for p in PACK.rglob("*") if p.is_file() and p.name not in GENERATED)
    if not files:
        raise SystemExit("Cannot package an empty demo pack.")
    inventory = [{"path": p.relative_to(PACK).as_posix(), "bytes": p.stat().st_size,
                  "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in files]
    (PACK / "FILE-INVENTORY.json").write_text(json.dumps({"syntheticOnly": True,
        "generatedArtifactsExcludedFromHashes": sorted(GENERATED), "files": inventory}, indent=2), encoding="utf-8")
    cards = []
    for item in inventory:
        path = item["path"]
        escaped = html.escape(path, quote=True)
        suffix = Path(path).suffix.lower()
        preview = ""
        if suffix in {".png", ".jpg", ".jpeg"}:
            preview = f'<a href="{escaped}"><img loading="lazy" src="{escaped}" alt="{escaped}"></a>'
        elif suffix in {".wav", ".mp3", ".ogg", ".webm"}:
            preview = f'<audio controls preload="none" src="{escaped}"></audio>'
        cards.append(f'<article><h2><a href="{escaped}">{escaped}</a></h2>{preview}<p>{item["bytes"]:,} bytes</p></article>')
    (PACK / "INDEX.html").write_text('''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Scrooge CRM demo inputs</title>
<style>body{font:17px system-ui;background:#f3f5f8;color:#17243b;margin:32px auto;max-width:1200px;padding:0 20px}h1{font-size:32px}section{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:20px}article{background:white;border:1px solid #d9e0ea;border-radius:12px;padding:20px;overflow-wrap:anywhere}h2{font-size:17px}img{width:100%;max-height:460px;object-fit:contain}audio{width:100%}a{color:#2358b7}</style>
<h1>Synthetic demo inputs</h1><p>These are fictional training records and generated voices. They are not valid identity or financial documents. Upload originals through the CRM; provider results and human decisions must be produced by the application.</p>
<p><a href="08-demo-guides/PROJECT-DEMO-PLAN-15-MINUTES.html">Start with the 15-minute demo plan</a> · <a href="08-demo-guides/INPUTS-AND-KYC-TEST-MATRIX.html">Input and KYC test matrix</a> · <a href="08-demo-guides/AWS-MIGRATION.html">AWS migration plan</a></p>
<p>Read <a href="README.md">README.md</a> for scenario order and the expected checks. PDF originals open separately. Audio controls play the actual generated recordings.</p><section>''' + "".join(cards) + "</section></html>", encoding="utf-8")
    destination = ROOT / "Scrooge-CRM-Demo-Pack.zip"
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(PACK.rglob("*")):
            if path.is_file():
                archive.write(path, Path("Scrooge-CRM-Demo-Pack") / path.relative_to(PACK))
    with zipfile.ZipFile(destination) as archive:
        assert archive.testzip() is None
        for item in inventory:
            data = archive.read("Scrooge-CRM-Demo-Pack/" + item["path"])
            assert hashlib.sha256(data).hexdigest() == item["sha256"]
        count = len(archive.namelist())
    print(json.dumps({"zip": str(destination), "members": count, "inputFiles": len(inventory),
                      "verified": True, "bytes": destination.stat().st_size}, indent=2))


if __name__ == "__main__":
    build()
