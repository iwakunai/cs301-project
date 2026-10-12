# Scrooge Global Bank CRM frontend

This preserves and improves the supplied React/TypeScript frontend. It now uses real HTTP requests to the local Python API; browser-only mocks are not the default and there is no automatic staff persona or role switch.

## Run locally

Node.js 22.12 or newer is required. From this folder:

```
npm ci
npm run dev
```

Open http://localhost:3000. Vite proxies `/api` to http://127.0.0.1:8000. For Docker, set `API_PROXY_TARGET=http://api:8000`. Follow the CRM root README to start PostgreSQL, API, worker and separate mock source provider.

Login uses an HttpOnly server session plus a current TOTP. The shared synthetic development password is `LocalOnly!301`; TOTP fixture seed is `JBSWY3DPEHPK3PXP`. Use the root local TOTP helper to obtain a current code. These public local fixtures must never be used in AWS.

Seed staff emails:
- Agent: weiming.tan@staff.scroogebank.internal
- Agent: sarah.jenkins@staff.scroogebank.internal
- Admin: marcus.lee@staff.scroogebank.internal
- Root: jane.root@staff.scroogebank.internal

## Current behaviour

- Role-aware workspace, client directory, Client 360, account opening/closing, transactions, ingestion status, interactions, manual/fixture proposal review, tasks, actual evidence uploads, onboarding and KYC review.
- Server enforces permissions and current ownership. Browser navigation is not the authorization boundary.
- Mutations send CSRF headers; reviewed changes use optimistic versions.
- Uploaded documents/audio contain actual selected bytes, file type and length. Short-lived authorized access opens originals. Signed URLs are not logged.
- Async job displays read persisted server status. A queued response is not a completed operation.
- Compose runs real local Tesseract OCR, Whisper transcription and Ollama proposals; historical fixture providers remain isolated regression inputs. Provider quality still requires human review, and local processing does not establish AWS acceptance. Read the root README and docs/LOCAL-MEDIA.md for current setup and limits.
- Local password recovery reports that a provider adapter is required; it does not fake delivery or reset a password.

## Verification and AWS migration

`npm run build` runs TypeScript checking and produces the static `dist` bundle. `npm run lint` checks types. Dependencies are pinned in package-lock.json. No browser GenAI keys, external font fetches or backend secrets are required.

The HTTP domain contract remains the integration boundary. AWS migration builds this SPA to S3/CloudFront and replaces local auth with Cognito OAuth/PKCE. This Docker/Vite server is not deployed inside Lambda. Provider APIs remain backend-only. See the root implementation notes for cloud gates and repository/provider adapters.

The preserved original mockClient.ts/mockData.ts are reference seed sources, not production adapters; mockClient.ts is excluded from the active TypeScript build.
