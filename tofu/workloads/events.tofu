# Queue triggers. Mappings exist only for deployed consumers and start disabled: the current
# image refuses to start when AWS_LAMBDA_FUNCTION_NAME is set (backend/app/main.py), so nothing
# may consume messages until a real handler exists for that function.

locals {
  # Bounded batches. Heavy or order-sensitive consumers take fewer messages per invocation.
  batch_sizes = {
    ingestion      = 5
    ai-q           = 1
    doc-result-q   = 1
    audio-result-q = 5
    notify-q       = 5
  }
}

resource "aws_lambda_event_source_mapping" "this" {
  for_each = { for q, c in module.manifest.work_queues : q => c if contains(keys(local.deployed), c.consumer) }

  event_source_arn = module.manifest.queue_arns[each.key]
  function_name    = module.manifest.function_names[each.value.consumer]
  enabled          = var.event_sources_enabled
  batch_size       = lookup(local.batch_sizes, each.key, 10)

  # The handler returns failed delivery IDs only (backend/app/aws/messaging.py process_sqs_batch).
  function_response_types = ["ReportBatchItemFailures"]

  depends_on = [aws_lambda_function.this, aws_iam_role_policy.this]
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

  depends_on = [aws_lambda_function.this]
}
