# Start here — 15 October 2026

17 October update: current imported application source is `49dc6fa9fcfc8439d698089d5fac8fc751fd0a5e`. Read [the reviewed integration procedure](../docs/REVIEWED-INTEGRATION.md).

Latest task UI: Search + Status + Refresh, with All/Overdue/Due today/High priority shortcuts. All clears only the shortcut; Status and search remain selected. [Current screenshots and scope](../docs/task-filters/README.md).

Repository: https://github.com/cs301-itsa/project-2026-27T1-g4-t1

**Use branch `keane-and-srikar`.** Default main remains the course starter pending team integration. This delivery publishes a branch only; no pull request is created. Use the final delivery receipt for the exact commit and verification results.

The application uses Python and TypeScript/React, built locally first with synthetic data. Docker runs PostgreSQL, Core API, background workers, independent mock banking source, Mailpit, Ollama and frontend. Real local OCR/transcription/AI are available; their outputs require human review.

AWS adapter code exists for Data API, Cognito token verification, private S3, Bedrock, Textract, Transcribe, SQS, SES and audit dispatch. These are offline-tested service clients. **They are not connected to the running application yet.** Cloud repositories, Lambda packaging, infrastructure, permissions and live acceptance remain work. An environment toggle does not complete migration.

Read in order:

1. [Local setup](01-LOCAL-SETUP.md)
2. [Features and demonstration](02-DEMO-AND-FEATURES.md)
3. [AWS migration](03-AWS-MIGRATION.md)
4. [Tests and security](04-TESTS-AND-SECURITY.md)
5. [Cost and teardown](05-COST-AND-TEARDOWN.md)
6. [Contributions](06-CONTRIBUTIONS.md)
7. [Team workflow](07-TEAM-WORKFLOW.md)

Detailed sources: [maintained migration guide](../docs/AWS-MIGRATION.md), [adapter inventory](../docs/AWS-ADAPTERS.md), [test evidence](../docs/TEST-EVIDENCE.md), [resource manifest](../architecture/Fixed-Resource-Manifest.md) and [editable architecture](../architecture/option2-fixed-resource-baseline.drawio). Diagrams describe the target, not a deployed system.

This folder contains instructions. Runnable source comes from the repository branch. A separate instruction ZIP does not contain credentials, runtime state or model weights. Original course requirements and newer confirmed decisions govern intended behavior. Historical receipts prove only their dated scope, not current live state or complete acceptance.
