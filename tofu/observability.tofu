# Alerts only. A budget alert is not a spending cap, and an unconfirmed email subscription
# delivers nothing (docs/OPENTOFU.md, M13). Function log groups live in the workloads stack.

locals {
  alert_topic_arn = "arn:aws:sns:${local.region}:${var.allowed_account_id}:${var.project}-${var.environment}-alerts"
}

resource "aws_sns_topic" "alerts" {
  name = "${var.project}-${var.environment}-alerts"
}

resource "aws_sns_topic_subscription" "alerts_email" {
  topic_arn = local.alert_topic_arn
  protocol  = "email"
  endpoint  = var.alert_email
}

resource "aws_budgets_budget" "monthly" {
  name         = "${var.project}-${var.environment}-monthly"
  budget_type  = "COST"
  limit_amount = tostring(var.budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  dynamic "notification" {
    for_each = [
      { threshold = 50, type = "ACTUAL" },
      { threshold = 80, type = "ACTUAL" },
      { threshold = 100, type = "ACTUAL" },
      { threshold = 100, type = "FORECASTED" },
    ]

    content {
      comparison_operator        = "GREATER_THAN"
      threshold                  = notification.value.threshold
      threshold_type             = "PERCENTAGE"
      notification_type          = notification.value.type
      subscriber_email_addresses = [var.alert_email]
    }
  }
}

# Any message in a dead-letter or delivery-failure queue needs a human.
resource "aws_cloudwatch_metric_alarm" "queue_depth" {
  for_each = { for k, n in local.queue_names : k => n if startswith(k, "dlq-") || contains(keys(local.delivery_failure_queues), k) }

  alarm_name          = "${each.value}-not-empty"
  namespace           = "AWS/SQS"
  metric_name         = "ApproximateNumberOfMessagesVisible"
  dimensions          = { QueueName = each.value }
  statistic           = "Maximum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [local.alert_topic_arn]
}

output "alert_topic_arn" {
  value = local.alert_topic_arn
}
