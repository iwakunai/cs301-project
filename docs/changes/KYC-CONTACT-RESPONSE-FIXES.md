# KYC contact and response corrections

> **Status update, 6 November 2026:** merged through PR #26 at `53750d6`. The text below keeps its original date and scope. Current deployment status: [AWS status](../aws/AWS-STATUS-AND-NEXT-STEPS.md).

PROPOSED locally on `keane/kyc-contact-response-fixes`, based on team main `812811791102a47e4fd159688e157a5d2481468c` (6 November 2026). No push, merge, deployment or live application-data change in this correction session.

## Problem and resulting behaviour

The live Agent review found four related problems: discarded response text reappeared, registered-post notes were replaced with generic feedback, response Save became available without a selected contact, and non-email contact wording implied an actual dispatch.

- Contact/response forms now clear their draft fields only after confirmed discard or successful save. Cancel, close and Escape use the existing shared confirmation guard. Cancelling the discard confirmation retains the draft. Request errors retain entered values and show feedback inside the form; closing is blocked during submission.
- The response form requires a contact from the current review and valid notes before Save. With no contact attempts it explains the prerequisite. The backend still validates current owner, review version and contact binding.
- New non-email contact attempts preserve optional `contactEvidence` in the existing KYC JSON record. The UI displays staff notes separately when they differ from delivery feedback. Existing records without the field remain readable; historical omitted notes cannot be reconstructed by this fix. Email keeps its existing dispatch path and ignores hidden non-email form notes.
- PHONE/IN_PERSON qualification remains unchanged. A registered-post note still records REQUESTED, creates no email job, does not count as a reply and does not anchor a deadline.
- Non-email action says **Record attempt**, with record-only guidance. Email says **Send email request**, with explicit queue/delivery/response distinctions. Phone and post are not sent by the UI.
- The shared Alert dismiss button is explicitly `type="button"`, so dismissing validation feedback inside a form cannot accidentally submit that form. Failed-contact and failed-response regressions exercise this.

The shared Modal implementation, risk policy, HOLD/completion prerequisites, audit flow, API paths, request bodies, deployment slices and infrastructure are unchanged. Contact evidence was already an optional bounded request field; this adds its optional persisted/read representation, not a new endpoint/table/migration.

## Local verification

- Backend: `tests/test_features.py` and `tests/test_reminders_kyc_notify_slice.py`; three new parameter cases cover exact notes after reload, REQUESTED versus DELIVERED semantics, no registered-post deadline, stale version409, other-owner403 and no unintended notification job. Existing completion/HOLD/deadline/SES-feedback tests run alongside them.
- Frontend: TypeScript/Vite build and eight existing KYC calendar checks.
- Isolated component checks: `tests/browser/kyc-contacts.spec.ts`, real KycTab and shared Modal with a page-memory API; nine cases cover empty/no-selected contacts, confirmed and cancelled discards via three close methods, save failures/retry, contact reset and registered-note display after refresh. Desktop1440, mobile390/320 screenshots and dialog overflow/axe checks are included. These mock the service boundary and are not live AWS acceptance.
- CI: adds one scoped KYC browser step to the existing checks workflow. It does not change deployment automation.
- Additional existing feedback/client-dialog regressions: **32 passed**, including keyboard/mobile, save recovery and scoped accessibility checks, after making the shared Alert dismiss button non-submitting.

Run the browser checks from `frontend` (after installing the repository's Playwright Chromium):

```powershell
$env:START_KYC_CONTACT_SERVER='1'
$env:FRONTEND_URL='http://127.0.0.1:3107'
npx playwright test tests/browser/kyc-contacts.spec.ts
```

The config starts its own loopback-only fixture server and refuses to reuse an existing one. Fixture API requests cannot fall through to a backend. Screenshots/results are generated under ignored `frontend/output/playwright/`; no credentials or live client records are used. Nine browser cases passed with zero dialog axe violations at all three widths; final process exit0. The primary reviewer inspected all six contact/response screenshots. These are component renders, not physical-device or deployed-role acceptance.

## Deployment and live retest still required

Release through the team's existing reviewed pipeline, including both the Core backend image and SPA. No OpenTofu resource/settings change, SQL migration or new slice is required. Deploying the SPA alone will not preserve new registered-post notes on an old backend; optional rendering tolerates older records, but release both parts for the complete fix. Do not alter staged AI/document/transcription flags or other teammates' release settings.

After an authorized release, use an owned synthetic client: save distinctive registered-post notes, refresh/re-login and verify exact preservation without qualifying delivery; discard/reopen a response and check it is blank; verify absent/invalid contact selection cannot save; save a reply against a real recorded attempt and confirm linkage. Check normal audit delivery, deadline unchanged on repeat contact/HOLD, ownership/version denial and existing completion guards. This local correction does not resolve document intake or the stuck AI workflow and does not constitute full Agent/Admin/Root acceptance.
