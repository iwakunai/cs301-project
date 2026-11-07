# Queue triggers. Mappings exist only for deployed consumers and start disabled. Enable them only
# for slices whose handlers exist (backend/app/lambda_handlers: audit-q is consumed; auth-q is only acknowledged).

locals {
  # The deploy script loads the Transcribe profile after private settings. Keep its
  # audio controls in a separate input so they cannot replace the entire operator map.
  event_source_states = merge(var.event_source_state_overrides, var.transcribe_event_source_state_overrides)

  # Bounded batches. Heavy or order-sensitive consumers take fewer messages per invocation.
  batch_sizes = {
    ingestion      = 5
    ai-q           = 1
    doc-q          = 1
    doc-result-q   = 1
    audio-q        = 1
    audio-result-q = 1
    notify-q       = 5
  }

  # Per-queue cap on parallel invocations, taken from the consumer's scaling (null = no cap).
  queue_concurrency = { for q, c in module.manifest.work_queues : q => local.scaling[c.consumer].max_queue_concurrency }
}

resource "aws_lambda_event_source_mapping" "this" {
  for_each = { for q, c in module.manifest.work_queues : q => c if contains(keys(local.deployed), c.consumer) }

  event_source_arn                   = module.manifest.queue_arns[each.key]
  function_name                      = module.manifest.function_names[each.value.consumer]
  enabled                            = contains(["doc-q", "doc-result-q"], each.key) ? var.textract_processing_enabled : lookup(local.event_source_states, each.key, var.event_sources_enabled)
  batch_size                         = lookup(local.batch_sizes, each.key, 10)
  maximum_batching_window_in_seconds = 0

  # The handler returns failed delivery IDs only (backend/app/aws/messaging.py process_sqs_batch).
  function_response_types = ["ReportBatchItemFailures"]

  # Caps parallel invocations this queue may cause (per-function, from the manifest). Without it a backlog can
  # fan out to the account limit and overload Aurora Data API or the provider APIs.
  dynamic "scaling_config" {
    for_each = local.queue_concurrency[each.key] == null ? [] : [local.queue_concurrency[each.key]]

    content {
      maximum_concurrency = scaling_config.value
    }
  }

  lifecycle {
    precondition {
      condition     = local.queue_concurrency[each.key] == null || (local.queue_concurrency[each.key] >= 2 && local.queue_concurrency[each.key] <= 1000)
      error_message = "max_queue_concurrency must be null or between 2 and 1000 (SQS event source limit)."
    }
  }

  depends_on = [module.function, aws_iam_role_policy.this]
}

# Asynchronous capture invocations that fail after retries are kept, not dropped.
resource "aws_lambda_function_event_invoke_config" "capture" {
  count = contains(keys(local.deployed), "capture") ? 1 : 0

  function_name                = module.manifest.function_names["capture"]
  maximum_retry_attempts       = 2
  maximum_event_age_in_seconds = 3600

  destination_config {
    on_failure {
      destination = module.manifest.queue_arns["capture-failure"]
    }
  }

  depends_on = [module.function]
}
