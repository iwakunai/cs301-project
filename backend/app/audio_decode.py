"""Bounded native audio normalization; no local speech model in the cloud image."""
import math
import os
import subprocess
import tempfile
import wave
from pathlib import Path

from .media import MediaError

MAX_BYTES = 20 * 1024 * 1024
EXTENSIONS = {"audio/wav": ".wav", "audio/x-wav": ".wav", "audio/mpeg": ".mp3", "audio/mp4": ".mp4",
              "audio/ogg": ".ogg", "audio/flac": ".flac", "audio/webm": ".webm"}


def prepare_audio(data, mime_type, temp_directory=None):
    if not isinstance(data, bytes) or not 0 < len(data) <= MAX_BYTES or mime_type not in EXTENSIONS:
        raise MediaError("AUDIO_LIMIT", "Choose a supported recording within 20 MiB.")
    with tempfile.TemporaryDirectory(prefix="crm-audio-", dir=temp_directory) as folder:
        original, output = Path(folder) / ("input" + EXTENSIONS[mime_type]), Path(folder) / "normalized.wav"
        original.write_bytes(data)
        try:
            subprocess.run([os.getenv("AUDIO_FFMPEG", "/usr/local/bin/ffmpeg"), "-nostdin", "-v", "error", "-y",
                "-protocol_whitelist", "file,pipe", "-threads", "1", "-i", str(original), "-t", "601", "-vn", "-ac", "1", "-ar", "16000",
                "-c:a", "pcm_s16le", "-fs", str(MAX_BYTES), str(output)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=45, check=True)
            if not 0 < output.stat().st_size <= MAX_BYTES:
                raise ValueError()
            with wave.open(str(output), "rb") as decoded:
                duration = decoded.getnframes() / decoded.getframerate()
                if (decoded.getnchannels(), decoded.getsampwidth(), decoded.getframerate(), decoded.getcomptype()) != (1, 2, 16000, "NONE"):
                    raise ValueError()
                if not math.isfinite(duration) or not 0 < duration <= 600:
                    raise MediaError("AUDIO_LIMIT", "Recordings are limited to ten minutes.")
            return output.read_bytes(), duration
        except subprocess.TimeoutExpired:
            raise MediaError("AUDIO_DECODE_TIMEOUT", "Recording could not be decoded within the processing limit.") from None
        except (OSError, ValueError, wave.Error, subprocess.CalledProcessError):
            raise MediaError("AUDIO_DECODE_FAILED", "Recording could not be decoded; choose another supported file.") from None
