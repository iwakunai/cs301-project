# Repository publication checks — 13 October 2026

Historical scope: preparing the existing canonical local application for source publication and documenting team contribution instructions. These dated checks precede the current course-branch integration; they are not fresh checks of `keane-and-srikar`. Business code, database contents, UI behavior, architecture resource counts and AWS resources are unchanged by this publication. frontend/README.md's obsolete fixture-only provider statement was corrected to match root documentation and current code.

Fresh local checks:

| Check | Actual result |
|---|---|
| Python 3.12 existing development environment, backend `python -m pytest tests -q` | 179 passed, 1 skipped, 27.38 seconds; existing Starlette/httpx deprecation warning |
| Native OCR coverage | Skipped because native Tesseract is unavailable on this Windows host; Docker/CI native coverage is separate |
| Frontend `npm ci --no-fund --no-audit` | 85 packages installed from committed lockfile |
| Frontend `npm run build` | TypeScript and Vite passed; Vite 2.42 seconds |
| `docker compose config --quiet` | Passed; no daemon required |
| `python -B scripts/test-repository-check.py` | Four isolated cases passed: safe example, forbidden tracked runtime file, credential reporting without leaking its value, and secret detection even in an example file |
| Full Docker stack/real providers/browser | Not rerun: Docker Desktop Linux daemon is unavailable; use dated prior evidence for its original scope only |

The tracked-file guard runs before publication and in CI. Ignore rules exclude runtime/cache/secret files, model weights and the redundant demo ZIP. Synthetic demo documents/audio remain included. Known README/Compose credentials are local fixtures, not actual AWS or paid-provider keys. Pattern scanning is not comprehensive security/PII certification, dependency vulnerability assessment or proof that arbitrary future files are safe.

CI uses isolated test databases and a frontend build; it does not start live AI/audio models, mutate the demo, deploy AWS or demonstrate full project load/security/recovery/cost acceptance. Read the actual GitHub run before claiming cloud/Linux CI success.

The first Linux CI attempt exposed eight KYC integration failures because five test request-date expressions used host-local `date.today()` while the application's policy clock already correctly used Singapore time. Test expectations now explicitly calculate UTC+08 dates, including tests reused by lifecycle checks. No application date guard was weakened or timezone configuration added to hide the mismatch. Existing independent frozen-clock regression verifies the production Singapore clock. Inspect the latest CI run for the corrected outcome; initial failures remain visible in Actions history.

The original application publication used a separate source repository; the course repository already contained its own OpenTofu starter/history. Do not confuse their PR numbers or initial main commits. The current course delivery is branch-only on `keane-and-srikar`, with no new pull request created. Inspect REPOSITORY-STATUS.md and REPOSITORY-IMPORT-AND-CONTRIBUTIONS.md for current baselines, preserved ancestry and contribution limitations. Historical source-host protection failures do not establish the course repository's present protection settings.
