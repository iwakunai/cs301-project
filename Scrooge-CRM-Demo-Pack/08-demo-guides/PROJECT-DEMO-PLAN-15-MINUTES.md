# A 15-minute assessed demonstration

Prepared 8 October 2026 from the current code and synthetic demo pack. **This is a runbook, not a receipt that the entire rehearsal has passed.** Present one client journey: a relationship manager receives information, verifies evidence, reviews suggestions and completes follow-up. Explain other roles as controls around that journey.

## December 2026 audio and optional follow-ups

Use regenerated files under `Scrooge-CRM-Demo-Pack/03-voice-memos` and `03-meeting-audio`. Amelia’s progress update is 14 December 2026; the payslip is 15 December 2026. These are new synthetic future-dated inputs, not edits to already uploaded originals. Real Whisper receipts bind the revised bytes. Model omissions/category mistakes still require Agent review.

Demonstrate an explicit date recommendation, change it, then save only useful tasks. Demonstrate dismissal without entering any date and approval with zero tasks. A generic remark such as “I’ve been wondering where things stand” must not become a task; relative/tentative/multiple/invalid dates remain unresolved. Any assumed capture year is displayed for verification, never a verified meeting year.

## Prepare before class

Use the running project at http://localhost:3000, Mailpit at http://localhost:8025 and `Scrooge-CRM-Demo-Pack/INDEX.html`. Read [the reset guide](DEMO-DATA-RESET.html) before the explicit local reset. Do not reset immediately before presenting: resetting erases genuine uploaded originals/jobs/decisions, not just screen decoration.

Use Sarah's account for Amelia and Priya; Wei Ming owns Daniel and Lucas. Admin handles staff/import/audit, Root manages Admin. Local password and current TOTP instructions are in [the existing runbook](DEMO-RUNBOOK.html). Keep roles in separate browser profiles/contexts; avoid sharing cookies or using the same one-use TOTP twice.

Prepare two kinds of state:

- **Fresh demonstration state:** Priya remains unverified with no approved evidence; use her own passport/address files to demonstrate real upload, recognition and decision. The clean seed has no pre-approved client verification or risk decision. Amelia is still unverified; her approved interaction does not verify identity.
- **Rehearsed state:** through the real UI/API, upload Amelia's meeting, wait for actual transcription, request actual AI processing and retain a reviewable proposal. Prepare her accepted evidence through the real human-review workflow if using her for completed KYC. Never insert fabricated successful OCR/model/jobs directly into SQL. Write down IDs and actual job/provider states.

Cache Whisper and Ollama model weights before class; confirm actual providers are ready. Rehearse the longest meeting on the presenting laptop and record its completion time. The Amelia meeting is approximately four minutes; play only 10–15 seconds during the presentation, then show its genuinely processed result. Keep the supplied reference transcript separate from the actual recognized transcript. Bring recorded screens/receipts as **labelled rehearsal evidence**, not as a live success substitution.

Three presenters are sufficient: A navigates the client journey; B explains evidence/AI safeguards; C handles Admin/import/audit and migration. A fourth person can watch status/time and technical failures. All remaining members should understand the same sequence rather than demonstrate six unrelated mini-apps.

## Run of show

| Time | Show | Explain in one sentence | Visible success or deliberate refusal |
|---|---|---|---|
| 0:00–1:00 | Sarah login with MFA; client directory; brief prepared Wei Ming denial | Every operation resolves current staff role and client owner on the server | Sarah sees her clients; another Agent cannot open Amelia; this is local MFA, not deployed Cognito |
| 1:00–2:00 | Priya profile, edit a permitted field and refresh; point to manual verification | Core stores versioned authoritative profiles; uploading a file is not verification | Saved edit persists; explain manual F2 verification separately from F5 approval |
| 2:00–3:00 | Admin starts completed-date import, then Sarah views Amelia account | A separate source supplies manifest/hash/bytes; CRM imports account data without moving money | Show real run status/counts; Admin import authority does not grant balance access |
| 3:00–5:30 | Priya's passport and address proof, actual OCR, declarations and candidate decisions | Recognition proposes profile fields; staff compares exact originals and decides | Mandatory evidence/declarations present; profile changes only after explicit approval; incomplete approval refuses |
| 5:30–7:00 | Amelia conflicting address beside genuine original | A discrepancy is a review finding, not automatic fraud detection | `CANDIDATE_MISMATCH`/`CONFLICTING_DOCUMENT_VALUES`; choose per-candidate reject/correct and explain reason |
| 7:00–9:30 | Amelia casual voice memo live upload; 10–15 seconds of longer meeting; actual preprocessed transcript/proposal | Voice, notes and channels normalize into sources, then grounded proposals await human approval | Show real pending job; compare quote to source, clarify relative date, approve edited proposal and resulting task |
| 9:30–10:30 | One synthetic email or WhatsApp message and attachment; task reminder | Channel adapter reuses private evidence processing; a delivered reminder is a stored event | Clearly label mock channel; inspect real reminder record instead of treating its checkbox as delivery |
| 10:30–12:30 | Rehearsed Daniel KYC suggestion, confirm, contact, actual response, HOLD/resolve, completion | Versioned prototype risk guides a review; contact acceptance does not prove a response | Demonstrate completion refusal without response/HOLD resolution, then explicit response and allowed completion |
| 12:30–13:30 | Mailpit and Admin audit filters | Business intent, email acceptance, human response and protected audit are different facts | Actual local SMTP email and recorded action/outcome; local files are not S3 Object Lock |
| 13:30–15:00 | One architecture view and migration plan | Domain logic stays; AWS identity/database/objects/events/providers require real adapters | One Core Lambda for CRUD plus responsibility workers; cloud tests, cost and teardown remain separate gates |

