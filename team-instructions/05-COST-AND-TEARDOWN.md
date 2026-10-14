# Budget and deliberate cleanup

Confirmed envelope: **USD400, Weeks 5–12, no Free Tier/credits deducted, no man-hour costs.** Estimate each AWS service using expected paid usage and AWS Pricing Calculator; state assumptions and keep screenshots. Historical budgets are planning evidence, not a fresh quote or guarantee for this code.

Before deployment, refresh actual resources, provider/model selection, retained storage/logs, callbacks/retries/audit/repair, expected load and tax treatment. This handoff does not reprice services. Budget alarms notify; they do not impose a hard cap.

Lambda workers run when invoked; no permanent per-user instance is required. API/queue calls, provider tokens/pages/audio minutes and data movement incur usage charges. Aurora runtime depends on supported configuration and deliberate scheduling. Storage, snapshots, retained objects/logs, keys/secrets and standing resources may still charge while usage pauses. Do not prorate every service by the same uptime or assume every service stops identically.

Use bounded authorized cloud windows, concurrency/retry limits, small synthetic inputs, necessary schedules only and frequent usage review. Load tests need a duration/rate/provider budget. A mocked-provider throughput test does not prove actual provider capacity.

## Pause is not deletion

Local `docker compose stop` pauses containers; `docker compose down` removes containers but retains named volumes. Neither deletes AWS. Local reset clears demo progress; it is not cloud teardown. Coordinate shared stacks.

The confirmed project-end decision is to retain nothing when teardown is requested. Prepare one IaC owner, tags, stack outputs and exact inventory. Avoid irreversible Compliance Object Lock for a disposable prototype. Governance retention still requires deliberate bypass permissions; stack deletion can leave retained objects or billable resources.

A future explicitly authorized teardown must:

1. Confirm exact account/Region/environment/resource list and save a pre-delete inventory.
2. Pause ingress/schedules/new provider work; drain or deliberately discard synthetic jobs/callbacks.
3. Handle every S3 version/delete marker/retention and DB backups/snapshots under the no-retention decision.
4. Delete reviewed stack/dependencies; inspect residual ECR, logs, buckets, backups, queues, secrets, keys, DNS/certificates and related resources. Record delayed/scheduled deletion and remaining charges honestly.
5. Record post-delete inventory and follow-up cost evidence; never use account-wide wildcard deletion.

No cloud deletion or paid call is executed by these instructions. Resolve IaC ownership, retention and final evidence before requesting cleanup.
