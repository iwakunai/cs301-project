# Reviewed application branch integration

Use the course repository and preserve its original commit history. Local task-branch integration and opening a pull request do not deploy AWS resources. Merging a reviewed change into main can automatically deploy through the current workflow; keep the team deployment hold until CD and the fresh plan are approved.

1. Check origin is https://github.com/cs301-itsa/project-2026-27T1-g4-t1.git. Inspect the working tree and any unfinished merge. Preserve unfinished work; use a separate checkout when necessary.
2. Fetch origin and identify the exact reviewed source and target commits. Start a task branch from the intended target. Never reset, automatically stash or force push.
3. Merge the reviewed branch normally. Resolve conflicts file by file, preserving the current course instructions, implementation contracts and previous intentional removals. Do not rewrite contributor history.
4. Update the affected migration notes and tests. Review the complete proposed diff and documentation links. Stage only intentional files.
5. Run the relevant checks from AGENTS.md and the affected feature guide. State which checks actually ran and which remain open. Local checks do not establish cloud acceptance.
6. Commit using the actual author identity. Push only the requested branch. Open a PR only when explicitly requested; another teammate reviews integration. Never self-merge or push directly to main.

For the usual checks, see [TEAM-DEVELOPMENT.md](TEAM-DEVELOPMENT.md). Preserve existing environment settings, service boundaries and human approval requirements. Shared application images can update several functions in a release; inspect the infrastructure plan and verify existing workflows before enabling a new producer.
