# Course application delivery — 15 October 2026

Latest imported application source: `49dc6fa9fcfc8439d698089d5fac8fc751fd0a5e`. Includes the theme, transcript/audio review, Agent workspace and AI reliability updates, plus existing task filters. Original history and unchanged course infrastructure starter are retained. Read [the repeatable sync guide](docs/SYNC-FROM-PERSONAL.md).

Repository: https://github.com/cs301-itsa/project-2026-27T1-g4-t1

Delivery branch: `keane-and-srikar`. The branch preserves the original course history, application contributor history and existing `tofu/` starter. The default branch remains unchanged; no pull request is created by this delivery. Clone and switch to this branch using docs/TEAM-DEVELOPMENT.md before attempting to run the application.

The application is local-first and uses synthetic data. Real AWS service adapter code and offline contract tests are included, but current FastAPI/database/auth/storage/workers still use their local integrations. Lambda packaging, application wiring, infrastructure, permissions and live AWS acceptance remain migration tasks. No deployment, demo reset or teardown is performed by preparing this branch.

Read docs/TEAM-DEVELOPMENT.md for setup and development guidance; docs/AWS-ADAPTERS.md and docs/AWS-MIGRATION.md describe current adapter capabilities and remaining work. Dated historical receipts retain their original scope and are not fresh acceptance of this integrated branch.
