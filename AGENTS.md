# Scrooge Bank CRM implementation workspace

Read README.md, docs/IMPLEMENTATION-PLAN.md, docs/AWS-MIGRATION.md, docs/REVIEW-REGISTER.md and docs/TEST-EVIDENCE.md before editing. The code is local-only with synthetic data; real provider fixtures are explicitly labelled. Do not represent local checks as Cognito/IAM/Data API/S3/Object Lock/provider/performance/failover/cost acceptance.

Keep one Python Core deployment with ordinary CRUD/domain methods and separate responsibility workers at cloud migration. Preserve current ownership/role/version checks, independent post-outcome audit, durable job intents, explicit human approval, original file lineage and contact/response distinction. No browser action may choose a privileged Scheduler mode.

The target diagram/manifest is in architecture/. Planned resource counts are21functions,11buckets,29queues,2APIs,10schedules for one environment. Current code is not a full IaC allocation. Original project requirements, current decisions and direct new user instructions take precedence over historical records.

Use files in backend/app for backend; frontend/src for UI. Retain real API mode as default. Never add client-side identity switching or automatic login. Never include production credentials or runtime databases in source bundles. Existing published local fixture credentials must be removed by a real Cognito adapter before cloud startup is allowed.

Run relevant backend checks and frontend TypeScript/build after behavior changes. Inspect rendered screens for UI edits. Keep docs/tests honest about what changed, what passed and remaining limitations. Cloud deployment and destructive cleanup require an explicit later request and a reviewable resource/permission/cost plan.

Maintain docs/AWS-MIGRATION.md in the same change whenever endpoints, tables, worker kinds, uploads, providers, schedules, permissions, configuration or resource allocations change. Keep the actual-local map, cloud replacement and acceptance tests current. Demo inputs live in Scrooge-CRM-Demo-Pack; runtime Compose uses the demo seed profile, while historical fixtures remain regression-test inputs only.

## Shared development and wiki

Application: https://github.com/cs301-itsa/project-2026-27T1-g4-t1. Knowledge: https://github.com/kweeyf/CS301LLMWIKI. Read docs/TEAM-DEVELOPMENT.md and the wiki START-A-CHAT.md/AGENTS.md when accessible. Report actual checkout paths, branches, commits, source dates and missing access. Questions remain read-only. The user's requested implementation task authorizes its related app edits/tests and directly affected wiki proposals under this workflow; unrelated work needs its own scope.

Inspect each working tree before fetching/pulling. Use --ff-only on clean main; preserve unfinished work. No automatic stash, reset, force push, main push or self-merge. Use a unique task branch in each repository and stage only intentional files. Review changed scripts before execution. Never run resets, production operations, deployments or destructive integration checks as ordinary CI/setup.

For requested implementation, keep current docs/migration notes with the code PR and explain its wiki impact. Propose affected shared knowledge through a separate wiki PR, link both PRs, and mark unmerged app behavior PROPOSED with the exact head commit. A reviewer merges the code first; then confirm the actual merged main commit, update the wiki evidence/status and rerun its checker/tests before another teammate merges the wiki PR. If code changes or is rejected, revise the wiki proposal. No wiki-impact change needs only an explicit reason in the code PR; do not create empty wiki PRs. No background agent or cross-repository transaction is installed.

Never send application secrets/runtime data into the wiki. Local fixture credentials are intentionally public within these private repos and must not be reused for AWS. .gitignore prevents ordinary accidental adds; tracked secrets require removal and rotation, not just an ignore rule. Finish with tests actually run, limitations and both PR links or the concrete missing access/tool step. Role files do not prove independent review.

## Course repository import

This branch proposes the course repository as the app development destination. Preserve both original Git histories and the existing tofu/ starter. Use a normal merge commit for the import; never squash/rebase or rewrite authors/dates to manufacture contribution evidence. The original source repository remains provenance. No AWS adapter code, deployment or IaC ownership selection is added by the import.
