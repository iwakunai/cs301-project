# Team setup and development

For reviewed branch integration, follow [the integration guide](REVIEWED-INTEGRATION.md). It preserves course documentation, previous removals and original Git history without creating a team PR.

Repository: https://github.com/cs301-itsa/project-2026-27T1-g4-t1

Current delivery branch: `keane-and-srikar`. The default branch remains unchanged pending team integration. The existing course history, application commits and OpenTofu starter are retained. No pull request is created for this delivery; the user will request one separately.

## First setup

Install Git and Docker Desktop, use Linux containers, then run:

```sh
git clone https://github.com/cs301-itsa/project-2026-27T1-g4-t1.git
cd project-2026-27T1-g4-t1
git switch --track origin/keane-and-srikar
docker compose up --build -d
docker compose exec ollama ollama pull qwen2.5:3b
```

If the local delivery branch already exists, inspect its working tree and use `git switch keane-and-srikar` instead. Never reset or overwrite unfinished work to follow these instructions. On Windows or macOS with 16–32 GB RAM, allow disk space for images, model downloads and runtime volumes. The first audio job can download Whisper's small model; CPU transcription and AI latency vary by machine. A fresh clone is not model-ready before its downloads complete. Do not run a demo reset during setup.

Open http://localhost:3000. Local mail is http://localhost:8025, API documentation http://localhost:8000/docs and health http://localhost:8000/health. README.md documents synthetic staff/TOTP fixtures, demo inputs and the eight-service runtime. Downloaded models and runtime data remain outside Git.

Give your coding assistant AGENTS.md, README.md, docs/AWS-MIGRATION.md, docs/TEST-EVIDENCE.md and a concrete task. Ask it to report the actual branch/commit and sources loaded. These written instructions do not transfer hidden chat state or install live agents.

## Make a change

1. Inspect the working tree and fetch remote status safely. Fast-forward only a clean compatible branch; never discard another person's changes.
2. Create a task branch from the agreed application baseline. Implement the requested change while preserving authorization, source lineage, human approval and durable job semantics.
3. Update affected documentation, tests and AWS-MIGRATION.md in the same change. Mark proposed behavior with its exact source commit and describe unverified findings.
4. If the change adds handlers for a cloud slice (a slice in `tofu/modules/manifest/main.tofu` whose functions are stubs on `main`), add that slice to `deploy/slices.txt` in the same change, before opening the pull request. The PR plan then shows the slice's functions being added and merging deploys them; without it the handlers merge but never run, and a later edit to the list is a separate deploy. Keep every slice already listed (a slice left out is planned for removal) and keep new job kinds out of `enabled_job_kinds` until the slice's runbook says to add them.
5. Run relevant checks and inspect rendered screens for UI changes. Review the diff and tracked-file safety scan, then stage only intended files and commit with the actual author's configured identity.
6. Push the requested task branch. Do not create a pull request, merge, enable auto-merge, push main or force-push unless the user explicitly requests the applicable action. Another teammate reviews a later integration.
7. Teammates fetch and update their own clean checkouts after reviewed integration. A branch push does not change main, another checkout or its running Docker containers.

For the history import, preserve original commit ancestry with a normal merge. Squashing, rebasing or rewriting authors/dates would undermine the promised original commit evidence. A branch named for two people does not create joint authorship; original Git metadata and per-commit diffs are the recorded evidence.

## Checks

```sh
python scripts/check-repository.py
python scripts/test-repository-check.py
```

These scan tracked paths/common credential patterns and test that guard; they are not comprehensive security/PII certification. Install backend/requirements-dev.txt in an isolated Python 3.12 environment; from backend run `python -m pytest tests -q`. Use Node 22.12+ and run `npm ci`, `npm run lint`, `npm run build` and `npm run test:uploads` from frontend. Tests use isolated synthetic stores. Do not point TEST_DATABASE_URL at a shared/runtime database.

CI runs local isolated checks, native OCR, frontend build/upload contracts and Compose validation. It does not use live AWS, start actual AI/audio models, reset a demo or prove complete performance/recovery/cost acceptance. Read actual run results before claiming success for the integrated course branch.

## Configuration and secrets

Compose's database password, channel keys and README staff/TOTP values are synthetic local fixtures. They must never be reused for cloud deployment. Safe .env.example files contain reference configuration only; frontend variables are public. Never commit actual credentials, session records, databases, model caches, Terraform/OpenTofu state or release ZIPs. Ignore rules do not remove already tracked secrets: remove exposed values, rotate/revoke them and assess history. Use approved secure channels for real credentials.

AWS adapters are prepared service clients and tests, not complete runtime wiring. Read AWS-ADAPTERS.md and the maintained migration plan before enabling any real calls. Cloud startup remains blocked while local identity/providers are selected. The local Uvicorn Docker image needs separate Lambda runtime packaging.

## Review enforcement and infrastructure

Written guidance and templates are process instructions, not server-enforced protection. Check actual course repository settings before claiming enforced review. No protection/settings change is performed here.

The preserved tofu/ files contain a Singapore AWS provider/version starter. They do not allocate the CRM or prove a previous deployment. Select one IaC owner deliberately, define the resource/permission/cost plan and collect live acceptance before deployment. Setup never runs init/apply/destroy or paid service calls. PROPOSED at `bad9871` on `infra/opentofu-aws-2026-10-29`: OpenTofu definitions of the fixed allocation with offline tests; see [OPENTOFU.md](OPENTOFU.md). The offline checks need no AWS credentials and must never be replaced by `apply` for validation. `scripts/deploy.sh` and `.github/workflows/deploy.yml` automate plan and apply: the Deploy workflow plans every pull request (the `plan-gate` check is meant to gate merging to main), applies automatically when a pull request is merged to main, and has a manual rollback. Setup and the ordinary CI checks (`crm-checks.yml`) still never run `apply`.
