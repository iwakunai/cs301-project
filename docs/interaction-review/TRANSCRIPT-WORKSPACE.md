# Transcript and task review workspace - 16 October 2026

This replaces the earlier compact panel. The user approved Save draft separately from approval, a prefilled task editor after text selection, and an immutable transcript. Backend code, APIs, provider configuration, storage, jobs and architecture allocations were unchanged by this increment. See the later [review-action simplification](../uiux-cleanup/REVIEW-ACTIONS.md) for the current decision controls.

## Completed workflow

- The filename heads a borderless workspace. A recording player sits above the transcript and task panes. Capture tools and the source queue are hidden while reviewing, with their mounted state preserved; closing returns to the queue.
- Play/pause, ten-second seeks, keyboard-accessible scrubber and speed controls use the authorized original recording. Gold task intervals are coloured inside the seek bar and remain visible over played progress. A compact Tasks control lists timestamped passages and seeks/focuses their tasks without autoplay, including nearby or overlapping intervals. Mobile uses Transcript/Tasks panes.
- Valid provider segment timestamps drive passage highlighting and optional follow scrolling. Selecting text or scrolling stops following; Follow audio resumes it. This is segment alignment, not word timing. A unique, whitespace-normalized source quote can anchor an AI suggestion; repeated or missing quotes receive no guessed timestamp.
- Transcript text remains read-only. Native selection activates the plus button and opens a prefilled editor. Alt+Enter on a focused passage selects that passage for keyboard use. Plus without selection opens a blank editor. Source excerpts are saved as readable task-description context using the existing schema. Selecting a particular repeated passage retains its occurrence in the mounted session; after reopening, repeated saved quotes are labelled ambiguous because no persisted offset field exists.
- Add task, edit, remove, dismiss, undo and restore stage draft choices. Saving sends only summary, selected tasks and dismissed suggestions with the expected proposal version. Only the separate approval action creates approved tasks and a relationship record. Summary-only approval remains valid. Existing profile candidates remain unapplied.
- The editor requires an action, due date and explicit review of the action/responsible person/date. Suggested dates remain editable recommendations, with source/date checks available in details. Summary, other findings and review checks remain accessible without repeating the original text across default panels.
- Unsaved work is guarded on close/navigation. Ambiguities still require comments for approval. Lost save acknowledgements and version conflicts preserve local edits and require reconciliation before another decision. Source-version mismatches block review. Existing server ownership/version/approval checks remain authoritative.
- Audio originals are fetched through the existing authorized access method into a bounded, memory-only Blob, then revoked on unmount/session or ownership loss. Timeout, expired access, unsupported browser codecs and original-access failures retain transcript review with recovery controls. Failed AI still allows read-only transcript/original review and the existing manual-summary workflow.

## Seek-follow correction reported during review

The user found that dragging the audio bar could highlight an offscreen passage. The original follow effect depended on active playback and could stay disabled after manual scrolling. Explicit seeks now reveal the relevant passage while paused or playing and resume Follow audio. Scrolling is confined to the transcript pane, keeping the audio bar in place. Coverage gaps/end-of-recording reveal nearby text without inventing a timed highlight.

A new 40-passage Playwright fixture verifies real pointer dragging at desktop/mobile sizes, paused seeking, Home/End, manual-scroll recovery and visible highlighted passages. All 20 workspace cases passed after the fix; local/Docker builds and three actual production smoke cases passed again. [Inspected mobile seek state](seek-mobile.png). The earlier 19-case receipt did not cover this defect.

## Inline review-comment validation

The user's follow-up replaces the global missing-comment banner with a red Review comments field and a short error immediately below it. Focus moves to the field; `aria-invalid` and its associated error description expose the same feedback to assistive technology. The error persists for whitespace/short input and clears when at least five trimmed characters are present. Approval with ambiguities and Request changes retain their existing requirements. Genuine server/save failures keep their normal global recovery messages.

The inline-validation increment passed 21 cases, including desktop/mobile validation, no duplicate global banner, error clearing and scoped axe checks in the invalid state. Local/Docker builds and the three production/login/read-only smoke checks passed again. [Inspected inline-error render](comments-error-mobile.png). This changes presentation only; backend rules remain unchanged.

## Continuous transcript presentation

The user's final presentation refinement displays transcription as ordinary flowing paragraph text. Provider timing boundaries remain inline spans without separate rows, cards or per-segment timestamp labels. Current playback highlights only its passage; existing AI task highlights remain available elsewhere in the text. Normal line wrapping collapses visual whitespace without changing the canonical source text, stored transcript or selection offsets. Original note formatting is retained.

The continuous-text increment passed 22 workspace cases, including unchanged source text, inline passage layout, current-passage playback, cross-passage selection and long-transcript paused scrubbing at desktop/mobile sizes. Eight transcript/anchor contracts, TypeScript/Vite, Docker build and the three production/login/read-only smoke cases passed again. Updated desktop/mobile/editor/seek screenshots were visually inspected. Existing backend/provider contracts remain unchanged.

## Coloured task intervals inside the audio bar

