Current interface: [Transcript and task workspace](TRANSCRIPT-WORKSPACE.md), with the later [review-action simplification](../uiux-cleanup/REVIEW-ACTIONS.md). The dated compact-panel implementation below is retained as history; its immediate-selection-save workflow is superseded by explicit Save draft staging.

# Compact interaction review - 16 October 2026

The previous proposal panel repeated the source, dates and approval instructions across a banner, comparison columns and task sections. The user requested a filename heading, summary and extracted tasks with ordinary action buttons.

## Interface

- The heading uses the original audio filename, then the source title, then Interaction draft. A short Draft badge remains.
- Summary and task cards are the main content. Repeated guidance, extracted-statement lists and the unapplied profile editor are removed from this panel. Editing the draft sends only summary/task changes; stored profile candidates are preserved and remain unapplied.
- Add task is a normal button that opens an inline editor. Select task saves the checked action/date into the proposal. It does not create an approved task. Selected tasks appear once.
- Dismiss, Undo, Dismissed and Restore retain the existing saved suggestion choices and local date edits.
- Original text/provenance and per-task source context are collapsed. Review checks retain the deduplicated ambiguity messages. Required approval comments, version checks and explicit final decisions remain in place. Request changes still records CLARIFY; it does not trigger regeneration.
- One approval sentence replaces repeated instructions. No source, model output or stored proposal is automatically rewritten.

## Verification

Seven isolated Playwright cases passed, covering filename fallback, optional source details, real button/editor controls, date preservation, selection without approval, dismissal/undo/restore, summary-only approval, required comments, edit/save/cancel, save failure and decision conflicts. Both default and expanded layouts passed scoped axe checks at 320, 390, 768 and 1440 pixels, without horizontal overflow. The fixture uses only page-memory synthetic data and simulated decisions.

The 25 existing feedback/motion browser cases and three actual Docker production/login/read-only smoke cases also passed: 35 scoped browser cases total. Five isolated backend F4 review tests, eight upload contracts, eight calendar checks, local TypeScript/Vite and Docker frontend builds passed. The initial focused run had one incorrect heading locator; the alert assertion was corrected and the final focused suite passed twice.

The frontend was rebuilt/restarted without resetting volumes. No live model generation, original upload, business decision, cloud call or full workflow acceptance was performed by this verification. The existing live worker integration case was updated for the new button names but was not executed against the shared demo.

Selected visually inspected synthetic renders: [desktop](review-desktop.png), [mobile](review-mobile.png), [task editor](task-editor-mobile.png).

## Publication and wiki impact

This dated implementation used base commit `fc3d3601d90b7f0c849012d8e8d5cde1b0d57ddc`. It was included in application PR #9, merged as `b1948ca156da2f2c4474088793bae0805f5645a3`. The links above describe the subsequent interface.

No wiki update is needed for this presentation change. The current F4, shared-contract and frontend articles describe source-grounded proposals, optional follow-ups and explicit guarded approval; those claims remain accurate. They do not specify the removed panel wording or layout. No endpoint, schema, provider/job contract, architecture allocation or merged implementation status changes. Historical sources remain intact.
