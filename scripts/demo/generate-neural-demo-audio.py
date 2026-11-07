"""Piper neural demo speech in an isolated temporary Docker container.

docker run --rm -v "${PWD}:/work" -v scrooge-demo-piper-models:/piper-models --entrypoint sh scrooge-bank-crm-local-api -c 'pip install --no-cache-dir piper-tts==1.8.0 && python /work/scripts/demo/generate-neural-demo-audio.py'
Model downloads only; no recordings or user data sent to an external provider.
"""
import hashlib
import importlib.metadata
import io
import json
import os
from pathlib import Path
import re
import subprocess
import urllib.request
import wave

from piper import PiperVoice, SynthesisConfig

PROJECT = Path(__file__).resolve().parents[2]
ROOT = Path(os.getenv("DEMO_PACK_ROOT", str(next(
    (folder for folder in (PROJECT / "demo-pack", PROJECT / "Scrooge-CRM-Demo-Pack") if folder.is_dir()),
    PROJECT / "demo-pack"))))
CACHE = Path(os.getenv("PIPER_MODEL_CACHE", "/piper-models"))
VOICES = {"Agent": ("en_US-ryan-medium", "en/en_US/ryan/medium"), "Client": ("en_US-ljspeech-medium", "en/en_US/ljspeech/medium")}
BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"


def download(url, path):
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(url, timeout=90) as source, path.open("wb") as target:
            while chunk := source.read(1024 * 1024):
                target.write(chunk)


