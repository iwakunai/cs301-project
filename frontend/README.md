# Scrooge Global Bank CRM frontend

This preserves and improves the supplied React/TypeScript frontend. It now uses real HTTP requests to the local Python API; browser-only mocks are not the default and there is no automatic staff persona or role switch.

## Run locally

Node.js 22.12 or newer is required.

First start the backend services from the repository root:

```sh
docker compose up -d postgres source api worker worker-media mailpit ollama
```

If the standard Compose frontend is already using port 3000, stop that service with `docker compose stop frontend` before starting Vite. This preserves the backend services and volumes. Then, from `frontend/`:

```
npm ci
npm run dev
```

Open http://localhost:3000. Vite proxies `/api` to http://127.0.0.1:8000. For Docker, set `API_PROXY_TARGET=http://api:8000`. Follow the CRM root README to start PostgreSQL, API, worker and separate mock source provider.

Keep Vite on port 3000, which is allowed by the local API Origin guard. Use the same backend startup and port arrangement for `npm run dev:demo`; only the artwork mode differs. Follow the root README for the initial model download.

Login uses an HttpOnly server session plus a current TOTP. The shared synthetic development password is `LocalOnly!301`; TOTP fixture seed is `JBSWY3DPEHPK3PXP`. Use the root local TOTP helper to obtain a current code. These public local fixtures must never be used in AWS.

Seed staff emails:
- Agent: weiming.tan@staff.scroogebank.internal
- Agent: sarah.jenkins@staff.scroogebank.internal
- Admin: marcus.lee@staff.scroogebank.internal
- Root: jane.root@staff.scroogebank.internal

## Frontend redesign and supplied demo branding

The frontend uses a navy workspace, warm canvas, emerald actions, task-oriented dashboard, consistent client sections and role-specific navigation. Routes and inactive sections load on demand. See [design decisions](../docs/frontend-redesign/Design-and-Research.md) and [verification](../docs/frontend-redesign/Verification.md).

Normal dev/build commands now include the reviewed runtime art under `public/scrooge`, with visible Icons8 attribution, About & credits, pause/reduced-motion/static fallbacks and themed feedback. The demo commands remain compatible aliases in behavior. Original artwork stays local and ignored; `scripts/prepare-mascot.py` can reproduce ignored derivatives from the authorized source folder for deliberate review/copy. [Current behavior and tests](../docs/scrooge-theme/README.md) supersede the historical demo-only restriction in the older asset review.

`npm run test:e2e` exercises the live synthetic QA stack; it creates synthetic records. Run against an isolated local environment, not production or a shared prepared demonstration. Browser artifacts stay under ignored `output/playwright/`. The production-only smoke check is explicitly enabled with `PRODUCTION_CHECK=1` and `FRONTEND_URL` pointing at a default production preview. The component fixture under `tests/fixtures/` is development test input and is absent from the production entry graph.

## Existing integration behaviour

- Role-aware workspace, client directory, Client 360, account opening/closing, transactions, ingestion status, interactions, manual/fixture proposal review, tasks, actual evidence uploads, onboarding and KYC review.
- Server enforces permissions and current ownership. Browser navigation is not the authorization boundary.
- Mutations send CSRF headers; reviewed changes use optimistic versions.
- Uploaded documents/audio contain actual selected bytes, file type and length. Short-lived authorized access opens originals. Signed URLs are not logged.
- Async job displays read persisted server status. A queued response is not a completed operation.
- Compose runs real local Tesseract OCR, Whisper transcription and Ollama proposals; historical fixture providers remain isolated regression inputs. Provider quality still requires human review, and local processing does not establish AWS acceptance. Read the root README and docs/LOCAL-MEDIA.md for current setup and limits.
- Local password recovery uses expiring, single-use links captured in Mailpit and requires the existing authenticator. AWS authentication and external email delivery require their migration adapters.

## Verification and AWS migration

File selection and recording use shared controls. Direct document batches contain up to five originals with explicit categories; capture drafts stay only in the current client workspace. Upload recovery checks acceptance before retrying the same registration. See [the upload guide and dated evidence](../docs/upload-experience/README.md). Run `npm run test:uploads` for selection/acceptance/retry contracts.

`npm run build` runs TypeScript checking and produces the static `dist` bundle. `npm run lint` checks types. Dependencies are pinned in package-lock.json. No browser GenAI keys, external font fetches or backend secrets are required.

The HTTP domain contract remains the integration boundary. AWS migration builds this SPA to S3/CloudFront and uses Cognito-backed custom staff sign-in (with OAuth/PKCE as an operator-selected rollback). See [custom sign-in configuration, rollout and tests](../docs/custom-sign-in/README.md). This Docker/Vite server is not deployed inside Lambda. Provider APIs remain backend-only. See the root implementation notes for cloud gates and repository/provider adapters.

The preserved original mockClient.ts/mockData.ts are reference seed sources, not production adapters; mockClient.ts is excluded from the active TypeScript build.
