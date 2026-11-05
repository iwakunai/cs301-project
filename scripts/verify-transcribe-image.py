"""Synthetic, network-disabled arm64 image check. No AWS credentials or provider calls."""
import argparse
import base64
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

CASES = [("wav", "pcm_s16le", "audio/wav"), ("mp3", "libmp3lame", "audio/mpeg"),
         ("m4a", "aac", "audio/mp4"), ("ogg", "libvorbis", "audio/ogg"),
         ("flac", "flac", "audio/flac"), ("webm", "libopus", "audio/webm")]

CHECK = '''import base64, importlib, json, os, platform, sys
from app.audio_decode import prepare_audio
assert platform.machine() == "aarch64"
for case in json.load(sys.stdin):
    data, duration = prepare_audio(base64.b64decode(case["data"], validate=True), case["mime"])
    assert data.startswith(b"RIFF") and .8 <= duration <= 1.2
for module in ("core", "publisher", "capture", "audit_writer", "auth_worker", "manifest", "fetch", "processor", "email_adapter", "wa_adapter", "audio_start", "audio_result"):
    saved = {key: os.environ.pop(key) for key in tuple(os.environ) if module == "manifest" and key.startswith("AURORA_")}
    importlib.import_module("app.lambda_handlers." + module)
    os.environ.update(saved)
assert not any(name in sys.modules for name in ("faster_whisper", "whisper", "ollama"))
print("arm64: six containers plus durationless WebM decode; 12 handlers import without local models")
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", help="locally built localhost/crm-lambda:<git SHA>")
    args = parser.parse_args()
    if not re.fullmatch(r"localhost/crm-lambda:[a-f0-9]{40}", args.image):
        parser.error("Use the build-only image reference; this check never pulls cloud images")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        parser.error("Install ffmpeg to encode synthetic fixtures")
    fixture_root = None
    if os.name == "nt":
        # Docker Desktop may not share the user's protected AppData temporary directory.
        fixture_root = Path(__file__).resolve().parents[1] / "backend" / ".local" / "image-checks"
        fixture_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="crm-audio-image-", dir=fixture_root) as directory:
        folder = Path(directory)
        out = io.BytesIO()
        with wave.open(out, "wb") as tone:
            tone.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            tone.writeframes(b"\x00\x01" * 16000)
        original = folder / "original.wav"
        original.write_bytes(out.getvalue())
        cases = []
        for extension, codec, mime in CASES:
            target = folder / ("test." + extension)
            subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-i", str(original), "-c:a", codec, str(target)], check=True, timeout=15)
            cases.append({"data": base64.b64encode(target.read_bytes()).decode(), "mime": mime})
        # Writing to a pipe creates MediaRecorder-like WebM without a seekable duration header.
        streamed = subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-i", str(original), "-c:a", "libopus", "-f", "webm", "pipe:1"],
                                  check=True, capture_output=True, timeout=15).stdout
        (folder / "stream.webm").write_bytes(streamed)
        cases.append({"data": base64.b64encode(streamed).decode(), "mime": "audio/webm"})
        env = {"APP_ENV": "aws", "AWS_ADAPTERS_ENABLED": "1", "AWS_EC2_METADATA_DISABLED": "true",
            "AURORA_CLUSTER_ARN": "arn:aws:rds:ap-southeast-1:123456789012:cluster:synthetic",
            "AURORA_SECRET_ARN": "arn:aws:secretsmanager:ap-southeast-1:123456789012:secret:synthetic",
            "AURORA_DATABASE": "crm", "COGNITO_USER_POOL_ID": "ap-southeast-1_Synthetic", "COGNITO_CLIENT_ID": "synthetic",
            "AUTH_ALLOWED_ORIGINS": "https://crm.example.test"}
        command = ["docker", "run", "--rm", "-i", "--pull=never", "--platform=linux/arm64", "--network=none", "--read-only",
                   "--tmpfs", "/tmp:rw,size=128m", "--entrypoint", "python"]
        for key, value in env.items():
            command += ["--env", key + "=" + value]
        subprocess.run([*command, args.image, "-c", CHECK], input=json.dumps(cases).encode(), check=True, timeout=120)


if __name__ == "__main__":
    main()
