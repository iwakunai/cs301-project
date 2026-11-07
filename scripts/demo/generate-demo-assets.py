"""Generate synthetic demo originals, locally. Run with the backend Docker image.

docker run --rm -v "${PWD}:/work" --entrypoint python scrooge-bank-crm-local-api /work/scripts/demo/generate-demo-assets.py
Never touches application records. All documents are visibly invalid specimens.
"""
import hashlib
import json
import subprocess
import tempfile
import wave
from pathlib import Path
from email.message import EmailMessage
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2] / "demo-pack"
PROFILES = [
    ("CL-2026-0204", "Amelia", "Tan", "24 Demo Crescent", "018888", "sarah.jenkins"),
    ("CL-2026-0205", "Daniel", "Lim", "52 Example Avenue", "028888", "weiming.tan"),
    ("CL-2026-0206", "Priya", "Raman", "8 Test Gardens", "038888", "sarah.jenkins"),
    ("CL-2026-0207", "Lucas", "Wong", "16 Sample Lane", "048888", "weiming.tan"),
]
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def write_text(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def document(folder, name, title, lines):
    # Preserve subsequent designed HTML layouts and AI-generated passport originals.
    # This older bootstrap renderer only fills missing assets, never replaces them.
    if (folder / f"{name}.png").exists():
        return
    image = Image.new("RGB", (1500, 1800), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((35, 35, 1465, 1765), outline="#234058", width=4)
    draw.rectangle((36, 36, 1464, 190), fill="#eef3f7")
    draw.text((70, 70), "SYNTHETIC DEMO - NOT VALID", fill="#9c2536", font=ImageFont.truetype(FONT, 46))
    draw.text((70, 235), title, fill="#234058", font=ImageFont.truetype(FONT, 42))
    for index, line in enumerate(lines):
        draw.text((70, 350 + index * 76), line, fill="black", font=ImageFont.truetype(FONT, 32))
    draw.text((70, 1590), "Fictional training evidence. No real bank or issuer.", fill="#9c2536", font=ImageFont.truetype(FONT, 27))
    draw.text((70, 1650), "OCR extracts text; staff must review. This is not identity proof.", fill="#234058", font=ImageFont.truetype(FONT, 25))
    folder.mkdir(parents=True, exist_ok=True)
    image.save(folder / f"{name}.png")
    image.save(folder / f"{name}.jpg", quality=93)
    image.save(folder / f"{name}.pdf", resolution=150)


def meeting(folder, name, turns):
    if (ROOT / "neural-audio-receipt.json").exists() and (folder / f"{name}.wav").exists():
        return  # Preserve the newer Piper neural recordings; this is bootstrap only.
    folder.mkdir(parents=True, exist_ok=True)
    write_text(folder / f"{name}-transcript.txt", "SYNTHETIC SIMULATED MEETING\n\n" + "\n\n".join(f"{speaker}: {text}" for speaker, text in turns))
    with tempfile.TemporaryDirectory() as temp:
        chunks = []
        params = None
        for index, (speaker, text) in enumerate(turns):
            part = Path(temp) / f"{index}.wav"
            subprocess.run(["espeak-ng", "-v", "en-us+m3" if speaker == "Agent" else "en-us+f3", "-s", "145", "-w", str(part), text], check=True)
            with wave.open(str(part)) as wav:
                params = wav.getparams()
                chunks.extend([wav.readframes(wav.getnframes()), b"\x00" * int(wav.getframerate() * 0.45) * 2])
        output = folder / f"{name}.wav"
        with wave.open(str(output), "wb") as wav:
            wav.setparams(params)
            wav.writeframes(b"".join(chunks))
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(output), "-c:a", "libopus", str(folder / f"{name}.webm")], check=True)


