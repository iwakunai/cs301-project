# Repository status - 7 November 2026

Checked at `origin/main` `79d0860` (PR #38, merged 7 November 06:16 UTC). Merges since the previous check at `53750d6`: PRs #28 to #38.

Repository: https://github.com/cs301-itsa/project-2026-27T1-g4-t1

Application branch: `main` (the default branch). It preserves the original course history and application contributor history. Do changes on task branches; no pull request is created unless the user explicitly requests one. Clone using docs/project/TEAM-DEVELOPMENT.md before attempting to run the application.

The application runs locally through Docker Compose with synthetic data, and all 21 cloud function handlers are on `main` and deployed to AWS (21 `g4t1-crm-prod-*` Lambda functions were read live on 7 November). OpenTofu in `tofu/` is the infrastructure owner. **Merging a change to the deploy paths in `.github/workflows/deploy.yml` applies it to AWS automatically;** a documentation-only change does not trigger that. That path ran for every merge in this period, and two of those applies failed and were recovered by manual runs: PR #31 on an S3 state-lock conflict, and PR #37 on a missing `ses:CreateReceiptRuleSet` permission for the deploy role. A fresh open item is one message in the document dead-letter queue, with its alarm firing, plus four Aurora instances where two are expected (the team intends to remove the extra two, pending a team decision).

Deployment does not establish acceptance. Slice activation, the email-intake switches, and what was not verified (including the applied database migrations) are listed in docs/aws/AWS-STATUS-AND-NEXT-STEPS.md. Load, failover and cost acceptance remain open.

Current deployment status: docs/aws/AWS-STATUS-AND-NEXT-STEPS.md. Migration plan: docs/aws/AWS-MIGRATION.md. Setup and development: docs/project/TEAM-DEVELOPMENT.md. Integration: docs/project/REVIEWED-INTEGRATION.md. Dated historical receipts retain their original scope and are not fresh acceptance of the current branch.
