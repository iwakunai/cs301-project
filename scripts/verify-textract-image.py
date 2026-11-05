"""Read-only, network-disabled arm64 Lambda image check. No AWS credentials/providers."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

CHECK = '''import hashlib, importlib, io, json, os, platform, sys, wave
from pathlib import Path
from PIL import Image
from app.document_decode import dimensions
from app.media import MediaError
assert platform.machine() == "aarch64"
for name, digest in json.load(sys.stdin).items():
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, "Image source differs: " + name
image = Image.new("RGB", (200, 300), "white")
for mime, format in [("image/png", "PNG"), ("image/jpeg", "JPEG"), ("image/tiff", "TIFF"), ("application/pdf", "PDF")]:
    output = io.BytesIO()
    image.save(output, format=format)
    result = dimensions(output.getvalue(), mime)
    assert len(result) == 1 and min(result[1]) > 0
output = io.BytesIO()
image.save(output, format="TIFF", save_all=True, append_images=[image]*10)
try:
    dimensions(output.getvalue(), "image/tiff")
except MediaError:
    pass
else:
    raise AssertionError("Oversized page count accepted")
from app.audio_decode import prepare_audio
audio = io.BytesIO()
with wave.open(audio, "wb") as stream:
    stream.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
    stream.writeframes(b"\\x00\\x01" * 16000)
normalized, duration = prepare_audio(audio.getvalue(), "audio/wav")
assert normalized.startswith(b"RIFF") and .8 <= duration <= 1.2
modules = ("core", "publisher", "capture", "audit_writer", "auth_worker", "manifest", "fetch", "processor",
           "email_adapter", "wa_adapter", "audio_start", "audio_result", "doc_start", "doc_result", "ai_worker",
           "reminder_due", "reminder_worker", "due_sweep", "kyc_worker", "notify_worker", "feedback_worker")
for module in modules:
    saved = {key: os.environ.pop(key) for key in tuple(os.environ) if module == "manifest" and key.startswith("AURORA_")}
    importlib.import_module("app.lambda_handlers."+module)
    os.environ.update(saved)
print("arm64: source hashes, PNG/JPEG/TIFF/PDF decoding, page-limit refusal, existing WAV decoding and all21handler imports pass; networking disabled")
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", help="Locally built Lambda image tag/digest")
    args = parser.parse_args()
    if not args.image or args.image.startswith("-"):
        parser.error("An image name is required")
    env = {"AWS_ADAPTERS_ENABLED": "1", "AWS_EC2_METADATA_DISABLED": "true",
        "AURORA_CLUSTER_ARN": "arn:aws:rds:ap-southeast-1:123456789012:cluster:synthetic",
        "AURORA_SECRET_ARN": "arn:aws:secretsmanager:ap-southeast-1:123456789012:secret:synthetic",
        "AURORA_DATABASE": "crm", "COGNITO_USER_POOL_ID": "ap-southeast-1_Synthetic", "COGNITO_CLIENT_ID": "synthetic",
        "AUTH_ALLOWED_ORIGINS": "https://synthetic.invalid",
        "BEDROCK_MODEL_ARN": "arn:aws:bedrock:ap-southeast-1::foundation-model/synthetic"}
    command = ["docker", "run", "--rm", "-i", "--pull=never", "--network", "none", "--read-only", "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
               "--platform", "linux/arm64", "--entrypoint", "python"]
    for key, value in env.items():
        command += ["-e", key+"="+value]
    backend = Path(__file__).resolve().parents[1] / "backend"
    expected = {path.relative_to(backend).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in (backend/"app").rglob("*.py")}
    result = subprocess.run(command+[args.image, "-c", CHECK], input=json.dumps(expected), capture_output=True, text=True, timeout=180)
    print(result.stdout, end="")
    if result.returncode:
        print(result.stderr, end="")
        raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()