def main():
    # Preserve receipts for earlier exact bytes before synthesizing replacements.
    history = ROOT / "09-verification-history" / "audio-before-december-2026"
    history.mkdir(parents=True, exist_ok=True)
    for name in ("neural-audio-receipt.json", "neural-audio-transcription-receipt.json", "long-meeting-transcription-receipt.json"):
        old = ROOT / name
        if old.is_file():
            digest = hashlib.sha256(old.read_bytes()).hexdigest()
            saved = history / f"{old.stem}-{digest[:12]}.json"
            if not saved.exists(): saved.write_bytes(old.read_bytes())
    (history / "README.txt").write_text("Historical receipts for earlier recording bytes; their source hashes do not describe regenerated December 2026 assets. Reference scripts are not recognition results.\n")
    conversational = {
        "03-voice-memos/amelia-client-request": [("Client", "Hi Sarah. Any update on my application? Could you get back to me by Monday, December fourteenth, two thousand twenty six? I'll send my payslip on Tuesday, December fifteenth, two thousand twenty six.")],
        "03-voice-memos/priya-agent-meeting-notes": [("Agent", "I spoke with Priya on December tenth, two thousand twenty six. Her funds come from her salary. I still need to check her address proof and payslip.")],
        "03-voice-memos/lucas-ambiguous-follow-up": [("Client", "Hey Wei Ming, could you give me a call after December fifteenth, two thousand twenty six? I'm not sure which documents you still need from me.")],
        "03-meeting-audio/amelia-onboarding-meeting": [
            ("Agent", "Hi Amelia. Good to see you again. How's your week going? Have you got a few minutes to go through the application together?"),
            ("Client", "Hi Sarah. Yes, of course. It's been a busy week, but I'm glad we could find a time. I've been wondering where things stand."),
            ("Agent", "We've received your passport and the bank statement you sent over. I haven't completed the review yet. There are a couple of things I'd like to check with you first."),
            ("Client", "Okay. I'm a bit concerned about the timeline. I'd hoped to have everything sorted this month. Is there anything holding it up that I can help with?"),
            ("Agent", "The main thing is your current address. Your profile says twenty four Demo Crescent, but one of the utility bills says ninety nine Conflicting Road. Which one should we be using?"),
            ("Client", "Twenty four Demo Crescent is the right one. I moved earlier this year. I think that older bill was still in the folder and I attached it without checking."),
            ("Agent", "That explains it. I won't use the old bill to change your address. Could you send a recent bill showing Demo Crescent so I can check the address and the issue date?"),
            ("Client", "Yes. I've got the latest utility bill on my laptop. I'll send that over after this call. The postcode is zero one eight eight eight eight, if you need to check it."),
            ("Agent", "Thanks. I'll compare the new bill with what you've told me. We also need your latest payslip. The statement is useful, but it doesn't give us the employment details by itself."),
            ("Client", "Right. I work for Example Software. My basic salary is six thousand dollars a month, with a five hundred dollar allowance. After the deduction, my take home pay is five thousand six hundred."),
            ("Agent", "And the money you're putting into this account comes from that employment income? I want to make sure I've understood the source of the funds rather than just assuming it from the statement."),
            ("Client", "Yes, it comes from my salary and the savings I've built up. I'm not transferring a gift or proceeds from a property sale. The twenty five thousand on that statement is part of those savings."),
            ("Agent", "That's helpful. For the broader wealth declaration, you've listed salary savings as well. Does that include money in other accounts and investments, rather than only this checking account?"),
            ("Client", "Exactly. The total is across my savings and a small investment portfolio. I don't mean that all of it is sitting in that one account. Let me know if you need another statement for any of it."),
            ("Agent", "I'll check what evidence is needed for the sources you've declared and let you know if something's missing. For now, please send the recent address bill and the November payslip."),
            ("Client", "I can send the bill today. I'll need to download the payslip from the employee portal. Could I get that to you by Tuesday, December fifteenth, two thousand twenty six?"),
            ("Agent", "Yes, December fifteenth, two thousand twenty six works. I'll make a note that you're sending the payslip by then. If you run into a problem getting it, just let me know rather than sending an older one."),
            ("Client", "Will do. Also, I'm a little nervous about sending personal documents around. Is there a way to send them through the application instead of attaching everything to a long email thread?"),
            ("Agent", "You can use the upload option for the documents we need. Please only send the relevant pages. I'll review the originals and the details we've extracted before anything is approved."),
            ("Client", "That sounds better. I'd appreciate a quick update even if the review isn't finished yet. Otherwise I keep checking my inbox and wondering whether I've missed something."),
            ("Agent", "Of course. I'll send you a progress update by Monday, December fourteenth, two thousand twenty six. That'll cover what's received, anything still missing, and the next step. I won't promise approval before the review is done."),
            ("Client", "Thanks, Sarah. Could we also have a short call next week? Maybe Tuesday afternoon, once I've sent the payslip. I'm usually free after three."),
            ("Agent", "Tuesday afternoon might work, but let me check my calendar before we settle on a time. I'll confirm the date and time in the update, so we don't end up with two different expectations."),
            ("Client", "Great. So I'll send the new utility bill today and the payslip by December fifteenth, two thousand twenty six. You'll give me an update on December fourteenth, two thousand twenty six and confirm whether we can speak on Tuesday."),
            ("Agent", "That's right. I'll also check the address discrepancy and the funding evidence, and let you know if we need anything else. Thanks for walking through it with me."),
            ("Client", "No problem. Thanks for explaining it. I feel much clearer about what happens next. I'll look out for your message on Monday. Speak soon!")],
        "03-meeting-audio/daniel-document-follow-up": [("Agent", "Hi Daniel. Thanks for sending your documents."), ("Client", "No problem. Did you have a chance to look at them?"), ("Agent", "Yes. The address on your bill doesn't match what we have on file."), ("Client", "Oh, I moved last month. I think I sent you the old bill."), ("Agent", "Could you send a recent one with your new address?"), ("Client", "Sure, I'll send it over on Tuesday, December fifteenth, two thousand twenty six."), ("Agent", "Thanks. I'll check it when it comes in and give you a call."), ("Client", "Sounds good. I'm free on Wednesday, December sixteenth, two thousand twenty six, after three.")],
    }
    for name, turns in conversational.items():
        destination = ROOT / f"{name}-transcript.txt"
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text("REFERENCE TRANSCRIPT — SYNTHETIC DECEMBER 2026 SCENARIO\n\n" + "\n\n".join(f"{speaker}: {text}" for speaker, text in turns))
    CACHE.mkdir(parents=True, exist_ok=True)
    # The backend image runs non-root. Docker mount permissions can differ.
    voices = {}
    provenance = []
    for speaker, (name, location) in VOICES.items():
        model = CACHE / f"{name}.onnx"
        download(f"{BASE}{location}/{name}.onnx", model)
        download(f"{BASE}{location}/{name}.onnx.json", Path(str(model) + ".json"))
        card = ROOT / "06-audio-provenance" / f"{name}-MODEL_CARD.txt"
        download(f"{BASE}{location}/MODEL_CARD", card)
        voices[speaker] = PiperVoice.load(str(model), use_cuda=False)
        provenance.append({"role": speaker, "voice": name, "modelUrl": f"{BASE}{location}/{name}.onnx", "modelCardUrl": f"{BASE}{location}/MODEL_CARD", "modelSha256": hashlib.sha256(model.read_bytes()).hexdigest(), "modelBytes": model.stat().st_size, "card": card.read_text()})
    files = []
    for folder in [ROOT / "03-meeting-audio", ROOT / "03-voice-memos"]:
        for transcript in sorted(folder.glob("*-transcript.txt")):
            turns = re.findall(r"^(Agent|Client): (.+)$", transcript.read_text(), re.MULTILINE)
            if not turns:
                raise ValueError(f"No speaking turns: {transcript}")
            frames = []
            rate = None
            for speaker, text in turns:
                buf = io.BytesIO()
                with wave.open(buf, "wb") as output:
                    voices[speaker].synthesize_wav(text, output, syn_config=SynthesisConfig(length_scale=1.07, noise_scale=0.55, noise_w_scale=0.7, normalize_audio=True))
                buf.seek(0)
                with wave.open(buf) as output:
                    current_rate = output.getframerate()
                    if rate and current_rate != rate:
                        raise ValueError("Voice sample rates must match")
                    rate = current_rate
                    frames.extend([output.readframes(output.getnframes()), b"\x00" * int(rate * 0.6) * 2])
            name = transcript.name.replace("-transcript.txt", "")
            wav_path = folder / f"{name}.wav"
            with wave.open(str(wav_path), "wb") as output:
                output.setnchannels(1); output.setsampwidth(2); output.setframerate(rate)
                output.writeframes(b"".join(frames))
            webm = folder / f"{name}.webm"
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(wav_path), "-c:a", "libopus", "-b:a", "64k", str(webm)], check=True)
            with wave.open(str(wav_path)) as output:
                duration = round(output.getnframes() / output.getframerate(), 2)
            files.append({"wav": str(wav_path.relative_to(ROOT)), "webm": str(webm.relative_to(ROOT)), "durationSeconds": duration, "speakerTurns": len(turns), "sampleRate": rate, "sha256Wav": hashlib.sha256(wav_path.read_bytes()).hexdigest(), "sha256Webm": hashlib.sha256(webm.read_bytes()).hexdigest()})
    receipt = {"provider": "PIPER_LOCAL_NEURAL", "piperVersion": importlib.metadata.version("piper-tts"), "engineLicense": "GPL-3.0", "engineSource": "https://github.com/OHF-Voice/piper1-gpl", "syntheticOnly": True, "gpuUsed": False, "externalSpeechApi": False, "audioUploadedExternally": False, "listenedByAgent": False, "voiceUsage": "Noncommercial student prototype. Ryan card states CC BY-NC-SA 4.0; LJ Speech card states public-domain dataset. Cards and model hashes supplied; no claim that every voice is suitable for commercial banking deployment.", "voices": provenance, "files": files}
    (ROOT / "neural-audio-receipt.json").write_text(json.dumps(receipt, indent=2))
    print(json.dumps({"provider": receipt["provider"], "files": files}))


if __name__ == "__main__":
    main()
