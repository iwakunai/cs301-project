# 29 physical queues: 13 work + 13 matching consumer DLQs (modules/sqs-work-queue) and 3 delivery-failure
# queues. Keys are the diagram IDs. Redrive wiring uses ARNs built from names, so there is no create-time
# cycle between a queue and its DLQ.

module "work_queue" {
  source   = "./modules/sqs-work-queue"
  for_each = local.work_queues

  name      = local.queue_names[each.key]
  dlq_name  = local.queue_names["dlq-${each.key}"]
  queue_arn = local.queue_arns[each.key]
  dlq_arn   = local.queue_arns["dlq-${each.key}"]

  max_receive = each.value.max_receive

  # Work queues cover six times the consumer timeout; DLQs keep messages for the maximum 14 days.
  visibility_timeout_seconds = 6 * local.functions[each.value.consumer].timeout_seconds
}

resource "aws_sqs_queue" "failure" {
  for_each = local.delivery_failure_queues

  name                       = local.queue_names[each.key]
  sqs_managed_sse_enabled    = true
  visibility_timeout_seconds = 30
  message_retention_seconds  = 1209600
}

locals {
  queue_urls = merge(
    { for k, q in module.work_queue : k => q.queue_url },
    { for k, q in module.work_queue : "dlq-${k}" => q.dlq_url },
    { for k, q in aws_sqs_queue.failure : k => q.url },
  )
}

output "queue_urls" {
  value = local.queue_urls
}

output "queue_arns" {
  value = local.queue_arns
}
