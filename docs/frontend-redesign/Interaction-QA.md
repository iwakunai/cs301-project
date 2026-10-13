# Feature 4 browser regression receipt

Date: 13 October 2026 (Singapore). This is a dated execution receipt, independent of the current branch. This receipt covers the delegated Interaction/Follow-up browser checks against the preserved `scrooge-srikar-qa` local runtime and the redesigned frontend at `http://localhost:3000`. It does not establish AWS or banking production acceptance.

## Actual execution

`frontend/tests/browser/interaction-flow.spec.ts` exercises the real HTTP API through UI sign-in and UI mutations, with authenticated read-only API requests used to verify saved outcomes. It uses only the repository's existing synthetic Sarah fixture. There is no identity switch, mocked API response, reset, forged Origin, direct database write or backend change. Genuine TOTP replay rejections wait for the next time step; an actual server login throttle waits 61 seconds before another attempt.

Initial runs exposed two test selector errors: the original source paragraph shared text with a prefilled summary textarea; the status badge renders `IN PROGRESS` while the saved enum is `IN_PROGRESS`. The selectors were corrected. A concurrently started synthetic login received a genuine HTTP 429, and subsequent logins were coordinated with the other QA agents. The 429 was not bypassed.

Actual completed commands, run from `frontend/`:

```powershell
npx.cmd playwright test tests/browser/interaction-flow.spec.ts --reporter=list --output=output/playwright/interaction-test-results
# Genuine AI case passed in 12.1s; manual/task case failed on the status-label test selector.

npx.cmd playwright test tests/browser/interaction-flow.spec.ts --grep 'captured sources' --reporter=list --output=output/playwright/interaction-test-results
# 1 passed (4.8s total); manual/task case 4.2s; exit code 0.
```

Thus both cases have actual passing executions, in separate runs. This receipt does not describe the earlier combined run as passing. After those executions, the screenshot helper was changed to scroll to the top before full-page capture, avoiding fixed navigation being captured halfway down a scrolled page; that presentation-only helper adjustment was not separately rerun by this reviewer.

## Verified outcomes

- Capturing a synthetic source saves an unapproved source. No approved timeline record exists before staff review.
- The manual review shows the saved original, accepts an edited summary and requires the explicit approval action. The saved timeline matches that summary, and the task IDs remain unchanged.
- A task is created with HIGH priority, an explicit calendar date and an enabled staff-only reminder. Editing saves the current description and revised date.
- Two genuine browser tabs open the same task version. After one tab saves, the stale tab receives HTTP 409; its dialog preserves the unsaved input and displays the server conflict. The saved current description/date remain intact.
- The task moves through PENDING, IN_PROGRESS, COMPLETED, restored PENDING, then CANCELLED (displayed as DISMISSED). Completion/dismissal disable reminders; restoring keeps them disabled; an explicit edit can re-enable them. Reloading and showing history retrieves the dismissed task. The final saved task version was 7.
- The 390-pixel follow-up history view has no page-level horizontal overflow. The browser run raised no uncaught page errors in the manual/task journey.
- A genuine `OLLAMA_LOCAL` worker generated an AI draft. The reviewer compared the source and entered explicit review comments, then approved the summary with zero selected tasks. A saved approved interaction existed afterward, and task IDs were unchanged. The UI retained the warning that unsupported model quotes had been omitted; this is not a claim that the model's complete extraction was accurate.

Actual safe receipt references (runtime only): manual source `SRC-5adfa922103140f7bed9ad3dd4d749e9`, approved interaction `INT-62a9c2177d864586a8180f9832574277`, task `TASK-c3964d7d99ac41cd9e273e389f44f5c4`; AI source `SRC-37af1095a37a4cd2bd3564a189a1521c`, proposal `PROP-d203ad96142b49cebb157b7cfd74f567`, approved interaction `INT-3aed3d3ff11b4966a5c4449489433f12`.

## Rendered review and limits

The reviewer opened the actual manual timeline, stale-edit dialog, mobile dismissed-task history and real AI proposal screenshots from ignored `frontend/output/playwright/interaction-qa/`. The source/provenance, conflict message, retained inputs, dates, reminder state and zero-task approval controls were visible. The mobile task card and footer attribution fit the viewport. Scrooge/Icons8 attribution remained visible in the supplied-assets demo.

These checks did not exercise recorded audio transcription, browser microphone permission/recording cleanup, inbound MIME or WhatsApp attachments, AI rejection/clarification, dated suggestion selection/dismissal/undo, reminder worker dispatch at a future due date, or concurrent ownership reassignment. The broader workspace suite and backend receipt cover separate scopes; they must not be inferred from this file. The AI test explicitly skips with a saved status/error receipt if a future genuine worker is unavailable within its bounded wait; a skip is not a passing AI workflow.

The source additions are confined to the new browser spec and this receipt. Runtime screenshots and JSON receipts remain ignored; no credentials, model cache or runtime database is added to version control.
