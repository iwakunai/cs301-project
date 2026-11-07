# File selection and interaction capture

## Staff note minimum - 6 November 2026 (PROPOSED)

Based on main `91ebaf254782db0803134835f4455f8d2ce4e625`, branch `fix/interaction-note-minimum-2026-11-06`. The user requested a minimum of eight words for staff-entered interaction notes. The notes box shows **Minimum 8 words** and its current count, linked with `aria-describedby`. Save is disabled below eight words; the submit handler also checks before calling the API. Spaces, tabs and newlines separate words; repeated whitespace adds no words, and hyphenated terms count as one. The title is excluded from the count.

The existing staff source endpoint checks the same minimum after client authorization and returns 422 `NOTE_TOO_SHORT` before saving a short note. All four staff-entered note channels share the rule. Audio, incoming channel adapters, saved sources and existing draft review remain unchanged. The minimum is an input rule, not a guarantee of AI extraction quality. No new endpoint, migration or AWS resource is needed; release both Core/backend and SPA to make it live.

Local verification: 1,367 backend tests passed / 50 skipped; frontend TypeScript/Vite build and eight upload contracts passed. Playwright CLI exercised the actual composer through the isolated `tests/fixtures/interaction-note.html` page: seven words blocked, forced submission blocked without a save, eight mixed-whitespace words accepted, whitespace-only and backspacing below eight blocked, one successful save and cleared validation feedback. Desktop 1440px and mobile 390px screenshots were inspected. No AWS operation or real model invocation was performed.

Agents can choose **Write a note**, **Upload audio** or **Record audio** directly in Interactions. The composer identifies the client, retains each method's draft when switching, previews audio and saves an unapproved source. The shared recorder supports elapsed time, pause/resume, explicit stop, limit warnings and playback before submission. Demo intake tools remain separately labelled.

Documents offers upload near the heading and evidence checklist. Select up to five originals per batch, inspect local previews and choose each document's category. Categories are not silently assigned to Passport. Successful originals remain saved when another file fails; retry submits only unsaved items. Channel intake uses the same selection/preview/category controls and can hand a larger document into direct upload without reselecting it.

Direct uploads retain the existing 20 MiB per-file limit; document processing accepts up to 10 pages and audio transcription up to 10 minutes. Meeting capture stops after five minutes; simulator voice capture after 60 seconds. Channels accept five attachments with 1 MiB combined. Formats and additional provider bounds remain in [local media](../../demo/LOCAL-MEDIA.md).

Closing a composer keeps its draft within the current client workspace. Leaving warns before discarding it; logout, session expiry and ownership loss clear the workspace. Files and notes are not persisted in browser storage. These are not durable drafts across reloads.

Upload progress describes transferred bytes, followed by server acceptance and a separate processing state. A lost response keeps an uncertain outcome: check authorized original access and reuse the same single-use registration before retrying. Only an explicitly expired, unaccepted capability is renewed. The frontend transfer timeout is two minutes. There is no resumable-upload or accepted-original deletion control.

## Verification — 13 October 2026

Eight real local browser regression cases and eight upload/selection contract checks passed. CLI checks covered method switching, drafts, real partial rejection, same-registration transfer recovery, channel intake/handoff and recording controls. Microphone checks used a synthetic browser device; permission denial and elapsed-limit timing were simulated. Selected axe rules found no violations on scanned audio/inbound dialogs. See [bounded results](Verification.json) and actual synthetic captures: [desktop audio](screenshots/audio-desktop.png), [mobile audio](screenshots/audio-mobile.png), [partial document batch](screenshots/documents-partial.png), with [hashes](screenshots/manifest.json).

Run `npm run test:uploads` and the relevant Playwright suites from `frontend/`. Build, repository checks and Compose configuration accompany the change. Backend endpoints, accepted-byte integrity, authorization, workers and explicit human approval remain authoritative. Physical devices, a moderated bank-agent study, complete assistive-technology coverage, provider quality and cloud/banking acceptance remain unverified.
