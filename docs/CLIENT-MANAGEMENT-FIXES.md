# Client validation, deletion and directory feedback — 6 November 2026

**PROPOSED:** implementation commit `8cb0705` on `keane/client-management-fixes`, originally based on main `8128117`. Main `53750d6` (PR #26, KYC contact/response fixes) was subsequently merged normally without conflicts. This branch adds client-management fixes; KYC is already part of main. No deployment or live acceptance is claimed.

**Combined update:** at the user's request, search implementation `6af97fe` and its documentation were merged normally into this branch at `2312b54`, preserving both histories. The same PR now includes the underlying search SQL correction as well as the UI/validation safeguards. [Database evidence and correction](CLIENT-SEARCH-FIX.md).

## Changes and limits

| Recorded issue | Change | Remaining acceptance |
| --- | --- | --- |
| B07 / issue 9: duplicate phone has generic identity error | Map the two known client email/phone uniqueness constraints to safe `DUPLICATE_EMAIL` / `DUPLICATE_PHONE` HTTP 409 messages. Preserve the generic error for unrelated constraints. | Real Aurora/Data API duplicate create/edit and unchanged retained client. |
| B09 / issue 11: Delete enabled despite open accounts | Read linked accounts when opening the confirmation. Disable Delete during lookup, on lookup failure, or while any account is not CLOSED. Offer an explicit recheck. | Owned-client account changes during confirmation and deployed server rejection. |
| B06 / issue 3: search500 and previous rows shown as current matches | Correct the SQL escape literal so Data API binds later search parameters. Also clear previous results/counts after failure, suppress misleading match claims/pagination and preserve reset/error recovery. | Root cause confirmed in existing Aurora logs; corrected live searches still require deployment and retest. No schema change. |

The account check is user-triggered, not a polling loop. It provides earlier feedback; the existing server checks still decide deletion and retain ownership, expected-version and open-account guards. Deletion remains soft deletion. Closing an account still requires its separate fresh zero-balance/no-pending-transaction checks.

The duplicate mapper retains only an allowlisted field name. Neither the public response nor the Data API error includes the provider's raw key value or identifies the other client. Database uniqueness remains authoritative; no extra pre-check query was added.

## Verification

Before main integration: 37 focused backend tests, 15 isolated client browser tests and the TypeScript/Vite production build passed. Browser tests cover failed search/reset/no matches, blocked deletion, failed account lookup/retry, server refusal with reason retained, successful deletion, role visibility and keyboard access. Desktop, 390px and 320px deletion renders were inspected; the three guard scenarios had no axe violations or document overflow.

Post-integration check results are recorded in `TEST-EVIDENCE.md`. Test data is synthetic and isolated; the browser fixture uses page-memory business APIs. The cloud test harness uses an offline Data API double, not Aurora. Passing it did not reproduce or explain the live search failure.

After combining the SQL correction: **350 backend tests passed, seven opt-in live checks skipped; 24 client/KYC browser tests, TypeScript/Vite build, normal-bundle demo exclusion and four repository-guard regressions passed.** The failure explanation comes from the existing Aurora log, not the SQLite-backed test double. Live success remains unverified.

## Release

After review, release the existing Core and SPA together through the team's normal workflow. No new Lambda, slice, queue, permission, environment variable, migration or resource is required. No deployment script or infrastructure configuration changed. Branch publication alone does not deploy; no PR is created by this task.

After deployment, retest duplicate email/phone on create and edit, blocked/eligible deletion, lookup failure/retry, and directory search/error recovery as the owning Agent. Keep live search resolution open until deployed searches pass and the syntax error no longer occurs. Do not change production data or execute SQL merely to diagnose it.

## Live update, 6 November 2026

The user reports the PR #27 deploy succeeded and search now works. The run ID and commit were not recorded. The duplicate email and phone retests and the delete dialog retests are not recorded, so they remain open.
