# Role and tab UI review — 9 October 2026

The canonical application source and running Docker UI were reviewed. All three synthetic staff roles were signed in and inspected sequentially by the primary integrator; no independent subagent approval is claimed for this pass. No AWS resources were changed. The Agent session and default viewport were restored after testing.

## Issues found and disposition

| ID | Before | Change / evidence | Status |
|---|---|---|---|
| UI01 | Disallowed/unknown routes could render blank or misleading client content. | Shared role route map; explicit restriction/not-found view and working return action; Agent staff, Admin account, Root client/audit routes inspected. | Fixed within current UI scope. Backend guards retained. |
| UI02 | Tabs did not explain their distinct jobs. | Active section purpose and expandable seven-tab guide; all Agent tabs and Admin read-only overview rendered. | Fixed. |
| UI03 | Staff table squeezed actions and metadata on phones. | Responsive staff cards, scoped actions, search, protected Root card, consistent buttons, errors inside dialogs. | Desktop and390px phone inspected. |
| UI04 | Staff provisioning wording implied live Cognito. | Explicit local-account adapter wording and migration step. | Fixed; actual Cognito remains open. |
| UI05 | Audit page change did not trigger the next query. | Page dependency/cursor offset; live next-page first record changed from26e2c596-56ef-4aca-a0d5-3114721f79b8 to d701e85c-c141-4085-98e5-0ea5decf2178. Entity filter reset to the small first-page result set. | Fixed. Offset pages may shift when new audits arrive. |
| UI06 | Audit actor search implied names when server accepts exact staff IDs. | Explicit staff-ID label, Search/Enter, request ordering and filter resets. | UI/schema corrected. |
| UI07 | Portfolio handover showed stale stored counts. | Admin GET /users computes current non-deleted assignments; Root does not load client data for counts. | Live2clientsperAgent shown; isolated creation/reassignment regression passes. |
| UI08 | Risk-band filter could include an unconfirmed stored LOW default. | Apply current client-view risk confirmation before pagination/count; label Confirmed risk. | Live LOW empty while all4clientsawaitreview; isolated all-band regression passes. |
| UI09 | Disabled account/risk controls looked enabled. | Workspace disabled opacity and cursor. | Account controls inspected after deployment. |
| UI10 | Transaction description implied direct nightly source S3 feed; filtered empty state said no history. | Separate source/daily export wording; filter-specific no-match wording. | Rendered and filter exercised. |
| UI11 | Staff cards said Never signed in even though local timestamps were not maintained. | Last recorded sign-in / Not recorded. | Fixed misleading display; persisting sign-in metadata remains follow-up work. |
| UI12 | Root's Admin-deactivation dialog described Agent reassignment. | Role-specific explanation: Admin revocation vs Agent portfolio handover. | Corrected dialog rendered; no deactivation submitted. |
| UI13 | Mobile transaction account selector made the whole page454pxwide at390pxviewport; filters had cramped labels. | Stacked selector/filters, accessible labels and wrapping snapshot summary. | Fixed:390pxviewport/375pxdocument and320pxviewport/305pxdocument (scrollbar accounts for difference). Before57, corrected58–59. |

## Actual browser coverage

Agent: My dashboard, all seven Amelia client sections, Accounts→Transactions, debit filter then reset, task edit open/cancel, staff-route restriction. Documents/KYC remained incomplete and clearly showed missing evidence/unknown factors; approved meeting and existing pending task were preserved.

Admin: staff search and clear; Agent edit/create/deactivate dialogs opened and cancelled; replacement selector and guarded empty confirmation inspected. Client directory showed4unverified/awaiting-reviewclients; LOWfilterreturnednone. Client overview showed no mutation controls/private tabs. Direct Accounts route denied. Audit next page, entity filter and phone filters inspected. Data imports and bounded details inspected without starting another run.

Root: only Admin management in navigation; protected Root card without edit/recovery/deactivate actions; Admin create/edit/deactivate forms inspected and cancelled. Client and audit routes denied; return action worked. Phone staff actions/protected card inspected.

## Verification and limits

Backend scoped suite:40passed, one existing Starlette/httpx deprecation warning. Files: test_security.py, test_core_acceptance_regressions.py, test_local_extensions.py, test_task_lifecycle.py. Tests use isolated databases; they do not mutate the running demo. A first collection attempt used the wrong working directory and was rerun successfully from backend.

Frontend Docker build runs TypeScript --noEmit and Vite; final success is captured in the receipt. Backend/frontend/worker images were rebuilt and local containers refreshed without touching volumes. Review reads/sign-ins generate local session/audit activity; no business records were reset, approved, reassigned, deleted or completed in this pass.

This pass is navigation/layout/read-flow acceptance plus scoped server regression coverage. It is not fresh end-to-end OCR/AI/KYC acceptance, mutation coverage of every browser form, physical-device testing, full accessibility certification, mixed-role load testing, failover/recovery, Cognito/IAM/Data API or full project-requirements certification. Existing model semantic errors and OCR correction needs remain open. Risk filtering currently computes freshness across scoped matching profiles before pagination; persist/index a current projection if load testing requires it. Audit pagination is offset-based and not a stable snapshot under new events.

## Screenshots

The matching files in screenshots/36–59 capture Agent tabs, role restrictions, Admin audit/staff/mobile/dialog/import screens, Root controls/mobile/protection, and the mobile transaction correction. Images are actual browser captures, not mockups. Screenshots44and51 precede minor wording fixes; their layout remains relevant.57shows the failed mobile selector layout; use58–59for the corrected version.

[Human guide](../../demo/ROLE-AND-TAB-WALKTHROUGH.md) · [machine receipt](Role-UI-Receipt.json)
