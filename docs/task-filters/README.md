# Follow-up task filters — 15 October 2026

The first quick-filter button is now **All**. It clears the quick filter while preserving the selected Status and search text; for example, Pending + All shows pending tasks matching the search. Fresh frontend build and actual rendered check cover this wording change. [Updated preview](06-all-filter.jpg).

The visible quick-filter caption was removed at the user's request. The buttons and accessible group name remain; filtering behaviour is unchanged. [Actual updated desktop preview](05-label-removed.jpg). This follow-up received a fresh frontend build and rendered inspection; the workflow tests below describe the earlier filter implementation.

The task screen has one search field, a labelled Status dropdown and Refresh. All tasks includes pending, in-progress and completed tasks, sorted with unfinished work first and then due date/stable ID. Dismissed tasks are available under Dismissed, preserving Restore. Quick filters narrow unfinished work only; selecting Completed or Dismissed clears the shortcut. Search is retained across status changes. Reset filters restores All tasks, clears the shortcut and search. Matching counts and delivered reminder history follow the displayed tasks.

Completion, dismissal, restore, edit and creation still use the existing API, expected versions and permissions. Completion/dismissal disables reminders; restore keeps them off until explicitly enabled through Edit. No new API, database field, AWS service or migration allocation.

## Actual verification

Root inspected the actual React component with a clearly labelled page-memory API fixture, not the shared running demo. Five synthetic tasks cover every status, past/today/future deadlines and different priorities. Checks passed for:

- All includes completed and excludes dismissed; unfinished work sorts first even when a completed task has an earlier date.
- Pending, In progress, Completed and Dismissed show only their matching cards.
- Overdue, Due today and High priority narrow unfinished tasks; Completed clears the prior Overdue filter.
- Case-insensitive search combines with filters; an unmatched search shows a useful empty state; Reset clears every filter.
- Starting, completing, dismissing and restoring change visible membership and counts after successful synthetic API responses. Restored tasks visibly keep reminders off. Refresh retains filters and page-memory outcomes.
- A deliberately failed update displays its error and leaves the task pending. No successful task update is fabricated.
- Keyboard Tab reaches the status field with a visible focus ring; ArrowDown changes the status and updates results.
- Default desktop and 390px/320px phone layouts are visually inspected. Phone document widths are375/305px respectively, matching client widths without horizontal overflow. Search/status/Refresh containers have44px height after correcting conflicting inherited input styles. The phone status selector was also exercised.

TypeScript/Vite production build passed, eight existing upload/selection checks passed, and nine existing backend task-lifecycle/F4-review cases passed (one existing Starlette/httpx deprecation warning). Repository checks are recorded with the final delivery. An initial backend command referenced a nonexistent test_api.py, collected no tests and was corrected to the actual test_task_lifecycle.py/test_f4_review.py suites; that initial command is not counted as acceptance.

## Preview and evidence

Run npm ci, then npm run dev -- --port=3015 from frontend and open http://127.0.0.1:3015/tests/fixtures/task-filters.html. The fixture never contacts the backend; reloading it resets only its own page memory. Its Fail next update control is a test harness control, not part of the real CRM screen. Vite serves this fixture for development; the default production build uses the existing application entry only.

- [Desktop](01-desktop.jpg)
- [Synthetic failed update](02-failed-update.jpg)
- [390px phone](03-mobile-390.jpg)
- [320px phone](04-mobile-320.jpg)
- [Scoped browser receipt](Browser-Receipt.json)

This is component and existing backend regression acceptance, not a fresh live login/all-role/real-AI/full-audio/AWS test. No independent reviewer is claimed. The original component review performed no shared demo reset, Docker restart, AWS deployment or architecture change. The user subsequently authorized importing these changes into keane-and-srikar; no course pull request is created. The original handoff ZIP is a dated snapshot and is not rewritten by this UI change.
