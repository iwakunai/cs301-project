# Client search: Data API parameter binding

**PROPOSED, 6 November 2026.** Implementation commit `6af97fe8b6f3f01294430d80f5ba192dea279639` was developed on `keane/client-search-query-fix`, based on main `53750d671dd7a25f626ae2ecd808b5b7a17f8cf6`. At the user's request, it is now included in the existing `keane/client-management-fixes` PR branch through normal merge `2312b54`. No new PR, merge to main, deployment or AWS configuration/data change.

## Confirmed failure

The Agent's client-directory searches returned HTTP 500. Read-only inspection correlated the existing 6 November 04:11:54 Singapore request:

- Core Lambda request `8d733898-3af0-4c35-81d5-cb5eea48ed0a`: `DatabaseErrorException`; GET `/api/v1/clients` returned 500. Application correlation ID `5f4a49a2-f7f7-42e4-94bc-be35e0b1be6c`.
- Aurora instance `g4t1-crm-prod-reader`, existing log `error/postgresql.log.2026-11-05-2000`, same timestamp 20:11:54 UTC: `syntax error at or near ":" at character 182`.
- The logged count statement had `$1` and `$2` bound, then raw `:p2`, `:p3` and `:p4` after the first `ESCAPE '\'` literal. Thus the failure is SQL parameter binding on the search path; it is not evidence of missing IAM permission or failed connectivity. The service's internal parser implementation was not inspected.

The SQL template in that log contained no client/search parameter values; only safe template and request identifiers are retained here. No production SQL was executed to diagnose it and no new failed request was deliberately generated.

## Correction

Use `ESCAPE '!'` instead of a backslash SQL literal in the directory predicate. Escape input `!` as `!!`, `%` as `!%` and `_` as `!_`; backslashes remain literal input. All search text stays in bound parameters. The same predicate is used for counts, result rows and the confirmed-risk filter branch.

This preserves case-insensitive literal substring matching across client ID, first name, last name and email. Ownership/role restrictions, status filters, confirmed-risk checks, pagination and public response fields are unchanged. No query-count increase, new dependency, endpoint, migration, resource, permission, configuration or slice change.

## Verification and limits

- Before correction, the new SDK-facing compatibility regression failed because the generated query still contained the observed backslash-quote hazard. The existing SQLite-backed cloud harness alone accepts that old query and cannot reproduce Aurora's binding parser.
- After correction, **282 backend tests passed** across client search, public profiles/deletion guards, cloud runtime, Core/audit adapters and the literal-SQL inventory. Seven opt-in Aurora tests were skipped, including a new test that binds parameters after the first LIKE/ESCAPE predicate against the existing separate contract database.
- Search tests exercise local SQLite and the offline Data API adapter over synthetic isolated stores: name/partial name/email/ID, case, no matches, literal `%`, `_`, `!`, backslash and combinations, SQL-like input, status/risk filters, paging/counts/reset, other-Agent exclusion, Admin projection and Root denial.
- TypeScript/Vite production build, normal-bundle demo exclusion, four repository-guard regressions and tracked-file/diff checks passed. No frontend source changed, so no new visual acceptance is claimed. No independent reviewer or GitHub CI pass is claimed.

The first test setup needed its parent temporary directory created, and the local test fixture initially attempted to reuse a TOTP code. The fixture now restores each synthetic session rather than logging in repeatedly. Production authentication and its replay guard were not changed.

## Relation to the client-management PR

The user chose one PR: `keane/client-management-fixes` now combines this SQL correction with safe duplicate email/phone feedback, deletion prerequisites and stale-results handling. The original search branch/commits remain preserved; no separate search PR is needed. KYC fixes are inherited from main via PR #26. The combined source passed350backend/24browser checks, with seven live checks skipped, plus build/demo-bundle/guard checks; see TEST-EVIDENCE.md.

## Release and live acceptance

After review, release the combined PR's Core and SPA together through the team's normal release process. This SQL correction alone changes Core only; the combined PR also contains UI changes. No OpenTofu setting, database migration or new slice is needed. The existing shared-image pipeline may update other selected functions, so retain its existing slice/settings and smoke-test those functions. Never alter document/audio rollout flags as part of this release.

Retest owning-Agent name, partial name, exact ID/email, no matches, reset, combined filters and paging on the deployed website. Confirm 200 responses with consistent rows/counts and no matching syntax errors. Retest other-Agent exclusion and Admin/Root restrictions. The live binding test is opt-in and must use the existing separate contract database, never production/demo data.

**Live resolution remains pending deployment and retest.** The assistant makes no AWS changes; the user has reserved AWS changes for manual execution. Roll back the Core code/image through the existing reviewed process if needed; there is no schema change to undo.

## Live update, 6 November 2026

The user reports the PR #27 deploy succeeded and search now works. The run ID and commit were not recorded. Which of the retests above were tried is not recorded. The Core log filter for `Data API failure` and `Request failed` printed nothing for the 15 minutes before it ran; the Aurora log count was not reported. The opt-in live binding test has not run.
