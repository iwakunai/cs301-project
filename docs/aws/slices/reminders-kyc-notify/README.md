# reminders-kyc-notify cloud slice — 5 November 2026

> **Status update, 6 November 2026 (checked at `main` `53750d6`):** merged through PR #9 at `4181bce`, and the slice is in `deploy/slices.txt`; `REMINDER`, `KYC_REVIEW` and `NOTIFICATION` are on, as read from Lambda on 6 November; the reminder and email checks in steps 3 and 4 are not recorded. The text below keeps its original date and scope. Current deployment status: [AWS status](../../AWS-STATUS-AND-NEXT-STEPS.md).


Written when this slice was proposed on `feat/reminders-kyc-notify` (handlers at `ce2596c`), based on `feat/imports-slice` at `719e495`. Its evidence here is offline tests only (see [Offline evidence](#offline-evidence-5-november-2026)).

The slice gives working handlers to the six functions the manifest assigns to follow-up reminders (F2), the periodic KYC lifecycle (F6) and client email. It adds no AWS resources: the functions, `reminder-q`, `kyc-q`, `notify-q`, `feedback-q` and their DLQs, the `reminder-due` and `kyc-due` schedules, the SES configuration set and the `ses-feedback` EventBridge rule already exist in the manifest and in OpenTofu. The business rules were already in `features.py` (used by the local worker); the handlers wrap them with the same lease/idempotency pattern as the imports Processor.

## Flow

```
reminder-due schedule (daily 00:00 Asia/Singapore) {"mode":"SWEEP"}
  -> reminder_due: open tasks due today or earlier, reminders on, active owner
     -> one REMINDER job per task version (dispatch marker)       -- publisher --> reminder-q
reminder_worker (reminder-q): recheck owner / task version / status
     -> one in-app reminder  reminder:<taskId>:<version>  (stale task -> suppressed)

kyc-due schedule (daily 00:00 Asia/Singapore) {"mode":"SWEEP"}
  -> due_sweep: COMPLETED review with nextReviewDate <= today
       -> one KYC_REVIEW job per review version + date (dispatch marker)  -- publisher --> kyc-q
     IN_REVIEW, deadline passed, no actual response, not on HOLD -> EXPIRED (expected version)
kyc_worker (kyc-q): recheck owner / review version / saved date
     -> review IN_REVIEW, fresh risk assessment, one HIGH in-app task  kyc-task:<clientId>:<cycle>

Agent "Record contact" (EMAIL) -- Core --> attempt REQUESTED + NOTIFICATION job  -- publisher --> notify-q
Core client/account/onboarding changes --> NOTIFICATION job (purpose)            -- publisher --> notify-q
notify_worker (notify-q): recheck owner, client version, attempt still REQUESTED, not on HOLD,
     review open, address = current client email   (stale -> suppressed, nothing sent)
     -> delivery record SEND_REQUESTED  ->  SES SendEmail (tag attemptId=<jobId>)
     -> ACCEPTED (message ID) | FAILED (SES refused) | UNKNOWN (timeout/5xx)  on delivery + attempt
     redelivery after SEND_REQUESTED -> UNKNOWN, never a second send

SES configuration set -> EventBridge rule ses-feedback -> feedback-q
feedback_worker: dedup by event ID; correlate tag -> delivery (and SES message ID if known)
     Delivery -> DELIVERED; permanent Bounce -> BOUNCED; Reject -> FAILED   (forward only)
     first DELIVERED anchors the KYC response deadline once (IN_REVIEW and not on HOLD)
     Send / DeliveryDelay / Complaint / transient bounce: recorded on the delivery only
```

Delivery is never treated as a client response: the Agent records the actual response through Core, and only that lets the review complete.

## What changed

| Area | Change |
|---|---|
| `app/features.py` | `sweep_due(..., reminders=True, kyc_reviews=True)`: each schedule runs one half. Local worker unchanged (both halves). |
| `app/lambda_handlers/_jobs.py` (new) | Shared claim (lease) / still-claimed check / complete / bounded failure / post-outcome audit / revision capture for the three job consumers. A 4xx domain refusal (stale owner, version conflict) is terminal at once; anything else retries via SQS up to 3 attempts. |
| `app/lambda_handlers/_sweep.py` (new) | Runs one half of `sweep_due` under a SERVICE actor and captures the revisions it made. |
| `reminder_due.py`, `due_sweep.py` | Accept exactly `{"mode": "SWEEP"}`. |
| `reminder_worker.py`, `kyc_worker.py` | Partial-batch SQS consumers (envelope, queue ARN and kind checked by `process_sqs_batch`) around `features.execute_job`. |
| `notify_worker.py` | SES sender described above. Messages are fixed synthetic texts per purpose (no client data beyond the address). Notices for unknown purposes are suppressed. |
| `feedback_worker.py` | SES EventBridge consumer described above, with its own partial-batch loop (the body is an EventBridge event, not a job envelope). Events with no or unknown `attemptId` tag are acknowledged and ignored. |
| `publisher.py` | `QUEUE_ENV`: `REMINDER` → `AWS_QUEUE_URL_REMINDER_Q`, `KYC_REVIEW` → `AWS_QUEUE_URL_KYC_Q`, `NOTIFICATION` → `AWS_QUEUE_URL_NOTIFY_Q`. |
| `tests/cloud_harness.py` | Rewrites the KYC sweep's `jsonb_array_elements(...)` to SQLite `json_each` so the sweep runs offline. Test-only; Aurora runs the original SQL. |
| OpenTofu `tofu/workloads` | `enabled_job_kinds` accepts the three kinds, only with the `reminders-kyc-notify` slice. notify-worker gets `SES_FROM_ADDRESS` = `<ses_from_local_part>@<domain_name>` (default `no-reply`). New `ses_sandbox_recipients`: verified recipient identities added to the `ses_send` policy while the SES sandbox is on. No resource, schedule or queue change. |

Audit: `REMINDER_*`, `KYC_REVIEW_*`, `NOTIFICATION_COMPLETED/FAILED` per job, `NOTIFICATION_DELIVERED/BOUNCED/FAILED` per feedback event (stable event IDs, so retries do not duplicate), plus `*_STATE_RETAINED` revision events for every reminder, task, KYC and delivery change. The B10 copy follows through the existing audit queue.

## Offline evidence (5 November 2026)

- Backend `pytest` (`backend/.venv`, Python 3.12, `--ignore=tests/live`): **837 passed, 45 skipped, 0 failed**. `tests/test_reminders_kyc_notify_slice.py` (33 tests) drives the real Core routes and the real Data API adapter over the SQLite fake: publisher routing; reminder sweep once per task version, Singapore calendar day, completed task suppressed, reassigned client terminal; KYC sweep opens one cycle and one task, redelivery is a duplicate, changed review suppressed, expiry only when unanswered and not on hold, `reminder-due` never touches KYC; both sweeps accept only their fixed payload; notify sends once and records ACCEPTED (not a response, no deadline), FAILED and UNKNOWN saved, a crash after SEND_REQUESTED is never resent, HOLD suppresses, a stale client notice is suppressed, foreign queue/kind refused; feedback DELIVERED anchors once, duplicates and later bounce/delay change nothing, UNKNOWN resolved by feedback, transient vs permanent bounce, HOLD records delivery without anchoring, mismatched message ID and unknown tags ignored, feedback arriving before the send outcome is not overwritten, foreign queue and malformed events fail the record. `tests/test_lambda_entry.py`: the six handlers are no longer stubs.
- **Not run:** workloads `tofu test` (OpenTofu was not installed in this session; two new runs were added: `reminder_kyc_notify_jobs_need_their_slice`, `reminders_kyc_notify_handlers_get_what_they_read`), the Lambda image under the Runtime Interface Emulator, frontend checks (no frontend change), `tests/live`.

Not proven offline: SES sending, sandbox behaviour and real feedback event shapes, the EventBridge rule delivering into `feedback-q`, IAM (including the sandbox recipient-identity requirement), the Scheduler payload, SQS batch behaviour, Aurora locking and the `jsonb` sweep SQL on Aurora.

## Before deploying

1. **Run `tofu test` in `tofu/workloads`** and fix anything the two new runs find.
2. **Pending NOTIFICATION jobs.** Every client create/update/verify/delete, account open/close and onboarding decision since the cloud went live has saved a NOTIFICATION job that is still PENDING. Enabling `NOTIFICATION` sends them all. Most will be suppressed (client version moved on) or FAILED (unverified recipient in the SES sandbox), but check first:
   ```sql
   SELECT payload::jsonb->>'purpose' AS purpose, count(*) FROM jobs WHERE kind='NOTIFICATION' AND status='PENDING' GROUP BY 1;
   ```
   If the team does not want them sent, agree on marking them FAILED with a note before enabling the kind. This is a decision for the team, not something the handlers do.
3. **SES sandbox (M5).** While the sandbox is on, SES only sends to verified identities, and IAM must also allow `ses:SendEmail` on each recipient's identity. For the demo: verify one or two team inboxes in SES, give demo clients those addresses, and list them in `ses_sandbox_recipients`. Request production access only if the project needs to email unverified addresses.
4. **Sender.** `no-reply@<domain_name>` uses the existing domain identity `itsag1t7.com` (DKIM already set up). Nothing to verify separately.

## Operator steps

Steps 1 and the job-kind parts of 3 and 4 are done: all three kinds were turned on together in one deploy on 6 November, not one at a time. The smoke test and the checks in steps 2 to 5 are not recorded.

Since PR #8, a merged pull request whose plan passed is the approval, and the merge auto-applies (`docs/aws/OPENTOFU.md`).

1. **Deploy the functions (this pull request).** It adds `reminders-kyc-notify` to `deploy/slices.txt`, keeping the slices already there. Read the PR's plan: expect the six functions with their roles and log groups, plus the slice's queue mappings and schedules, to be added; the existing functions move to the new image; **no destroys**. Merging builds the image and applies it.
   - While `transcribe` is in `deploy/slices.txt`, the deploy script applies `tofu/workloads/transcribe-<TRANSCRIBE_ROLLOUT>.tfvars.example` *after* the private `WORKLOADS_TFVARS`. The overlay sets `schedules_enabled = true`, so the `reminder-due` and `kyc-due` schedules are **enabled**. At the time it also fixed `enabled_job_kinds`, so the three kinds stayed off; it no longer sets that list (`tofu/workloads/functions.tofu:7-13`). The sweeps then save `REMINDER`/`KYC_REVIEW` jobs as PENDING, and the publisher does not send them until step 3.
2. Smoke-test by invoking directly:
   - `reminder-due` and `due-sweep` with `{"mode":"SWEEP"}` → JSON counts; nothing else accepted.
   - Create a task due today for Agent A's client, invoke `reminder-due`, check a REMINDER job is PENDING.
3. Add `REMINDER` and `KYC_REVIEW` to `enabled_job_kinds`, apply, and check a reminder appears for Agent A and the reminder-q DLQ stays empty. Set the list in `WORKLOADS_TFVARS` in both the `plan` and `production` environments. It takes effect on the next manual Deploy run or the next merge that touches a deploy path, and the plan should show only the publisher's `ENABLED_JOB_KINDS` changing.
4. After step 2 of *Before deploying*, add `NOTIFICATION` the same way, then record an EMAIL contact on a client whose address is a verified sandbox recipient. Expect: attempt ACCEPTED within about a minute, then DELIVERED after SES feedback, with the response deadline set. Record the SES message ID, the delivery record and the audit events.
5. Check the schedules ran the next day (CloudWatch logs of `reminder-due` and `due-sweep`; `schedule-failure` queue empty).

## Open points

- **Sweep bound:** each daily sweep handles at most 200 tasks or reviews per run; the rest wait for the next day. Fine for the demo; a large backlog needs a repeat-until-empty run or a shorter schedule.
- **Staff email kinds** (`STAFF_RECOVERY`, `STAFF_SECURITY_NOTICE`) are not handled here: on AWS, Cognito sends staff email.
- **Complaints** are recorded on the delivery record only; nothing stops a later contact to an address that complained.
- **Feedback can arrive before notify-worker saves the send outcome.** Both only move statuses forward, so the later save keeps DELIVERED (tested).
