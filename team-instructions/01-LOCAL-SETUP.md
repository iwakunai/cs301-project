# Run locally

Install Git and Docker Desktop with Linux containers. Windows/macOS with 16–32 GB RAM are the expected machines. CPU processing can be slow; a GPU is optional. Allow disk space for images, models, database and synthetic uploads.

```sh
git clone --branch keane-and-srikar https://github.com/cs301-itsa/project-2026-27T1-g4-t1.git
cd project-2026-27T1-g4-t1
git status --short --branch
git rev-parse HEAD
docker compose config --quiet
docker compose up --build -d
docker compose ps
docker compose exec ollama ollama pull qwen2.5:3b
```

For an existing checkout, inspect unfinished work before fetching/switching; never force a reset. Coordinate with anyone already running this stack: Compose uses project name `scrooge-bank-crm-local` and fixed localhost ports. Different source folders alone do not isolate its containers/volumes.

The first audio job can download Whisper `small`. Internet/disk are required for downloads; cached weights persist. Wait for actual model readiness before demonstrating. A reference transcript is not a provider result.

| Address | Purpose |
|---|---|
| http://localhost:3000 | Staff CRM |
| http://localhost:8000/health | API health |
| http://localhost:8000/docs | API reference |
| http://localhost:8025 | Local mail inbox |
| http://localhost:8001 | Independent mock source |

[README](../README.md) contains synthetic Agent/Admin/Root login/TOTP instructions. Generate a current code with `docker compose exec api python -m app.auth`; each code is single-use per account. These credentials must never be reused in AWS. Clients do not log into this CRM.

Eight services run: frontend, api, worker, worker-media, postgres, source, mailpit and ollama. PostgreSQL, private objects and model caches persist in named volumes. SQL jobs/private files are local adapters, not SQS emulation or S3 security proof.

After an intentional source update, `docker compose up --build -d` rebuilds affected containers while retaining volumes. Coordinate rebuilds. Inspect `docker compose ps` and bounded logs such as `docker compose logs --tail 100 api worker worker-media`; do not share sensitive raw logs.

- `docker compose stop` pauses containers; `docker compose start` resumes them.
- `docker compose down` removes containers/networks while retaining volumes.
- Do not casually add `--volumes`: that removes persistent data/model caches.

[Reset guide](../docs/DEMO-DATA-RESET.md): preview with `python scripts/reset-demo-data.py`. Only after an explicit reset decision, run `python scripts/reset-demo-data.py --execute-local-reset`. It clears uploaded originals, interactions/proposals/tasks, decisions/jobs/audit/sessions/mail and restores the seed; code/demo assets/models remain. New scheduled imports may appear afterward. Old receipts do not certify reset live state.