Do not wait silently for a CPU job. Show its saved status, move to the next part, then return. If a provider is slow or fails, show that truth and the manual interaction/retry route; use labelled rehearsal results only to explain the intended completed workflow. If the timing slips, omit extra channel/UHNW variants, not the human decision or failure explanation.

## What to say about good and bad KYC

A good demonstration has matching original evidence, complete declarations, explicit candidate decisions, current risk confirmation and an actual recorded client response. A bad demonstration deliberately has missing evidence, conflicting address, unclear date or unresolved contact. The system should refuse unsafe completion or expose a review finding; it must not silently repair facts.

The current versioned prototype uses six explicit Agent-confirmed factors: PEP indicator3, high-risk geography2, complex ownership2, multiple wealth sources1, material unresolved discrepancy2, missing important evidence1. LOW0–1, MEDIUM2–4, HIGH5+; the maximum is11. Default intervals are LOW180/MEDIUM90/HIGH30 days, with a14-day response deadline. These are documented project assumptions, not an approved bank policy. Unknown/stale factors are provisional; they are not an automatic LOW finding.

F5 now extracts bounded typed identity/date/employment/income/asset/ownership candidates and compares structured declarations against source-specific required evidence. Monthly versus annual income and currencies remain distinct. Recognition cannot certify authenticity, sanctions status or wealth legitimacy. Human evidence approval is separate from F2 manual client verification. Daniel's actual four-original rehearsal and completed KYC have receipts; Amelia's actual reviewed meeting produces one follow-up task. The AI model still needs human corrections. See the current input matrix and follow-up walkthrough.

## Final rehearsal checklist

- Correct owner/client/files and genuine completed jobs are recorded; documents carry visible synthetic labels.
- Dates in tasks/messages are appropriate for the presentation day; relative dates require clarification. Do not silently edit recognized source text.
- Mandatory identity/address originals and source-of-funds/source-of-wealth declarations are present before approval.
- Every candidate has a disposition; conflict resolution preserves reasons/history.
- KYC risk is recalculated after profile changes; response and HOLD resolution are explicit.
- Microphone/upload, Mailpit, import and audit work on the presenting laptop; failure fallback is labelled honestly.
- No local receipt is described as AWS, full-load five-second, banking compliance or USD400 acceptance.

## Which code phases this demonstrates

The upload path exercises `storage.py` registration/bytes/hash, `jobs.py` durable intent, `worker.py` claim/current-source fencing, `media.py` actual decoding/recognition and `features.py` candidate review. The AI path exercises normalization, `ai.py` minimized/schema-grounded proposals and a separate approved-interaction/task decision. The KYC path exercises deterministic assessment, confirmation, contact/response/HOLD guards and evidence reuse. Import/audit/email are independent workflows, not implied side effects of a successful screen.

Use Local-Media-HTTP-Receipt.json (repository reference: `Local-Media-HTTP-Receipt.json`) for its actual upload/provider scope, Local-HTTP-Load-Receipt.json (repository reference: `Local-HTTP-Load-Receipt.json`) only for its ten-second read workload, Local-Recovery-Receipt.json (repository reference: `Local-Recovery-Receipt.json`) only for isolated recovery, and [TEST-EVIDENCE.md](TEST-EVIDENCE.html) for current test/browser scopes. After the demo reset, a historical receipt does not certify the current client's state. Record new rehearsal results rather than claiming all cases above already passed.
