# Documentation

Current guides are grouped by topic. Dated or superseded material is in [`archive/`](archive/). Start with the [project README](../README.md).

| Folder | What is in it |
|---|---|
| [`aws/`](aws/) | The AWS deployment: [migration plan](aws/AWS-MIGRATION.md) (the maintained local-to-AWS map), [current status](aws/AWS-STATUS-AND-NEXT-STEPS.md), [OpenTofu and the deploy pipeline](aws/OPENTOFU.md), [adapters](aws/AWS-ADAPTERS.md), [apply and teardown](aws/AWS-APPLY-AND-TEARDOWN.md), [state bucket and deploy role](aws/AWS-STATE-BUCKET-AND-DEPLOY-ROLE.md) |
| [`aws/slices/`](aws/slices/) | One folder per deployed slice, named as in `deploy/slices.txt`: `core-audit`, `imports`, `channels`, `transcribe`, `textract`, `ai`, `reminders-kyc-notify` |
| [`auth/`](auth/) | Sign-in and access: [`auth-2fa`](auth/auth-2fa/IMPLEMENTATION.md), [`custom-sign-in`](auth/custom-sign-in/README.md), [`cloud-security`](auth/cloud-security/README.md), [`assessment-accounts`](auth/assessment-accounts/README.md) |
| [`changes/`](changes/) | One folder per change to the application, each with the problem, the change, how it was verified and its limits: AI quality and task drafts, interaction review, uploads, task filters, UI/UX cleanup, the Scrooge theme, the frontend redesign, plus fix notes for client management, search and KYC |
| [`demo/`](demo/) | Running and presenting the local build: [runbook](demo/DEMO-RUNBOOK.md), [15-minute plan](demo/PROJECT-DEMO-PLAN-15-MINUTES.md), [input and KYC test matrix](demo/INPUTS-AND-KYC-TEST-MATRIX.md), [demo data reset](demo/DEMO-DATA-RESET.md), [local media](demo/LOCAL-MEDIA.md), and the [role and tab walkthrough](demo/ROLE-AND-TAB-WALKTHROUGH.md) explaining Agent, Admin and Root |
| [`project/`](project/) | How the team works and what has been verified: [team development](project/TEAM-DEVELOPMENT.md), [reviewed integration](project/REVIEWED-INTEGRATION.md), [implementation plan](project/IMPLEMENTATION-PLAN.md), [issue register](project/IMPLEMENTATION-ISSUE-REGISTER.md), [review register](project/REVIEW-REGISTER.md), [test evidence](project/TEST-EVIDENCE.md), [feature gaps](project/FEATURE-GAPS-2026-11-07.md) |
| [`archive/`](archive/) | History kept for the record: the [status log](archive/STATUS-LOG.md) moved out of the README, one-off implementation updates (F4, F5, F6), reviews, PR drafts, [`receipts/`](archive/receipts/) (dated verification JSON and screenshots), [`local-acceptance/`](archive/local-acceptance/) and [`plans/`](archive/plans/) |

Receipts and the two code inventories in `archive/` are recorded evidence. They are moved, not edited, so paths inside them describe the layout at the time they were written.

When a change affects an endpoint, table, worker kind, provider, schedule, permission or resource allocation, update [aws/AWS-MIGRATION.md](aws/AWS-MIGRATION.md) in the same change, as [AGENTS.md](../AGENTS.md) requires.
