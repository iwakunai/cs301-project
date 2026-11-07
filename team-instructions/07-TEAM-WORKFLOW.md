# Team and coding-assistant workflow

To integrate a reviewed application branch, use [the integration guide](../docs/project/REVIEWED-INTEGRATION.md). Keep the course setup and previous removals. The author creates the team PR separately.

Use the default branch `main` as the application baseline and work on a task branch. Read repository AGENTS.md and [TEAM-DEVELOPMENT.md](../docs/project/TEAM-DEVELOPMENT.md). Never push to `main` directly.

1. Confirm requested behavior, actual checkout/branch/head and unfinished changes. Read affected code and current requirements/migration/test evidence.
2. Fetch safely; fast-forward only a clean compatible branch. Never silently stash/reset/delete/force-push someone else's work.
3. Create an agreed task branch. Give parallel builders separate file ownership and review shared API/data/event contracts first.
4. Preserve role/owner/version guards, lineage, durable jobs and human approvals. Keep CRUD within Core and workers grouped by actual workload needs.
5. Update migration/docs/tests in the same relevant change. Inspect rendered UI; state actual checks and open gates.
6. Stage only intentional files and commit with the actual author's identity. Push only the requested branch. Create a PR only after explicit request; another teammate reviews later integration. No self-merge, main push or auto-merge.
7. Share the commit, tests and update instructions. A push does not update another checkout/models/running containers. Coordinate rebuilds and demo mutations/resets.

## Teammate assistant prompt

Copy and replace the final task:

> Work in https://github.com/cs301-itsa/project-2026-27T1-g4-t1 using `main` as the application baseline (on a task branch). First report actual path, branch, commit, dirty changes and file access. Read AGENTS.md, README.md, team-instructions/00-START-HERE.md, docs/project/TEAM-DEVELOPMENT.md, docs/aws/AWS-MIGRATION.md and docs/project/TEST-EVIDENCE.md, then inspect affected source. Preserve contributor history, authorization, source/version lineage, human approvals and local Docker defaults. Local Compose does not use the AWS adapters; merging to main can deploy, so check docs/aws/AWS-STATUS-AND-NEXT-STEPS.md. Make only the requested change, update relevant migration/docs/tests and run meaningful checks; inspect actual rendered UI for frontend changes. Exclude credentials/runtime/model caches from Git. Do not reset shared demos, deploy/delete cloud resources, rewrite history, force-push, push main, merge or create a PR unless explicitly requested. Finish with behavior, tested scope, limits and exact proposed commit. My task is: [concrete task].

Written prompts/roles do not transfer hidden chat state or install agents/tools. Report missing access; discussions can remain read-only. Application code explains current behavior; original requirements and confirmed decisions govern intent. Record contradictions rather than treating old diagrams/screenshots as proof.

Maintain migration documentation with code and receipts with tested commits. OpenTofu is the IaC owner; do not let another tool manage the same resources. Assign real reviewers rather than claiming role names alone provide sign-off. Human teammates must understand the submitted work.
