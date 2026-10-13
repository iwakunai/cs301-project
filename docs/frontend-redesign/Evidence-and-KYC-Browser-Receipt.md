# Evidence and KYC browser receipt — 13 October 2026

This is a bounded local browser regression receipt for the frontend code snapshot recorded below. It was run against the preserved, isolated `scrooge-srikar-qa` Compose runtime and the genuine demo frontend at `http://localhost:3000`. No API responses, OCR results or authorization outcomes were mocked. No existing demo client was modified by this test: it created a uniquely addressed synthetic client through the UI. The checkout head at execution was `de7aca00b11035c3fdd79532a0f486647a4b449e`, with the remaining frontend working-tree changes under review.

Run from `frontend`:

```powershell
npx.cmd playwright test tests/browser/evidence-risk.spec.ts --reporter=list --output output/playwright/evidence-test-results
```

**Actual final result: 1 passed, 11.7 seconds** (individual journey 11.1 seconds). The test file SHA-256 at execution was `30bff673850b32ed25bfd4d7d8c25b5a18cb84ac245baf3be6e88d133d392e2f`.

| Browser action and genuine saved record | Observed result |
| --- | --- |
| Create client, then explicit Feature 2 identity verification | Both commands saved through the UI. Evidence approval remained separate. |
| Upload the published Amelia passport PNG to this different fictional applicant | Local Tesseract completed extraction. Eleven source-bound candidates remained pending review; approved name, email and client version did not change. |
| Attempt evidence approval without resolving candidates | The UI displayed the explicit pending-candidate guard. |
| Inspect the protected exact original | The real browser downloaded the attachment. Its SHA-256 equalled the published PNG: `ddaf5bf6a02dd4ea1e968058ce863b6832619776c6c6731b0e0828fe5adb5a5c`. No capability URL was recorded in this receipt. |
| Select a candidate rejection and reason, without final review decision | It remained an unsaved draft; a genuine GET still showed every candidate as pending. Candidate identity and original-hash provenance were visible. |
| Save declarations in one tab, then submit the earlier review from another tab | The second real PUT returned 409 and displayed the version-conflict explanation. |
| Select six risk factors and enter notes without saving | Saved risk stayed provisional; classification confirmation was disabled. Form selections were not presented as saved determinations. |
| Save all six factors and then explicitly confirm classification with justification | Saved risk became nonprovisional while initially unconfirmed; the separate confirmation then saved successfully. |
| Record an evidenced phone contact | The deadline anchored once. The contact did not mark an actual response. |
| Attempt completion before an actual response | The real completion PUT returned 422 and the modal explained that delivery/acceptance is not a response. |
| Place review on HOLD, then release with a reasoned determination | Completion was disabled during HOLD. The original response deadline remained unchanged through both commands. |
| Record an actual response tied to the real contact attempt | The saved response milestone changed and the contact retained its separate evidence. |
| Attempt completion with response and risk confirmed, but without approved onboarding evidence | The real completion PUT returned 422 with the approved-evidence requirement; the review remained incomplete. |

The test captures six PNGs plus the synthetic downloaded original under ignored `frontend/output/playwright/evidence-risk/`. The reviewer actually inspected the pending-candidate screen, unsaved-factor screen and blocked-completion modal. At 1440 pixels, the original-versus-approved comparison, saved-versus-draft distinction and in-modal guard messages were readable. Full-page screenshots include fixed sidebar/header placement at the current scroll position; they are not a full-page backdrop coverage test.

One visual finding was returned to the root reviewer: the shared empty-state money sticker appeared in KYC's empty completed-history section in the captured iteration. The root reviewer subsequently changed the generic empty-state default to a restrained `FolderOpen` icon, removing the sticker from evidence/KYC empty and error states while retaining the requested Icons8 branding elsewhere. These screenshots predate that source fix. Its final rendered verification belongs to the consolidated suite receipt. The test agent did not change feature files under this delegated tests-only scope.

Earlier iterations are not passing evidence: simultaneous Sarah sessions consumed one-use authenticator steps and one iteration failed at authentication; another stopped at a stale verification-button selector; an original-inspection attempt was stopped after the test expected a popup instead of the endpoint's deliberate attachment download. Tests were serialized and selectors/download assertions corrected. No authentication, ownership, version or backend guard was weakened.

This receipt does not establish successful final onboarding approval or a completed KYC lifecycle, native screen-reader usability, all-browser support, audio extraction, performance targets, cloud acceptance, regulatory certification or provider integration. Those are separate scopes. It verifies the listed genuine local decisions and guards in Chromium; the broader frontend and backend receipts must be read alongside it.