The user requested removing the detached dots below the player. Actual source-backed task intervals are now gold sections within the seek bar. Played progress remains green elsewhere; gold stays visible even at the recording end. The range remains natively draggable and keyboard-adjustable, with a 32px interaction area around the 8px visible rail. A compact Tasks control doubles as a colour key and opens a bounded timestamped task list; overlapping/nearby tasks remain separately accessible. Escape and selection close the list with focus restored to its trigger. Untimed/unmatched quotes do not produce invented coloured intervals.

All 23 workspace cases passed, including desktop/mobile coloured intervals, visibility after playback, seeking, individual task access and keyboard dismissal. Responsive default/editor axe checks and visual inspection passed. Local TypeScript/Vite, Linux Docker build and the three production/login/read-only smoke cases passed again. A new keyboard regression caught an Escape dismissal gap; it was fixed before the final full pass. [Inspected completed-playback bar](coloured-bar-mobile.png). Backend and provider contracts remain unchanged.

## Honest transcription indicators

Explicit markers returned in the source, such as `[unrecognisable]`, are visually distinguished and never editable. Valid segment coverage gaps of at least five seconds can be expanded as **No transcript for this interval**, with a replay action. Such a gap may be silence; it does not establish failed speech recognition. A failed whole transcription job has no published partial text in the current API. The UI never fabricates missing words, confidence, speakers or failure locations. The prepared AWS adapter currently supplies no segment timing, so playback still works but synchronization and timed task ranges are omitted.

## Verification executed

| Check | Result and scope |
|---|---|
| Workspace Chromium Playwright | 23 passed; synthetic page-memory APIs, real generated WAV playback, selection, dates, staging/save/approval, conflicts, reconciliation, audio failure/session loss, gaps, duplicate quotes, clustered dots and full tab integration |
| Responsive accessibility | Default and editor states at 320/390/768/1440px: no horizontal overflow, no scoped axe A/AA violations; selected desktop/mobile renders visually inspected |
| Existing feedback/motion Playwright | 25 passed |
| Docker production/login/read-only Playwright | 3 passed; no business mutations |
| Frontend helper contracts | 8 transcript/anchor checks, 8 upload checks, 8 KYC calendar checks passed |
| Isolated backend regression | 9 passed: `test_f4_review.py` and `test_task_lifecycle.py`; temporary synthetic SQLite stores |
| Build/runtime | Local TypeScript/Vite and Linux Docker frontend builds passed; frontend restarted, volumes preserved; API/PostgreSQL healthy |

Total: **51 scoped browser cases**, plus the checks above. An initial run found cross-paragraph boundary selection and keyboard selection retention defects; both were fixed and the full focused suite passed. No test was suppressed to obtain a pass.

No live Whisper/Ollama generation, shared-demo approval/upload, AWS/provider acceptance, physical-device/codec matrix, semantic extraction quality or full accessibility acceptance was performed. Browser audio uses a generated silent WAV, not a representative transcription-quality evaluation. Prepared cloud original-access CORS and provider segment availability remain migration acceptance gates. Existing live worker tests have updated selectors but were not executed against the shared demo.

Selected synthetic renders: [desktop](transcript-desktop.png), [mobile transcript](transcript-mobile.png), [mobile editor](transcript-editor-mobile.png).

## Progress and publication

| Stage | Status |
|---|---|
| Requirements/architecture and existing API review | Complete; F4, shared contracts, query/update skills and frontend/AI/integration/audit/test responsibility lenses used |
| Player, immutable transcript, task workflow and recovery | Complete |
| Scoped automated and visual verification | Complete as recorded above |
| Integration baseline | Included the preceding UI implementation and fetched main without discarding commits |
| Publication | Application PR #9 |
| Main integration | Merged as `b1948ca156da2f2c4474088793bae0805f5645a3` |

Role references are design/checking lenses, not independent reviewers. Affected documentation cites exact application commits, preserving dated receipts. The verification above describes this increment rather than later changes.


## Keyboard chooser focus correction - 6 November 2026 (PROPOSED)

Based on merged mainbb7841f. CI exposed a timing-dependent defect in the overlapping-passage task chooser: its initial-focus animation-frame callback could run after the user had focused another choice. Enter then opened the first task instead of the intended second task. Ordinary local repeats passed, while a controlled browser run holding and releasing animation frames reproduced the exact focus theft and wrong task. This is a pre-existing review UI defect; the assessment identity scripts are unaffected.

Initial chooser focus now runs in a layout effect when the chooser is mounted, without a delayed callback. Escape still returns focus to the passage trigger; choosing a task still expands and focuses its existing task row. A regression holds animation frames across dismissal/reopen, focuses the second choice, then releases frames and activates the actual focused element. It failed before the fix and passed after it. The test does not refocus the intended locator before Enter, which would hide the race. No new waits, retries, weakened assertions, API changes or persistence changes are introduced.

The production TypeScript/Vite build passed. The original chooser test and the new regression passed five consecutive runs each (10 checks). The synthetic chooser screenshot was visually inspected and showed focus retained on the second task. An exploratory unfiltered run also included two worker integration tests, which failed to reach their required local staff sign-in UI on this fixture server; those are outside the CI fixture selection and are not claimed as validated. Exact CI fixture results are recorded in TEST-EVIDENCE.md. No shared demo or AWS data/configuration was changed. This changes only frontend focus behavior; no schema, migration, IAM, resource allocation or deployment configuration change is needed.
