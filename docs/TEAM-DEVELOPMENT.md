# Build together with the shared wiki

Application: https://github.com/cs301-itsa/project-2026-27T1-g4-t1

Shared knowledge: https://github.com/kweeyf/CS301LLMWIKI

Keep both private and invite each teammate to both through their own GitHub account. Clone them as sibling folders; their names may differ from the original author's local paths. Application code is authoritative for current behavior; original course requirements and confirmed decisions govern intended behavior. The wiki explains those sources and distinguishes discrepancies.

## First setup

```sh
git clone https://github.com/cs301-itsa/project-2026-27T1-g4-t1.git
git clone https://github.com/kweeyf/CS301LLMWIKI.git
cd project-2026-27T1-g4-t1
docker compose up --build -d
docker compose exec ollama ollama pull qwen2.5:3b
```

Use Docker Desktop with Linux containers. See README.md for localhost URLs, synthetic login/TOTP and demo/reset instructions. The synthetic demo pack is included in this repository. Model weights download separately into Docker volumes; first audio processing can also download Whisper's small model. Downloads need network/disk space. On Windows/macOS with 16–32 GB RAM, close unused workloads; actual CPU transcription/AI latency varies. Do not expect fresh-clone model readiness before download. Do not run a demo reset during setup unless requested.

The initial application import merged in [PR #1](https://github.com/cs301-itsa/project-2026-27T1-g4-t1/pull/1) as `b8f4c24a707d193ddc93d2bddce6b3e067ae95ef`. Clone the current default branch for setup, then create a task branch for changes. The original import branch is historical and is not required to run the application.

Paste the wiki's START-A-CHAT.md prompt into the coding assistant and supply a concrete task. AGENTS.md and CLAUDE.md are written instructions; check what the assistant actually loaded. They do not transfer hidden chat state or install live agents.

## One change, two coordinated PRs when needed

1. Inspect both trees and remote freshness. Fetch safely; fast-forward clean main only. Never discard someone else's changes. Create unique app/wiki branches for the task.
2. Implement the requested change in the app. Preserve authorization, human review, source lineage and durable jobs. Update app documentation/tests and AWS-MIGRATION.md when its contracts change.
3. Run relevant tests/builds. Describe what was not checked. Review the diff and tracked-file safety check, stage intended files, commit, push the app branch and open a PR.
4. If shared knowledge changes, update relevant wiki articles and add dated, non-sensitive evidence/catalog entries. Cite the app repository, exact proposed head commit, source paths and test scope. Mark it PROPOSED until merged. Refresh the wiki manifest, run its checker/tests, push a wiki branch and open a linked PR. A layout-only change may need no wiki PR; explain why.
5. Another teammate reviews and merges the app PR first. Fetch and verify the actual resulting main commit (a squash/rebase can change it). The author/agent then updates the pending wiki PR to that merged commit, rechecks current behavior and reruns wiki checks. Another teammate reviews and merges the wiki PR. If the agent is idle, a person resumes it with the two PR links; no watcher is installed.
6. Teammates pull both clean main branches and have their agents reread changed sources. Pushing a branch alone updates neither main nor another checkout. Linked PRs are coordination, not an atomic cross-repository transaction; the wiki may lag while reviewed.

Agents may prepare, test, commit, push task branches and open PRs under the user's implementation request/startup prompt. They must not merge their own PR, enable auto-merge, push main, silently change architecture or implement unrelated discoveries. Record relevant unverified findings as proposals. Use review comments and meaningful tests; a green build is not feature, security, cost or AWS acceptance.

## Checks

```sh
python scripts/check-repository.py
```

This scans tracked paths and common credential patterns without printing matching values. It is not comprehensive PII/security certification. Install backend/requirements-dev.txt in a Python 3.12 virtual environment; from backend run `python -m pytest tests -q`. From frontend run `npm ci`, `npm run lint`, `npm run build` (Node 22.12+). Tests use isolated synthetic stores; do not set TEST_DATABASE_URL to a shared/runtime database. GitHub CI runs these default isolated checks plus frontend build and Compose validation, without AWS, live models or demo resets. The OCR test can skip without native Tesseract; CI installs it to exercise that test.

## Configuration and secrets

Compose's local database password, channel keys and README staff/TOTP values are deliberately synthetic fixtures. No teammate needs your AWS token or personal secret to start locally. frontend/.env.example contains safe optional frontend configuration; browser variables are public, so never put credentials in them. Real `.env` files, keys, session files, databases, model caches, Terraform state and ZIPs are ignored. Ignore rules do not remove already tracked secrets: remove them, rotate/revoke exposed values and assess Git history. Use separate non-Git secure sharing for actual credentials if later needed; never send them through the wiki, PRs or chat.

## Review enforcement

PR templates and agent instructions define the team process. Server enforcement depends on the actual GitHub branch protection/ruleset configuration and account plan. Check repository Settings; do not claim protection just because this document exists. Require another teammate's approval and passing checks where supported. Existing destination main/OpenTofu history is preserved; the application import and subsequent work use PRs. Use Create a merge commit for this import to preserve original contributor commits; avoid squash/rebase for it.

Actual setup result on 13 October 2026: GitHub's API returned HTTP 403 for main protection in both private repos, requiring GitHub Pro or public visibility. Both remain private. The written review process applies, but GitHub currently permits authorized maintainers to bypass it. Do not claim server-enforced PR review until protection is actually enabled and verified.
