# Single source of truth for the fixed one-environment allocation described in
# architecture/Fixed-Resource-Manifest.md. Both stacks (foundation and workloads) read it, so
# names, queue consumers, schedules and permissions cannot drift apart.
# Keys are the diagram IDs used in that document. Counts are asserted by tofu/tests.

locals {
  region = "ap-southeast-1"

  # Enablement slices follow docs/AWS-MIGRATION.md stages 5-6.
  slices = ["core-audit", "imports", "channels", "documents-audio", "ai", "reminders-kyc-notify"]
  # Additive selection alias; legacy documents-audio membership is preserved.
  slice_aliases = { transcribe = ["audio-start", "audio-result"], textract = ["doc-start", "doc-result"] }

  # sse = "kms" uses the shared bucket key; the SPA origin uses SSE-S3 so CloudFront OAC can read it.
  # browser_upload = true adds an exact-origin CORS rule for signed-URL uploads straight from the SPA.
  buckets = {
    spa        = { id = "B01", sse = "s3", versioned = false, object_lock = false, browser_upload = false }
    source-s3  = { id = "B02", sse = "kms", versioned = true, object_lock = false, browser_upload = false }
    raw        = { id = "B03", sse = "kms", versioned = true, object_lock = false, browser_upload = false }
    quarantine = { id = "B04", sse = "kms", versioned = true, object_lock = false, browser_upload = false }
    mime       = { id = "B05", sse = "kms", versioned = true, object_lock = false, browser_upload = false }
    audio      = { id = "B06", sse = "kms", versioned = true, object_lock = false, browser_upload = true }
    transcript = { id = "B07", sse = "kms", versioned = true, object_lock = false, browser_upload = false }
    evidence   = { id = "B08", sse = "kms", versioned = true, object_lock = false, browser_upload = true }
    trail-s3   = { id = "B09", sse = "kms", versioned = true, object_lock = false, browser_upload = false }
    audit-s3   = { id = "B10", sse = "kms", versioned = true, object_lock = true, browser_upload = false }
    artifacts  = { id = "B11", sse = "kms", versioned = true, object_lock = false, browser_upload = false }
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

  # Permission fields drive each function's least-privilege role (workloads stack):
  #   rds            Data API access to the CRM cluster (never the independent source side)
  #   buckets_read   bucket id => key pattern ("*" = whole bucket)
  #   buckets_write  bucket id => key pattern
  #   queues_send    queue ids the function may SendMessage to
  #   invokes        function ids it may invoke asynchronously (audit capture only)
  #   provider       managed-service capabilities; see local.provider_statements in the workloads stack
  # timeout_seconds bounds the queue visibility timeout (6x) and stays under the 900s Lambda cap.
  # PROPOSED rows (no code yet at commit 724f4b2): derived from the manifest text, to be confirmed
  # against handlers: the exact six publisher destinations, channel attachment writes (C11) and
  # Transcribe/Textract caller-credential S3 access. The imports rows (manifest, fetch, processor)
  # match their handlers on feat/imports-slice; workers capture in-process, so processor's capture invoke is unused (only Core invokes Capture).
  # The channels rows (email-adapter, wa-adapter) match their handlers on feat/channels-slice.
  function_defaults = {
    rds           = false
    buckets_read  = {}
    buckets_write = {}
    queues_send   = []
    invokes       = []
    provider      = []

    # Scaling, per function. provisioned_concurrency pre-warms environments (bills while idle).
    # max_queue_concurrency caps parallel invocations the function's queue may cause (2-1000), which
    # protects Aurora Data API and provider rate limits; null means no cap. Reserved concurrency depends
    # on the account quota, so it is an operator input (var.reserved_concurrency), not manifest data.
    provisioned_concurrency = 0
    max_queue_concurrency   = null
  }

  publisher_destinations = ["ingestion", "audio-q", "doc-q", "ai-q", "notify-q", "audit-q", "reminder-q", "kyc-q"]

  functions = {
    core = merge(local.function_defaults, {
      slice         = "core-audit", timeout_seconds = 29, memory_mb = 1024
      rds           = true
      buckets_read  = { evidence = "*", audio = "audio/*", audit-s3 = "*" }
      buckets_write = { evidence = "*", audio = "audio/*" }
      invokes       = ["capture"]
      provider      = ["cognito_admin"]
    })
    publisher = merge(local.function_defaults, {
      slice       = "core-audit", timeout_seconds = 60, memory_mb = 512
      rds         = true
      queues_send = local.publisher_destinations
    })
    capture = merge(local.function_defaults, {
      slice       = "core-audit", timeout_seconds = 60, memory_mb = 512
      rds         = true
      queues_send = ["capture-failure"]
    })
    audit-writer = merge(local.function_defaults, {
      slice         = "core-audit", timeout_seconds = 60, memory_mb = 512
      rds           = true
      buckets_read  = { audit-s3 = "*" }
      buckets_write = { audit-s3 = "*" }
    })
    auth-worker = merge(local.function_defaults, {
      slice        = "core-audit", timeout_seconds = 30, memory_mb = 256
      rds          = true
      buckets_read = { trail-s3 = "*" }
      invokes      = ["capture"]
    })
    manifest = merge(local.function_defaults, {
      slice        = "imports", timeout_seconds = 29, memory_mb = 256
      buckets_read = { source-s3 = "*" }
    })
    fetch = merge(local.function_defaults, {
      slice         = "imports", timeout_seconds = 120, memory_mb = 512
      rds           = true
      buckets_write = { raw = "*", quarantine = "*" }
      provider      = ["source_api_invoke"]
    })
    processor = merge(local.function_defaults, {
      slice        = "imports", timeout_seconds = 300, memory_mb = 1024
      rds          = true
      buckets_read = { raw = "*" }
      invokes      = ["capture"]
    })
    # Channels rows match their handlers on feat/channels-slice (D-CH1, D-CH5). email-adapter reads one
    # exact B05 raw/ version and writes formal attachments once to B08 originals/ or B06 audio/ (never
    # processing/). Both may invoke Capture as the diagram shows; Core uses that path for revisions, these adapters still capture in-process.
    email-adapter = merge(local.function_defaults, {
      slice = "channels", timeout_seconds = 60, memory_mb = 512
      rds   = true
      # Read on the written prefixes too: a retried conditional create verifies the existing object (HEAD).
      buckets_read  = { mime = "raw/*", evidence = "originals/*", audio = "audio/*" }
      buckets_write = { evidence = "originals/*", audio = "audio/*" }
      invokes       = ["capture"]
    })
    wa-adapter = merge(local.function_defaults, {
      slice    = "channels", timeout_seconds = 29, memory_mb = 512
      rds      = true
      invokes  = ["capture"]
      provider = ["channel_signing_secret"]
    })
    audio-start = merge(local.function_defaults, {
      slice                 = "documents-audio", timeout_seconds = 120, memory_mb = 1024
      rds                   = true
      buckets_read          = { audio = "*" }
      buckets_write         = { audio = "processing/*", transcript = "transcripts/*" }
      invokes               = ["capture"]
      provider              = ["transcribe_start", "transcribe_read"]
      max_queue_concurrency = 2
    })
    audio-result = merge(local.function_defaults, {
      slice                 = "documents-audio", timeout_seconds = 120, memory_mb = 512
      rds                   = true
      buckets_read          = { transcript = "transcripts/*" }
      invokes               = ["capture"]
      provider              = ["transcribe_read"]
      max_queue_concurrency = 2
    })
    doc-start = merge(local.function_defaults, {
      slice                 = "documents-audio", timeout_seconds = 60, memory_mb = 1024
      rds                   = true
      buckets_read          = { evidence = "*" }
      invokes               = ["capture"]
      provider              = ["textract_start"]
      max_queue_concurrency = 2
    })
    doc-result = merge(local.function_defaults, {
      slice                 = "documents-audio", timeout_seconds = 180, memory_mb = 1024
      rds                   = true
      invokes               = ["capture"]
      provider              = ["textract_read"]
      max_queue_concurrency = 2
    })
    ai-worker = merge(local.function_defaults, {
      slice    = "ai", timeout_seconds = 240, memory_mb = 1024
      rds      = true
      invokes  = ["capture"]
      provider = ["bedrock"]
      # At most two Bedrock drafts at once (each up to two calls): bounds the model quota and Aurora use.
      max_queue_concurrency = 2
    })
    reminder-due = merge(local.function_defaults, {
      slice = "reminders-kyc-notify", timeout_seconds = 60, memory_mb = 256
      rds   = true
    })
    reminder-worker = merge(local.function_defaults, {
      slice   = "reminders-kyc-notify", timeout_seconds = 60, memory_mb = 256
      rds     = true
      invokes = ["capture"]
    })
    due-sweep = merge(local.function_defaults, {
      slice   = "reminders-kyc-notify", timeout_seconds = 60, memory_mb = 256
      rds     = true
      invokes = ["capture"]
    })
    kyc-worker = merge(local.function_defaults, {
      slice   = "reminders-kyc-notify", timeout_seconds = 60, memory_mb = 256
      rds     = true
      invokes = ["capture"]
    })
    notify-worker = merge(local.function_defaults, {
      slice    = "reminders-kyc-notify", timeout_seconds = 60, memory_mb = 256
      rds      = true
      invokes  = ["capture"]
      provider = ["ses_send"]
    })
    feedback-worker = merge(local.function_defaults, {
      slice   = "reminders-kyc-notify", timeout_seconds = 60, memory_mb = 256
      rds     = true
      invokes = ["capture"]
    })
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

  bucket_names = { for k, b in local.buckets : k => "${var.project}-${var.environment}-${k}-${var.account_id}" }
  bucket_arns  = { for k, n in local.bucket_names : k => "arn:aws:s3:::${n}" }

  queue_names = merge(
    { for k in keys(local.work_queues) : k => "${var.project}-${var.environment}-${k}" },
    { for k in keys(local.work_queues) : "dlq-${k}" => "${var.project}-${var.environment}-dlq-${k}" },
    { for k in keys(local.delivery_failure_queues) : k => "${var.project}-${var.environment}-${k}" },
  )
  queue_arns = { for k, n in local.queue_names : k => "arn:aws:sqs:${local.region}:${var.account_id}:${n}" }

  # Role and function names are derived, not looked up, so bucket policies and other stacks can
  # reference them without a cross-stack dependency.
  function_names = { for k, f in local.functions : k => "${var.project}-${var.environment}-${k}" }
  role_arns      = { for k, n in local.function_names : k => "arn:aws:iam::${var.account_id}:role/${n}" }
  function_arns  = { for k, n in local.function_names : k => "arn:aws:lambda:${local.region}:${var.account_id}:function:${n}" }

  trail_name = "${var.project}-${var.environment}"
}

output "slices" { value = local.slices }
output "slice_members" {
  value = merge({ for s in local.slices : s => sort([for fn, f in local.functions : fn if f.slice == s]) }, local.slice_aliases)
}
output "buckets" { value = local.buckets }
output "work_queues" { value = local.work_queues }
output "delivery_failure_queues" { value = local.delivery_failure_queues }
output "functions" { value = local.functions }
output "schedules" { value = local.schedules }
output "bucket_names" { value = local.bucket_names }
output "bucket_arns" { value = local.bucket_arns }
output "queue_names" { value = local.queue_names }
output "queue_arns" { value = local.queue_arns }
output "function_names" { value = local.function_names }
output "role_arns" { value = local.role_arns }
output "function_arns" { value = local.function_arns }
output "trail_name" { value = local.trail_name }
