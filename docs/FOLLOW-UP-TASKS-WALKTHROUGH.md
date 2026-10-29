# Status filtering — 15 October 2026

Use Search tasks and Status together. **All tasks** includes pending, in-progress and completed work; unfinished tasks appear first. **Dismissed** lists tasks you can restore. Overdue, Due today and High priority apply to unfinished work; selecting Completed or Dismissed clears the shortcut. **Reset filters** restores the default view. Completion/dismissal still stops reminders, and restoring keeps them off until Edit explicitly enables them. Read [actual checks and screenshots](task-filters/README.md).

# Follow-up tasks: from a conversation to a useful next action

Updated 8 October 2026. This explains the actual local application, not deployed AWS.

## Start with the conversation

Open the client → **Interactions & AI**. Add a note, upload a voice memo/meeting recording, or receive a synthetic email/WhatsApp message. The original is kept separately from the normalized text. Audio runs through a saved job and real local Whisper transcription; it is not uploaded into Follow-Up Tasks. Transcription can mishear words and does not reliably identify speakers.

## Ask AI for a draft

Prepare AI Draft queues a job. The local Ollama model proposes a summary, requests/concerns/commitments and possible actions, with exact supporting quotes. It must not invent a deadline from “next week” or treat a possible plan as a promise. Pending/failed processing stays visible. The current model's semantic quality is still under evaluation: valid JSON and a matching quote do not guarantee correct interpretation.

At this point there is **no approved interaction and no authoritative task**. Every machine-extracted action starts as an optional, unselected suggestion, including actions with explicit ISO dates.

## Keep only what helps

Read the actual transcript beside the proposal. Edit the summary. General remarks such as “I have been wondering where things stand” are not follow-up tasks. Expand **Make this a follow-up task** only for an action you want. The date is recommended from a supported explicit transcript date and remains editable; confirm the responsible person and intended deadline before saving it. **No date is required to dismiss or leave a suggestion unselected. Approving a summary with zero tasks is allowed.** Ambiguities still require explanatory review comments. **Dismiss this**, inside a numbered suggestion card, saves your choice to ignore that suggestion. A notification names the exact suggestion and provides **Undo**. **Dismissed (count)** opens compact history with **Restore**. Dismiss and undo do not create tasks or delete the source. The original machine suggestion is retained for history.

If you already added a dated task to the proposal, use **Edit proposal → Remove → Save** to remove it. Cancel discards your unsaved edits. Clarify or reject the entire proposal when appropriate. Ambiguities require explanatory feedback before approval; source/profile/version changes force a fresh review.

Example: a meeting says “I'll send an update next week.” AI may identify an action, but it cannot safely choose a date or speaker. Sarah can leave that action unselected until its date is agreed. In the revised demo recording, “Monday, December 14th, 2026” supports a recommended **2026-12-14**; Sarah can change it before saving and approving. A yearless month/day can use the saved capture year only as a clearly labelled assumption requiring review. Relative, tentative, conflicting, invalid or multiple dates stay unresolved; no hidden rollover is applied.

## Approve once, then manage saved tasks

Approval saves the reviewed interaction and only the selected dated tasks in one transaction. Each AI-derived task links back to the approved interaction. A manually created task is allowed too; it does not claim to be AI-derived.

Open **Follow-Up Tasks**:

| Control | Effect |
|---|---|
| Edit | Change title, explanation, due date, priority and reminder setting; server checks owner and current version |
| Start | Mark IN_PROGRESS; preserve the current reminder setting |
| Complete | Mark COMPLETED and stop future reminders |
| Dismiss task | Mark CANCELLED, stop reminders and hide it from the active list |
| Show Completed / Cancelled Tasks | See retained history, including dismissed tasks |
| Restore | Return a cancelled task to PENDING, preserving its disabled reminder setting; Edit explicitly enables reminders if you want them again |

Dismissal is reversible removal from the active queue. It is not permanent destruction of the original conversation, approved decision or audit history. Completing/dismissing an ordinary task does not certify client identity or complete a KYC review.

## What the reminder really means

Enabled means eligible for a future due sweep. The local worker saves a reminder after it processes an eligible, current task. “Awaiting due dispatch” is not proof of delivery. A changed, completed or cancelled task fences an already queued reminder so an old job cannot resurrect it. Reminders are **internal staff alerts**; this feature does not automatically send client WhatsApp/email messages.

The project uses the Singapore calendar day for due processing. A meeting task due in the future should not already show a delivered reminder. After restoring a dismissed task, use Edit to choose whether you want reminders again.

## The code and future AWS path

Today the browser calls the Python Core API. Proposal edits/review and task create/update live in `backend/app/features.py`; records/revisions live in PostgreSQL. AI and reminder work use durable local jobs and separate worker responsibilities. The page is `frontend/src/features/interactions/FollowUpTasksTab.tsx`.

In AWS the same proposal/task commands belong inside the single Core API Lambda; they are ordinary methods, not one Lambda per button. AI processing maps to the AI Worker and Bedrock adapter. Due reminders map to the planned scheduled Due Reminder and SQS Reminder Worker. Data API, actual SQS publication/consumer behavior, Cognito/IAM and protected S3 still need cloud adapters and tests. No additional function or diagram allocation was added for these UI controls.

## What was actually checked

The visible Amelia test used her real uploaded meeting, actual Whisper/Ollama processing and a human-edited proposal. Four undated suggestions were dismissed; one explicitly dated progress-update task was approved and linked to the saved interaction. The browser then edited, dismissed, inspected history and restored that same task. Isolated tests additionally cover stale versions, wrong owners, reminder cancellation and Singapore midnight.

These are scoped local checks. They do not establish full model quality, cloud delivery or every project requirement.


## Decision feedback — 9 October 2026

If the proposal contains ambiguities, **Approve** requires review comments explaining how they were confirmed or excluded. **Request Clarification** always requires comments describing what needs checking. Required comments must have at least five non-whitespace characters; **Reject** does not require comments. Unselected suggestions still need no due date.

Previously the failure appeared at the top of the long panel, making the click appear inactive. Validation now highlights/focuses the comments field and displays the error beside the decision buttons. API errors also appear there. Approval, rejection and clarification have distinct success notices; only approval creates the reviewed summary and selected tasks. No comments or approval are fabricated automatically.
