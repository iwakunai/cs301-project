# Shared UI review and isolated backend regression — 13 October 2026

This is a scoped source review by the Feature 4 implementation agent of the lead agent's shared Modal, ClientFinder and skip-link changes. The reviewer authored Feature 4 and therefore does not claim an independent review of that feature's implementation. The screenshot observations below are an actual inspection of lead-agent browser captures, not a separate browser execution or a complete accessibility audit.

Reviewed source: uncommitted frontend changes against baseline commit `b8f4c24a707d193ddc93d2bddce6b3e067ae95ef` on 13 October 2026. This report records the inspected source state at that date, not the current checkout or a later release.

## Shared source review

Files inspected: `frontend/src/components/UI.tsx`, `frontend/src/components/ClientFinder.tsx`, and the skip-link/main-landmark markup in `frontend/src/components/Layout.tsx`.

The first review identified concrete issues, reported them to the lead agent, and then reread the corrections:

| Finding | Correction confirmed in source | Evidence boundary |
|---|---|---|
| Modal treated clicks on its own padding as backdrop dismissal | Backdrop dismissal now checks pointer coordinates against the dialog's bounding rectangle | Source inspection; no separate reviewer pointer test |
| ClientFinder Escape refocused the input after closing, reopening its results through `onFocus` | Escape now restores focus before setting the popup closed | Source event-order review; no separate reviewer keyboard test |
| `aria-expanded` was on an implicit textbox without combobox behavior | Disclosure state is now on the Search clients button; the input remains a labeled ordinary text field | Source markup review; not a complete screen-reader test |
| Custom focus trapping could select hidden controls inside collapsed sections | Redundant document-level Tab trapping was removed; native `showModal()` contains focus, and initial focus checks visible, enabled controls and excludes hidden inputs | Source review; browser/platform coverage remains required |
| Reverted form values still produced a discard warning | Dismissal now compares current input/select/textarea values and checkbox states with the opening snapshot | Source comparison review; generic field snapshots are not complete application state tracking |
| Skip-link hash could be interpreted as an application route | Click prevents default hash navigation, focuses the focusable main landmark, and scrolls it into view | Source review; no independent reviewer activation result |

ClientFinder's effect cleanup marks earlier requests inactive and clears their debounce timer. Earlier asynchronous responses cannot replace results after a newer query effect or unmount. The component still uses the existing authorized `listClients` endpoint with server search, page 1 and five results; it does not implement financial access or impersonation. The popup is a search disclosure with ordinary keyboard-focusable result buttons, not a fully implemented arrow-key combobox.

Source SHA-256 values at rereview:

- `UI.tsx`: `8c9939f18518002df98301f65c672a22cd4b4bd240332b4e68a4fe23b5ad4cdb`
- `ClientFinder.tsx`: `0f790e60dfd41a850a02c73a13d4c12f4ad0d8785165f9352abee003fb84f196`
- `Layout.tsx`: `4dc4881d2a85766a8de958b71d9365ea580ebb1513f9aed370db554898b7fe61`

Residual limitations: individual form Cancel buttons can invoke parent state setters directly and bypass the generic Modal discard prompt. The generic snapshot tracks DOM field values, not every piece of controlled component state, uploaded attachment object or microphone recording. Initial focus may select the visible Close button before form fields because it follows DOM order. These are reported limitations; the reviewer did not alter parent handlers or claim universal unsaved-state protection.

## Actual screenshot inspection

The reviewer opened and visually inspected these PNGs under `frontend/output/playwright/redesign/`:

- `clients-1440.png`
- `overview-1440.png`
- `interactions-1440.png`
- `tasks-1920.png`

The captures show consistent navy/emerald/warm-neutral styling, intact navigation and contextual actions, distinct inactive/unverified/awaiting-review statuses, and no visible overlapping or clipped controls within the inspected captures. Client/source/task empty states are explicit. The source review and approved timeline remain visibly separate; staff reminders explicitly do not contact clients.

A usability refinement remains: the large Client 360 context header and secondary explanatory material occupy substantial vertical space. In the inspected Interactions capture, the source queue begins close to or below the first 900-pixel viewport. Compact secondary context could bring the active work closer to the first screen. This observation is not a functional failure or a measured performance result.

Screenshots alone do not establish contrast ratios, keyboard behavior, narrow-screen behavior, populated draft review, complete functional acceptance or current asset licensing. The lead agent's browser and asset reports own those separate scopes.

## Contrast finding and correction

The reviewer read the lead agent's actual `interactions-accessibility.json` result. It reported inactive filter labels at 4.45:1 against the warm canvas and search text/placeholder at 4.11:1 against white. Those small-text ratios were below the expected 4.5:1.

The Feature 4 agent replaced these muted colors and related source/task/date/provider/chat metadata colors in `frontend/src/features/interactions/workspace.css` with the shared `--ink-muted` token (`#53656d`). Search placeholders now explicitly use that token with opacity 1. Warning, danger and approval colors remain distinct. The correction passed `git diff --check`; automated browser acceptance depends on the lead agent's subsequent rerun, not this source report. No fabricated passing accessibility result is recorded here.

## Isolated backend preservation regression

Before execution, the reviewer inspected the fixtures in `backend/tests/test_features.py`, `test_delivery.py`, `test_security.py`, `test_local_extensions.py` and the media orchestration test, and searched the remaining test imports and database initialization paths. The suite uses temporary synthetic SQLite databases/object paths. The optional PostgreSQL fixtures are activated only by `TEST_DATABASE_URL`, which was explicitly empty for this run.

The reviewer ran a disposable container from `scrooge-srikar-qa-api`, image ID `sha256:ed0ca33259e3aeebf7fce940fff9f92b303950900a69311136101b73c8e82add`, with:

- the repository's `backend/` mounted read-only at `/qa`;
- working directory `/qa` and shell entrypoint;
- `DATABASE_URL=` and `TEST_DATABASE_URL=` explicitly empty;
- collection SQLite/object roots under container `/tmp`;
- `PYTHONDONTWRITEBYTECODE=1` and pytest's cache provider disabled;
- no shared database/object/runtime volume mounted;
- container removal after completion.

Executed inside that isolated container:

```sh
python -m pip install pytest==9.1.1 >/dev/null && python -m pytest tests -q -p no:cacheprovider
```

Actual final stdout:

```text
180 passed in 20.20s
```

Process exit code: **0**. No test skips or pytest warnings were reported. Container-native Tesseract was available, so the native OCR test did not skip. Pip emitted user-bin/PATH notices and an available-version notice before pytest; they were not test failures.

After the run, `git diff --quiet -- backend` returned exit code 0 and `git status --short -- backend` was empty. No backend code, fixtures, schemas or runtime records were modified. The backend suite was not repeated for later frontend-only source/CSS corrections.

This is an isolated local regression receipt for existing backend behavior. It does not prove the redesigned browser workflows, real provider model quality, shared runtime persistence, load/performance, AWS deployment, IAM, Cognito, Data API, S3 protections, cloud failover, banking production acceptance or asset licensing.

## Implementation-owner follow-up ? 13 October 2026

Modal Cancel buttons now carry an explicit data-dialog-cancel marker. Shared capture handling allows the original parent handler only after the user accepts discarding changed DOM fields; rejection preserves the form. The generic snapshot still does not cover every non-field state such as microphone recordings. Initial focus follows visible DOM order. The final browser receipt records subsequent keyboard/Cancel/focus checks separately from this initial independent source review.
