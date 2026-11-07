# Start here — 15 October 2026

6 November update: the current application is `main`; for what is deployed, read [AWS status](../docs/aws/AWS-STATUS-AND-NEXT-STEPS.md). Merging a change to a deploy path into `main` applies it to AWS automatically. Read [the reviewed integration procedure](../docs/project/REVIEWED-INTEGRATION.md).

Latest task UI: Search + Status + Refresh, with All/Overdue/Due today/High priority shortcuts. All clears only the shortcut; Status and search remain selected. [Current screenshots and scope](../docs/changes/task-filters/README.md).

Repository: https://github.com/cs301-itsa/project-2026-27T1-g4-t1

**Use the default branch `main`** and work on task branches; no pull request is created unless explicitly requested. Use the final delivery receipt for the exact commit and verification results.

The application uses Python and TypeScript/React, built locally first with synthetic data. Docker runs PostgreSQL, Core API, background workers, independent mock banking source, Mailpit, Ollama and frontend. Real local OCR/transcription/AI are available; their outputs require human review.

AWS adapter code exists for Data API, Cognito token verification, private S3, Bedrock, Textract, Transcribe, SQS, SES and audit dispatch. **Local Compose does not use them; the deployed cloud runtime does**, through separate Lambda entry points. Live acceptance remains incomplete. An environment toggle does not turn a local run into a cloud one.

Read in order:

1. [Local setup](01-LOCAL-SETUP.md)
2. [Features and demonstration](02-DEMO-AND-FEATURES.md)
3. [AWS migration](03-AWS-MIGRATION.md)
4. [Tests and security](04-TESTS-AND-SECURITY.md)
5. [Cost and teardown](05-COST-AND-TEARDOWN.md)
6. [Contributions](06-CONTRIBUTIONS.md)
7. [Team workflow](07-TEAM-WORKFLOW.md)

Detailed sources: [maintained migration guide](../docs/aws/AWS-MIGRATION.md), [adapter inventory](../docs/aws/AWS-ADAPTERS.md), [test evidence](../docs/project/TEST-EVIDENCE.md), [resource manifest](../architecture/Fixed-Resource-Manifest.md) and [editable architecture](../architecture/option2-fixed-resource-baseline.drawio). Diagrams describe the target; AWS status records what is deployed.

This folder contains instructions. Runnable source comes from the repository branch. A separate instruction ZIP does not contain credentials, runtime state or model weights. Original course requirements and newer confirmed decisions govern intended behavior. Historical receipts prove only their dated scope, not current live state or complete acceptance.
