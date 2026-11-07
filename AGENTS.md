# Scrooge Bank CRM implementation workspace

Read README.md, docs/project/IMPLEMENTATION-PLAN.md, docs/aws/AWS-MIGRATION.md, docs/project/REVIEW-REGISTER.md and docs/project/TEST-EVIDENCE.md before editing. All data is synthetic. Local Compose remains the default way to run the code, and a cloud deployment also exists (docs/aws/AWS-STATUS-AND-NEXT-STEPS.md); real provider fixtures are explicitly labelled. Do not represent local checks as Cognito/IAM/Data API/S3/Object Lock/provider/performance/failover/cost acceptance.

Keep one Python Core deployment with ordinary CRUD/domain methods and separate responsibility workers at cloud migration. Preserve current ownership/role/version checks, independent post-outcome audit, durable job intents, explicit human approval, original file lineage and contact/response distinction. No browser action may choose a privileged Scheduler mode.

The target diagram/manifest is in architecture/. Planned resource counts are21functions,11buckets,29queues,2APIs,10schedules for one environment. `tofu/` defines that allocation and `deploy/slices.txt` selects what is deployed. Original project requirements, current decisions and direct new user instructions take precedence over historical records.

Use files in backend/app for backend; frontend/src for UI. Retain real API mode as default. Never add client-side identity switching or automatic login. Never include production credentials or runtime databases in source bundles. Existing published local fixture credentials must be removed by a real Cognito adapter before cloud startup is allowed.

Run relevant backend checks and frontend TypeScript/build after behavior changes. Inspect rendered screens for UI edits. Keep docs/tests honest about what changed, what passed and remaining limitations. Cloud deployment and destructive cleanup require an explicit later request and a reviewable resource/permission/cost plan. The only deployment automation is `scripts/deploy.sh` and `.github/workflows/deploy.yml` (docs/aws/OPENTOFU.md): they plan first and apply only after typed approval locally or, in the workflow, after a pull request whose plan passed (the `plan-gate` check) is merged to main, and nothing automates `destroy`. The workflow also offers a manual rollback, and `deploy/slices.txt` lists the deployed slices.

Maintain docs/aws/AWS-MIGRATION.md in the same change whenever endpoints, tables, worker kinds, uploads, providers, schedules, permissions, configuration or resource allocations change. Keep the actual-local map, cloud replacement and acceptance tests current. Demo inputs live in Scrooge-CRM-Demo-Pack; runtime Compose uses the demo seed profile, while historical fixtures remain regression-test inputs only.

## Team development

Application: https://github.com/cs301-itsa/project-2026-27T1-g4-t1. The application is on the default branch `main`; make changes on a task branch. Read docs/project/TEAM-DEVELOPMENT.md. Report actual checkout paths, branches, commits, source dates and missing access. Questions remain read-only. The user's implementation request authorizes related code, documentation and tests; unrelated work needs its own scope.

Inspect the working tree before fetching or pulling. Use --ff-only on a clean branch only; preserve unfinished work. No automatic stash, reset, force push, main push or self-merge. Use a task branch and stage only intentional files. Review changed scripts before execution. Never run resets, production operations, deployments or destructive integration checks as ordinary CI/setup.

Keep current documentation, AWS-MIGRATION.md and actual test evidence with each relevant change. Mark unmerged behavior PROPOSED with its exact commit. Push only the requested branch; do not create a pull request until the user explicitly requests one. Another teammate reviews integration; no background synchronization or automatic merge is installed.

Never publish credentials or runtime records. Local fixture credentials are intentionally documented for synthetic development and must not be reused for AWS. Ignore rules prevent ordinary accidental adds; tracked secrets require removal and rotation, not just an ignore rule. Finish with actual checks, limitations and the branch/commit delivered. Written role instructions do not prove independent review.

## History and infrastructure

Preserve both original Git histories and the existing tofu/ starter. Use normal merge ancestry for integration; never squash/rebase or rewrite authors/dates to manufacture contribution evidence. Original source commits remain provenance. OpenTofu is the IaC owner (PR #3). Code on `main` does not by itself establish live acceptance.
