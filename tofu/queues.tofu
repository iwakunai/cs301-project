# 29 physical queues: 13 work, 13 matching consumer DLQs, 3 delivery-failure queues.
# Keys are the diagram IDs. Redrive wiring uses separate resources and ARNs built from
# names, so there is no create-time cycle between a queue and its DLQ.

locals {
  queue_names = merge(
    { for k in keys(local.work_queues) : k => "${var.project}-${var.environment}-${k}" },
    { for k in keys(local.work_queues) : "dlq-${k}" => "${var.project}-${var.environment}-dlq-${k}" },
    { for k in keys(local.delivery_failure_queues) : k => "${var.project}-${var.environment}-${k}" },
  )

  queue_arns = { for k, n in local.queue_names : k => "arn:aws:sqs:${local.region}:${var.allowed_account_id}:${n}" }
}

resource "aws_sqs_queue" "this" {
  for_each = local.queue_names

  name                    = each.value
  sqs_managed_sse_enabled = true

  # Work queues cover six times the consumer timeout; DLQs keep messages for the maximum 14 days.
  visibility_timeout_seconds = contains(keys(local.work_queues), each.key) ? 6 * local.functions[local.work_queues[each.key].consumer].timeout_seconds : 30
  message_retention_seconds  = contains(keys(local.work_queues), each.key) ? 345600 : 1209600
}

resource "aws_sqs_queue_redrive_policy" "this" {
  for_each = local.work_queues

  queue_url = aws_sqs_queue.this[each.key].id
  redrive_policy = jsonencode({
    deadLetterTargetArn = local.queue_arns["dlq-${each.key}"]
    maxReceiveCount     = each.value.max_receive
  })
}

resource "aws_sqs_queue_redrive_allow_policy" "this" {
  for_each = local.work_queues

  queue_url = aws_sqs_queue.this["dlq-${each.key}"].id
  redrive_allow_policy = jsonencode({
    redrivePermission = "byQueue"
    sourceQueueArns   = [local.queue_arns[each.key]]
  })
}

output "queue_urls" {
  value = { for k, q in aws_sqs_queue.this : k => q.url }
}

output "queue_arns" {
  value = local.queue_arns
}