def main():
    inventory = []
    for client_id, first, last, address, postal, owner in PROFILES:
        folder = ROOT / "01-client-documents" / f"{client_id}-{first}-{last}"
        common = [f"First name: {first}", f"Last name: {last}", f"Address: {address}", "City: Singapore", "State: Singapore", f"Postal code: {postal}", "Country: Singapore"]
        for name, title, extra in [
            ("01-passport", "FICTIONAL PASSPORT SPECIMEN", [f"Passport number: DEMO-{client_id[-4:]}", "Date of birth: 1990-04-15", "Expiry date: 2030-12-31"]),
            ("02-proof-of-address", "FICTIONAL ADDRESS PROOF", ["Statement date: 2026-10-01", "Issuer: Example Utilities Training", "Amount due: SGD 120.00"]),
            ("03-bank-statement", "FICTIONAL BANK STATEMENT", ["Institution: Training Bank (not a real bank)", "Statement date: 2026-10-08", "Closing balance: SGD " + {"Amelia": "25000.00", "Daniel": "42000.00"}.get(first, "45000.00"), "Source of funds: Employment salary"]),
            ("04-payslip", "FICTIONAL PAYSLIP", ["Employer: Example Software Training Pte Ltd", "Gross monthly income: SGD 6500.00", "Net salary: SGD 5600.00", "Pay period: September 2026"]),
            ("05-source-of-wealth", "FICTIONAL WEALTH DECLARATION", ["Source of funds: Employment salary", "Source of wealth: Salary savings", "Estimated assets: SGD 120000.00", "Staff verification required"]),
            ("06-incorporation", "FICTIONAL CORPORATE SUPPORT", ["Company: Example Software Training Pte Ltd", f"Director: {first} {last}", "Registration: DEMO-ENTITY-ONLY", "Corporate document; use only if applicable"]),
        ]:
            document(folder, name, title, common + extra)
        inventory.append({"clientId": client_id, "firstName": first, "lastName": last, "address": address, "city": "Singapore", "state": "Singapore", "postalCode": postal, "country": "Singapore", "owner": owner, "email": f"{first.lower()}.{last.lower()}@example.test", "sourceOfFunds": "Employment salary", "sourceOfWealth": "Salary savings"})
    amelia = ROOT / "02-discrepancy-and-failures"
    document(amelia, "amelia-conflicting-address", "CONFLICTING ADDRESS - REVIEW DEMO", ["First name: Amelia", "Last name: Tan", "Address: 99 Conflicting Road", "City: Singapore", "State: Singapore", "Postal code: 099999", "Country: Singapore", "Source of funds: Gift from relative", "Conflict intentional; do not approve blindly"])
    write_text(amelia / "corrupt-document.png", "Intentionally invalid PNG for decoder failure demo; not an image.")
    write_text(amelia / "corrupt-recording.webm", "Intentionally invalid WebM for decoder failure demo.")
    turns = [("Agent", "Hello Amelia. This is a synthetic meeting for our training bank demonstration. I would like to review your application and your documents."), ("Client", "Thank you. I am concerned about the application timeline. My income comes from employment salary and my wealth comes from salary savings."), ("Agent", "I will review your proof of address and bank statement by October twelfth, twenty twenty six. Please do not send any real identity information during this demonstration."), ("Client", "Please send me an application update by October twelfth, twenty twenty six. I will provide my updated payslip by October thirteenth, twenty twenty six."), ("Agent", "I will arrange a follow up meeting next week. That is a relative date and needs staff clarification. Thank you for meeting today.")]
    meeting(ROOT / "03-meeting-audio", "amelia-onboarding-meeting", turns)
    meeting(ROOT / "03-meeting-audio", "daniel-document-follow-up", [("Agent", "Hello Daniel. This is a synthetic follow up meeting. I have received your documents and will review them."), ("Client", "Please explain the discrepancy in my address. I need a follow up on October fourteenth, twenty twenty six."), ("Agent", "I will contact you tomorrow. Staff must confirm the exact date before approving this task.")])
    for name, speaker, text in [
        ("amelia-client-request", "Client", "This is Amelia Tan, a fictional client. Please send my application update by October twelfth, twenty twenty six. I am concerned about the timeline."),
        ("priya-agent-meeting-notes", "Agent", "Synthetic notes for Priya Raman. I received her passport and address proof. I will review the bank statement by October fourteenth, twenty twenty six. Her source of funds is employment salary."),
        ("lucas-ambiguous-follow-up", "Client", "This is Lucas Wong, a fictional client. Please call me tomorrow and arrange a meeting next week. I have not agreed an exact date. Please ask me to clarify.")]:
        meeting(ROOT / "03-voice-memos", name, [(speaker, text)])
    channel = ROOT / "04-channel-messages"
    body = "Synthetic demo only. Please review my application by 2026-10-12. My source of funds is employment salary. I am worried about the timeline. I will send a payslip by 2026-10-13. Please call me next week."
    write_text(channel / "amelia-email-body.txt", body)
    write_text(channel / "amelia-whatsapp-message.txt", "Synthetic demo only. Please send my application status by 2026-10-12. I will send the updated bank statement by 2026-10-13. Please arrange a meeting next week.")
    msg = EmailMessage()
    msg["From"] = "amelia.tan@example.test"; msg["To"] = "staff@crm.example.test"
    msg["Subject"] = "Synthetic Amelia application follow-up"; msg["Message-ID"] = "<synthetic-amelia-demo-001@example.test>"
    msg.set_content(body)
    attachment = ROOT / "01-client-documents/CL-2026-0204-Amelia-Tan/02-proof-of-address.png"
    msg.add_attachment(attachment.read_bytes(), maintype="image", subtype="png", filename=attachment.name)
    msg.get_payload()[-1]["X-Document-Type"] = "PROOF_OF_ADDRESS"
    (channel / "amelia-email-with-attachment.eml").write_bytes(msg.as_bytes())
    write_text(channel / "ai-explicit-date-input.txt", "Client concern: I am worried about the application timeline. Client request: Please send my application update by 2026-10-12. Agent commitment: I will review the bank statement by 2026-10-12. Client commitment: I will send a payslip by 2026-10-13. Ambiguous request: Please call me next week.")
    write_text(ROOT / "client-profiles.json", json.dumps(inventory, indent=2))
    source = ROOT.parent / "backend/fixtures/demo-source.json"
    if source.exists():
        write_text(ROOT / "05-mainframe-source/synthetic-source-export.json", source.read_text())
    files = [{"path": str(p.relative_to(ROOT)).replace("\\", "/"), "bytes": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in sorted(ROOT.rglob("*")) if p.is_file() and p.name != "asset-inventory.json"]
    write_text(ROOT / "asset-inventory.json", json.dumps({"syntheticOnly": True, "generatedForDate": "2026-10-08", "files": files}, indent=2))
    print(json.dumps({"generatedFiles": len(files), "output": str(ROOT)}))


if __name__ == "__main__":
    main()
