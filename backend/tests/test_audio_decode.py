"""Local native decoder checks using generated tone bytes, never speech/model calls."""
import io
import os
import shutil
import subprocess
import wave

import pytest

from app.audio_decode import prepare_audio
from app.media import MediaError


def wav(seconds=1):
    out = io.BytesIO()
    with wave.open(out, "wb") as stream:
        stream.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        stream.writeframes(b"\x00\x01" * (16000 * seconds))
    return out.getvalue()


@pytest.fixture
def ffmpeg(monkeypatch):
    binary = shutil.which("ffmpeg")
    if not binary:
        pytest.skip("Native fixture encoder requires ffmpeg")
    monkeypatch.setenv("AUDIO_FFMPEG", binary)
    return binary


@pytest.mark.parametrize("mime,extension,codec", [("audio/wav", "wav", "pcm_s16le"), ("audio/mpeg", "mp3", "libmp3lame"),
    ("audio/mp4", "m4a", "aac"), ("audio/ogg", "ogg", "libvorbis"), ("audio/flac", "flac", "flac"), ("audio/webm", "webm", "libopus")])
def test_supported_containers_normalize_to_bounded_pcm(ffmpeg, tmp_path, mime, extension, codec):
    original, encoded = tmp_path / "original.wav", tmp_path / ("recording." + extension)
    original.write_bytes(wav())
    subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-i", str(original), "-c:a", codec, str(encoded)],
        check=True, timeout=15, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    data, duration = prepare_audio(encoded.read_bytes(), mime, tmp_path)
    assert data.startswith(b"RIFF") and 0.8 <= duration <= 1.2
    assert not list(tmp_path.glob("crm-audio-*"))


def test_over_duration_invalid_input_and_timeout_fail_visibly(ffmpeg, tmp_path, monkeypatch):
    with pytest.raises(MediaError, match="ten minutes"):
        prepare_audio(wav(601), "audio/wav", tmp_path)
    with pytest.raises(MediaError):
        prepare_audio(b"not audio", "audio/wav", tmp_path)
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("synthetic", 45)
    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(MediaError) as error:
        prepare_audio(wav(), "audio/wav", tmp_path)
    assert error.value.code == "AUDIO_DECODE_TIMEOUT"
    assert not list(tmp_path.glob("crm-audio-*"))
