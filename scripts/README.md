# Scripts

Run everything from the repository root. Purposes below come from each script's own header.

## Layout rule

**Anything that CI, the deploy pipeline or the backend tests reference by path stays at `scripts/` root.** The Deploy workflow filters on these paths and a rollback runs the *target commit's* `scripts/deploy.sh`, so moving them would break rollback to earlier commits. Everything else is grouped by use in a subfolder.

## Release and AWS operations (root)

Merging a change to `deploy.sh`, `migrate.py`, `release-images.sh` or `release-spa.sh` into `main` deploys to AWS. See [docs/aws/OPENTOFU.md](../docs/aws/OPENTOFU.md).

| Script | Purpose |
|---|---|
| `deploy.sh` | The release path in one command: checks, foundation, migrations, image build, workloads, optional SPA. `check` is offline. |
| `release-images.sh` | Build and push the one Lambda image (`backend/Dockerfile.lambda`, linux/arm64). |
| `release-spa.sh` | Build the Cognito-mode SPA, check the bundle for local credentials, upload it and invalidate CloudFront. |
| `migrate.py`, `migrate-aurora.sh` | Apply `backend/migrations/*.sql` to Aurora through the Data API (plan by default). |
| `seed-cloud.py`, `seed-cloud.sh` | Seed the cloud database through the Data API (Root bootstrap, synthetic demo data). |
| `upload-source-fixture.py`, `.sh` | Put the mock bank's source fixture into the B02 bucket for the imports slice. |
| `provision-assessment.py` | Preview or link exactly two pre-created assessment identities. Never accepts passwords. |
| `verify-transcribe-image.py`, `verify-textract-image.py` | Network-disabled arm64 Lambda image checks. No AWS credentials or provider calls. |
| `lib/aurora-operator.sh` | Shared setup for the operator scripts that talk to Aurora. |

## Repository and test helpers (root)

| Script | Purpose |
|---|---|
| `check-repository.py`, `test-repository-check.py` | Read-only tracked-file guard against secrets and runtime files, and its tests. Run by CI. |
| `evaluate-ai-quality.py` | Synthetic AI quality evaluation. Never changes the model or approves quality automatically. |
| `media-smoke.py` | Run inside the worker container: real synthetic image/PDF and spoken-WAV provider check. |

## `local/` - checks against the Docker Compose stack

Synthetic data only. Receipts are written to `docs/archive/receipts/` or `docs/archive/local-acceptance/`.

| Script | Purpose |
|---|---|
| `reset-demo-data.py` | Reset this Compose project's demo data, keeping model caches. **Destructive**; the default run only prints the target. |
| `docker-integration-check.py` | Integration check against the running local stack. |
| `media-http-check.py` | Real HTTP upload -> durable worker -> OCR/transcription. Imported by the F5, F6 and KYC checks. |
| `channel-http-check.py` | Local MIME and mock-channel attachments, replay and security check. |
| `kyc-demo-http-check.py` | Demo HTTP and worker checks. Mutates synthetic Priya/Amelia; reset afterwards. |
| `F5-runtime-acceptance.py`, `F6-runtime-acceptance.py` | Local onboarding (F5) and KYC (F6) workflow checks on a synthetic client. |
| `core-local-acceptance.py` | Core workflow acceptance in disposable stores. |
| `local-load-check.py`, `local-recovery-check.py` | Bounded load check, and `pg_dump`/`pg_restore` plus object recovery in an isolated schema. |

## `demo/` - building the demo pack

Writes into `Scrooge-CRM-Demo-Pack/`. Several generators run in a temporary Docker container, as their headers show.

| Script | Purpose |
|---|---|
| `generate-demo-assets.py`, `generate-demo-documents.cjs`, `generate-uhnw-demo-documents.cjs` | Generate synthetic originals (documents, PDFs, images). |
| `generate-neural-demo-audio.py` | Piper neural demo speech. |
| `finalize-demo-inputs.py`, `package-demo.py` | Refresh the demo documentation and hash inventory; build a verified ZIP. |
| `render-demo-guides.mjs` | Render the demo guides into the pack's `08-demo-guides/` (needs the `marked` package). |
| `validate-demo-ai.py`, `verify-passport-assets.py` | Local model check on the demo transcript; OCR check on the image specimens. |

The demo generators still point at a `demo-pack/` folder, which is not the real folder name (`Scrooge-CRM-Demo-Pack/`). That mismatch predates this layout and is unchanged.

## `channels/` - channels slice smoke tests

Send one synthetic message into the deployed CRM. They need AWS credentials.

| Script | Purpose |
|---|---|
| `send-test-email.sh` | Send one synthetic client email to the CRM inbox through SES. |
| `send-signed-whatsapp.sh` | Sign and send one synthetic WhatsApp message to the webhook. |
