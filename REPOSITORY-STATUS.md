# Repository status - 6 November 2026

Checked at `main` `53750d6`.

Repository: https://github.com/cs301-itsa/project-2026-27T1-g4-t1

Application branch: `main` (the default branch). It preserves the original course history and application contributor history. Do changes on task branches; no pull request is created unless the user explicitly requests one. Clone using docs/project/TEAM-DEVELOPMENT.md before attempting to run the application.

The application runs locally through Docker Compose with synthetic data, and all 21 cloud function handlers are also on `main`. OpenTofu in `tofu/` is the infrastructure owner. **Merging a change to the deploy paths in `.github/workflows/deploy.yml` applies it to AWS automatically;** a documentation-only change does not trigger that. Deployment does not establish acceptance: several slices are selected but their activation is not recorded, and load, failover and cost acceptance remain open.

Current deployment status: docs/aws/AWS-STATUS-AND-NEXT-STEPS.md. Migration plan: docs/aws/AWS-MIGRATION.md. Setup and development: docs/project/TEAM-DEVELOPMENT.md. Integration: docs/project/REVIEWED-INTEGRATION.md. Dated historical receipts retain their original scope and are not fresh acceptance of the current branch.
