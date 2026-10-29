# Single source of truth for the fixed one-environment allocation described in
# architecture/Fixed-Resource-Manifest.md. Keys are the diagram IDs used there.
# Counts are asserted by tests/manifest.tftest.hcl.

locals {
  # Enablement slices follow docs/AWS-MIGRATION.md stages 5-6.
  slices = ["core-audit", "imports", "channels", "documents-audio", "ai", "reminders-kyc-notify"]

  # sse = "kms" uses the shared bucket key; the SPA origin uses SSE-S3 so CloudFront OAC can read it.
  buckets = {
    spa        = { id = "B01", sse = "s3", versioned = false, object_lock = false }
    source-s3  = { id = "B02", sse = "kms", versioned = true, object_lock = false }
    raw        = { id = "B03", sse = "kms", versioned = true, object_lock = false }
    quarantine = { id = "B04", sse = "kms", versioned = true, object_lock = false }
    mime       = { id = "B05", sse = "kms", versioned = true, object_lock = false }
    audio      = { id = "B06", sse = "kms", versioned = true, object_lock = false }
    transcript = { id = "B07", sse = "kms", versioned = true, object_lock = false }
    evidence   = { id = "B08", sse = "kms", versioned = true, object_lock = false }
    trail-s3   = { id = "B09", sse = "kms", versioned = true, object_lock = false }
    audit-s3   = { id = "B10", sse = "kms", versioned = true, object_lock = true }
    artifacts  = { id = "B11", sse = "kms", versioned = true, object_lock = false }
  }

  # consumer = function that reads the queue. max_receive is the redrive limit to the matching DLQ.
  work_queues = {
    ingestion      = { consumer = "processor", max_receive = 5 }
    mime-q         = { consumer = "email-adapter", max_receive = 5 }
    audio-q        = { consumer = "audio-start", max_receive = 5 }
    audio-result-q = { consumer = "audio-result", max_receive = 5 }
    ai-q           = { consumer = "ai-worker", max_receive = 3 }
    reminder-q     = { consumer = "reminder-worker", max_receive = 5 }
    doc-q          = { consumer = "doc-start", max_receive = 5 }
    doc-result-q   = { consumer = "doc-result", max_receive = 5 }
    kyc-q          = { consumer = "kyc-worker", max_receive = 5 }
    notify-q       = { consumer = "notify-worker", max_receive = 3 }
    feedback-q     = { consumer = "feedback-worker", max_receive = 5 }
    auth-q         = { consumer = "auth-worker", max_receive = 5 }
    audit-q        = { consumer = "audit-writer", max_receive = 5 }
  }

  delivery_failure_queues = {
    capture-failure  = { purpose = "Audit Capture asynchronous invoke OnFailure" }
    target-failure   = { purpose = "EventBridge rule target failures" }
    schedule-failure = { purpose = "Scheduler target failures" }
  }

  # timeout_seconds bounds the queue visibility timeout (6x) and must stay under the 900s Lambda cap.
  functions = {
    core            = { slice = "core-audit", timeout_seconds = 29, memory_mb = 1024 }
    publisher       = { slice = "core-audit", timeout_seconds = 60, memory_mb = 512 }
    capture         = { slice = "core-audit", timeout_seconds = 60, memory_mb = 512 }
    audit-writer    = { slice = "core-audit", timeout_seconds = 60, memory_mb = 512 }
    auth-worker     = { slice = "core-audit", timeout_seconds = 30, memory_mb = 256 }
    manifest        = { slice = "imports", timeout_seconds = 29, memory_mb = 256 }
    fetch           = { slice = "imports", timeout_seconds = 120, memory_mb = 512 }
    processor       = { slice = "imports", timeout_seconds = 300, memory_mb = 1024 }
    email-adapter   = { slice = "channels", timeout_seconds = 60, memory_mb = 512 }
    wa-adapter      = { slice = "channels", timeout_seconds = 29, memory_mb = 512 }
    audio-start     = { slice = "documents-audio", timeout_seconds = 120, memory_mb = 512 }
    audio-result    = { slice = "documents-audio", timeout_seconds = 120, memory_mb = 512 }
    doc-start       = { slice = "documents-audio", timeout_seconds = 60, memory_mb = 512 }
    doc-result      = { slice = "documents-audio", timeout_seconds = 180, memory_mb = 1024 }
    ai-worker       = { slice = "ai", timeout_seconds = 240, memory_mb = 1024 }
    reminder-due    = { slice = "reminders-kyc-notify", timeout_seconds = 60, memory_mb = 256 }
    reminder-worker = { slice = "reminders-kyc-notify", timeout_seconds = 60, memory_mb = 256 }
    due-sweep       = { slice = "reminders-kyc-notify", timeout_seconds = 60, memory_mb = 256 }
    kyc-worker      = { slice = "reminders-kyc-notify", timeout_seconds = 60, memory_mb = 256 }
    notify-worker   = { slice = "reminders-kyc-notify", timeout_seconds = 60, memory_mb = 256 }
    feedback-worker = { slice = "reminders-kyc-notify", timeout_seconds = 60, memory_mb = 256 }
  }

  # Fixed payloads: a browser body can never select these (HTTP and Scheduler are separate entries).
  # Expressions and rates are provisional until measured; all schedules ship DISABLED.
  schedules = {
    import-fetch        = { target = "fetch", expression = "cron(0 2 * * ? *)", payload = { mode = "DAILY_IMPORT" } }
    reminder-due        = { target = "reminder-due", expression = "cron(0 0 * * ? *)", payload = { mode = "SWEEP" } }
    kyc-due             = { target = "due-sweep", expression = "cron(0 0 * * ? *)", payload = { mode = "SWEEP" } }
    outbox-publish      = { target = "publisher", expression = "rate(1 minute)", payload = { mode = "PUBLISH" } }
    audit-repair        = { target = "capture", expression = "rate(15 minutes)", payload = { mode = "REPAIR" } }
    lifecycle-repair    = { target = "core", expression = "rate(15 minutes)", payload = { mode = "LIFECYCLE_REPAIR" } }
    audio-start-repair  = { target = "audio-start", expression = "rate(15 minutes)", payload = { mode = "REPAIR_START" } }
    audio-result-repair = { target = "audio-result", expression = "rate(15 minutes)", payload = { mode = "REPAIR_RESULT" } }
    doc-start-repair    = { target = "doc-start", expression = "rate(15 minutes)", payload = { mode = "REPAIR_START" } }
    doc-result-repair   = { target = "doc-result", expression = "rate(15 minutes)", payload = { mode = "REPAIR_RESULT" } }
  }

  bucket_names = { for k, b in local.buckets : k => "${var.project}-${var.environment}-${k}-${var.allowed_account_id}" }

  # Role names are derived, not looked up, so bucket policies can reference roles that the
  # workloads stack creates later without a cross-stack dependency.
  role_names = { for k, f in local.functions : k => "${var.project}-${var.environment}-${k}" }
  role_arns  = { for k, n in local.role_names : k => "arn:aws:iam::${var.allowed_account_id}:role/${n}" }

  trail_name = "${var.project}-${var.environment}"
}
