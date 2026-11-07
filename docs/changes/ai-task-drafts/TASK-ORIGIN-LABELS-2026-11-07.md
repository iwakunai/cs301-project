# Agent task-origin labels - 7 November 2026 (PROPOSED)

Branch feat/task-draft-labels-2026-11-07 starts from freshly fetched/fast-forwarded main04d5350 (PR39), which contains task-span PR38/79d0860 and its implementation12dcee7. The old extraction branch is already merged; these labels are a separate follow-up. The updated documentation paths introduced by main are retained.

## Agent wording

Suggested cards display AI drafted for validated model-authored wording, From source for known source-derived suggestions, and Suggested when older metadata does not establish origin. A MODEL_EXTRACTED fact category alone does not mean the task title/description was model-authored. Selected and dismissed cards retain their existing workflow labels; edited tasks are not presented as untouched AI output.

A short task-panel notice uses a safe server-derived outcome:

| Public status | Notice |
|---|---|
| READY | AI task drafts ready. Review before adding. |
| PARTIAL | Some AI drafts couldn?t be used. Check each suggestion. |
| FALLBACK with suggestions | AI task drafts couldn?t be used. Review the source suggestions. |
| FALLBACK without suggestions | AI task drafts couldn?t be used. Add a task manually. |
| EMPTY | No AI-written tasks available. Check the source for follow-ups. |
| Missing/invalid legacy counts | No outcome notice; do not invent an AI failure. |

READY/PARTIAL/FALLBACK/EMPTY are derived only from bounded integer taskDraftsAccepted/taskDraftsRejected values, never browser input. EMPTY does not assert that AI found no actions: zero accepted/rejected can also mean task objects were omitted. Task and summary outcomes are independent; a summary failure cannot label a successful task draft as failed.

The response projects taskDraftStatus and normalizes known fallback draftMethod to SOURCE using existing extraction provenance; validated MODEL wording retains its marker. Unknown legacy metadata stays unknown. Raw aiDiagnostics, rejection reasons, provider replies and exceptions remain private. Projection works on copies and does not rewrite persisted JSON/proposals or approved history. No extra provider/API call or automatic save/task/approval is introduced.

## Validation and release

Projection, privacy, legacy/invalid metadata and existing cloud owner/approval/summary-retry contracts are covered by backend tests. Twelve new browser cases cover six outcomes at1440/390px, plus four existing task-editor cases; screenshots were inspected. TypeScript/Vite build and guards passed. Exact final counts are in [test evidence](../../project/TEST-EVIDENCE.md). These are isolated fixtures/provider doubles, not live account/UI or Nova acceptance.

Requires the normal reviewed backend and SPA release: Core must provide the safe status/origin projection and the SPA displays it. An older backend or saved proposal without suitable metadata remains compatible and uses neutral labels. No database migration, IAM/model/profile, receiving/publication switch, queue/schedule or allocation change. Preserve all deployed slices and current receiving/publication settings. Updated main reports email availability enabled by the06:07UTC manual apply and PR38deployed around06:24UTC; these are imported deployment observations, not new live verification by this change. Do not revert those settings as part of a UI-label release. Review actual PR plan before teammate merge; frontend/backend changes trigger the existing pipeline. No AWS configuration or production record changed during implementation, and merge/deployment/live acceptance is not claimed.
