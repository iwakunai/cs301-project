# Synthetic CRM demo assets

All people, documents, company names, balances and spoken voices are fictional. Documents visibly say **SYNTHETIC DEMO — NOT VALID**. These are test originals, not precomputed OCR or AI responses.

## Start here

The application's reset procedure seeds four matching clients. Sarah Jenkins owns Amelia Tan (`CL-2026-0204`) and Priya Raman (`CL-2026-0206`). Weiming Tan owns Daniel Lim (`CL-2026-0205`) and Lucas Wong (`CL-2026-0207`). Use the owning Agent to upload; an Admin is not a substitute for an Agent.

1. Open **01-client-documents** and choose the client matching the open CRM record. Each document is available as PNG, JPEG and PDF. Choose one format per evidence item, rather than uploading all duplicates.
2. Upload `01-passport` with type **PASSPORT**, `02-proof-of-address` with **PROOF_OF_ADDRESS**, and `03-bank-statement` with **BANK_STATEMENT**. These cover the usual individual-client evidence set. `06-incorporation` is **INCORPORATION_DOC**, for corporate scenarios only. Upload payslips as PAYSLIP and source-of-wealth declarations as SOURCE_OF_WEALTH_DECLARATION. These supplementary categories do not satisfy the mandatory photo-ID/address checklist and do not certify their financial claims.
3. Declare source of funds **Employment salary** and source of wealth **Salary savings**. Run real OCR, inspect candidates, explicitly accept/reject each, and confirm that the approved profile does not change before human approval.
4. Upload `02-discrepancy-and-failures/amelia-conflicting-address.png` for Amelia to show conflicting address, postcode and source of funds. Review/reject or override with a reason; do not blindly approve. Start/reopen a review cycle if the prior cycle is closed.
5. Upload a meeting from **03-meeting-audio** through the interaction audio upload. WAV has widest compatibility; WebM matches typical browser recordings. Both contain genuine computer-generated speech. Ground-truth transcripts are provided beside them. Speech recognition can make mistakes, especially dates and names; review the actual transcript before AI analysis.
6. Try the three short **03-voice-memos**: client request, Agent notes, and ambiguous relative date. These are useful for quick transcription demos.
7. Paste **04-channel-messages/amelia-email-body.txt** or the WhatsApp text into the authenticated mock-channel UI. Attach the matching address-proof PNG when desired. The `.eml` file is a complete MIME example with a genuine attachment; it is for API/developer intake demos, not a promised browser `.eml` upload feature.
8. Use `ai-explicit-date-input.txt` for a repeatable AI test: explicit ISO dates, client commitment and ambiguous next-week request. The model generates its own response; this file is not a canned result. Approve proposed tasks manually. A spoken date may require normalization/correction to ISO format for the current task rules.
9. Upload the deliberately corrupt PNG or WebM to demonstrate decoding failure and visible job failure. Those two files intentionally are not valid media. Do not use them as successful examples.

## Dates and boundaries

The pack is authored for 8 October 2026, with example deadlines 12–14 October 2026. Update dates before a later demo. Two-voice recordings use local Piper neural speech: Ryan for the Agent and LJ Speech for the Client; there is no speaker identification feature, and text transcripts are the reference rather than guaranteed recognizer outputs. No real identity data, bank logos, external email delivery or WhatsApp accounts are required. NRIC is not introduced as a project-required field.

`client-profiles.json` gives exact names, addresses, owner and declarations. `asset-inventory.json` records filenames, sizes and SHA-256 checksums. Regenerate with `scripts/demo/generate-demo-assets.py` using the documented local backend Docker image; it does not reset the CRM database or overwrite user runtime data.

## Document format update

## Neural speech update

Amelia's onboarding meeting is now a **4 minute 18 second, 26-turn conversation** between Sarah and Amelia. They discuss the address discrepancy, salary, savings, missing payslip, update on 12 October and document delivery on 13 October. Spoken dialogue contains no training labels or instructional meta commentary. The three short memos use casual everyday phrasing. Ground-truth speaker labels are in the reference transcript; Whisper itself does not identify speakers.

