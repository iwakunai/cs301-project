# Review actions simplification - 17 October 2026

The review panel now has two main actions: **Save draft** and **Approve summary**, including the selected task count when applicable. The earlier Approve / Needs clarification / Reject draft selector is removed. It selected a backend decision mode rather than performing an action, making the first Approve misleading and duplicating the actual submission button.

## Investigation and decision

Two read-only agents reviewed the current backend/requirements and the action hierarchy. Project query and change-impact procedures and requirements, interaction/media and UX/accessibility responsibilities informed the decision; this is not independent teammate approval.

The governing Feature 4 brief says the Agent reviews, edits, clarifies, approves or rejects suggestions and only approved information enters authoritative history. It does not require three equally prominent mode buttons. Rejection remains available because leaving a draft pending and explicitly refusing it are different outcomes.

`features.review_proposal` handles CLARIFY by storing a status, feedback, decision lineage and audit marker. It leaves the source ready for review and advances the guarded source version. It sends no message, assigns nobody and queues no model/contact/handoff work. The backend route and existing CLARIFICATION_REQUESTED records remain compatible, but the routine UI no longer offers an action that could imply a follow-up pipeline. Saving an unfinished draft is the ordinary way to return later; source checks and issue resolution still precede approval.

| Control | Result |
|---|---|
| Save draft | Saves summary/task edits, dismissals and typed issue resolutions. Creates no approved interaction or tasks. |
| Approve summary [& N tasks] | Explicitly approves the saved summary and selected tasks under current server guards. |
| More actions > Reject draft | Opens a separate confirmation. Rejecting closes that proposal without creating an approved interaction/tasks; the original source remains available for a new explicitly requested draft. |
| Approval note (optional) | Recorded with approval, not by Save draft. Existing legacy ambiguity feedback remains required where applicable. |

The workspace header's duplicate Save button is hidden while the review panel is open. Rejection requires saved edits, has a separate optional reason, and returns to review on Escape/Back without losing approval notes or list state. Empty/unavailable summaries and unresolved issues can be rejected without first manufacturing a summary or resolutions. Save/approve/reject progress labels reflect the action actually running.

Authorization, source/client/proposal versions, explicit separate saves, legacy feedback, typed resolutions and uncertain-outcome recovery remain. No endpoint, request schema, provider, worker or AWS resource changes. The selected-task overview is now keyboard focusable so its bounded scroll area is usable without a pointer.

## Verification

- **39 review browser cases passed**, 28.5 seconds: the existing 23 cases and 16 cleanup cases. Includes two-action hierarchy, confirmed/cancelled rejection, save/decision separation, dirty-state blocking, legacy clarification records, typed/legacy issue gates, keyboard/focus, desktop/mobile axe, maximum task list and existing audio/recovery behavior.
- **16 isolated F4 backend cases passed**, 2.45 seconds. New regression proves legacy CLARIFY creates no approved interaction/task or non-audit job and remains editable with valid source lineage.
- TypeScript/Vite build, eight transcript contracts, normal-bundle simulator exclusion, four repository guard regressions and whitespace checks passed.
- Two rebuilt Docker login/read-only smoke cases passed in 6.5 seconds, including five viewport sizes and scoped login accessibility checks.
- Local Docker frontend rebuilt/restarted without a data reset. Desktop/mobile approval and rejection renders were visually inspected: [desktop review](actions-desktop.png), [mobile review](actions-mobile.png), [desktop rejection](reject-desktop.png), [mobile rejection](reject-mobile.png).

Fixtures hold edits in browser memory and use synthetic content. A missing fixture favicon returned 404; no product runtime exception was observed. These scoped checks do not establish full accessibility, model quality or AWS acceptance. Earlier cleanup test counts and renders remain dated history; this receipt supersedes their action hierarchy.