See `DOCUMENT-REQUIREMENTS.md` for which evidence is required by the prototype's case checklist and which is conditional. Each supporting-document family has a distinct issuer, typography and layout rather than a shared CRM printout style.

The two meetings and three memos now use **Piper 1.8.0 neural speech**, locally on CPU, with two distinct voices and pauses between turns. WAV and WebM are actual synthesized audio; the adjacent transcripts are ground truth. No paid speech API, real-person voice cloning or recording upload was used.

Regenerate using `scripts/demo/generate-neural-demo-audio.py` in its isolated temporary container, separate from the CRM workers. Models are cached in `scrooge-demo-piper-models`; model weights are not included in this pack. The older bootstrap generator preserves these newer recordings.

[Piper](https://github.com/OHF-Voice/piper1-gpl) uses GPL-3.0. LJ Speech medium's model card identifies a public-domain training dataset. Ryan medium's card identifies CC BY-NC-SA 4.0 and a Lessac fine-tuning origin. These recordings are for the noncommercial student demo; this is not commercial bank voice clearance. Actual cards are in `06-audio-provenance`; model URLs, hashes and sizes are recorded in `neural-audio-receipt.json`.

Cached Whisper transcribed the conversational audio; see `neural-audio-transcription-receipt.json`. The full 4 minute 18 second Amelia meeting was processed in 26.7 seconds on local CPU; see `long-meeting-transcription-receipt.json`. Recognition can mishear words, so staff review remains necessary. Generated files and transcriptions were checked; no subjective listening assessment is claimed.

## Supporting document formats

Supporting documents use actual document layouts: account statements with summaries and transactions, payslips with earnings and deductions, utility bills, wealth declarations, and corporate registry specimens. Each has an editable HTML original, a real A4 PDF, and PNG/JPEG exports. Regenerate these with `scripts/demo/generate-demo-documents.cjs` using Node and Playwright. This script preserves the passport assets. Do not run the older Python document renderer over the newer document layouts; its current role is the synthetic audio/text generator.

Amelia's statement is SGD 25,000 and Daniel's SGD 42,000, matching their synthetic source balances. Priya/Lucas statements are document-only evidence until onboarding creates eligible live accounts. The wealth declaration estimates total assets across holdings, not the single checking-account balance.


## Presentation and verification

Open INDEX.html, then the 15-minute presentation plan and input/KYC test matrix in 08-demo-guides. They explain what to upload, what code consumes it, what should be flagged and which rows have actual test receipts. The AWS migration guide is included too; code-file references require the application checkout.

Meeting recordings, calls and voice memos belong in **Interactions & AI**. Follow-Up Tasks holds approved actions that arise afterward, linked to the interaction. The long recording is an input conversation; its reference transcript is not an approved meeting note. Natural dates and speaker labels require human review because the current transcription provider does not diarize speakers.

The four passport pages use the invented Republic of Meridia and visibly say NOT VALID. Their residence panel is explicitly CRM test data, not a real passport field standard. Supporting documents have distinct issuer-appropriate layouts. Use JPEG or a small PDF for chat attachments; a large passport PNG and the four-minute meeting belong in direct uploads because chat attachments have a 1 MiB combined limit.

Current real tests include actual chat text/voice/image intake and actual good/contradictory KYC HTTP workflows. The earlier explicit reset restored clean starting data. Later actual uploaded/approved test outcomes are retained; no final reset erases the prepared rehearsal. Rehearse through the real UI/API, never insert successful outcomes directly.


## Revised December 2026 recordings

The five audio sets and reference scripts were regenerated on 8 October 2026. Amelia's progress update is Monday 14 December 2026; payslip deadline is Tuesday 15 December 2026. The short client memo also speaks full December dates. The long meeting remains a natural two-person conversation. Lucas remains deliberately tentative/ambiguous; do not invent a confirmed appointment. Real Whisper receipts record recognized text and exact asset hashes; old audio receipts are in verification history.

Upload the revised audio as a new source. Old October uploads are deliberately retained rather than rewritten. AI dates are recommendations, editable before saving; unwanted suggestions can be dismissed without dates and a summary can be approved with zero tasks.
