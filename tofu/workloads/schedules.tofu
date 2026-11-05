# Ten scheduled responsibilities. Payloads are fixed in the manifest: the HTTP entry never
# selects a privileged mode from a request body. All schedules are DISABLED unless
# schedules_enabled is set (schedule_state_overrides wins per schedule), and only targets that are
# deployed get a schedule.

locals {
  scheduled = { for k, s in module.manifest.schedules : k => s if contains(keys(local.deployed), s.target) }
}

resource "aws_iam_role" "scheduler" {
  count = length(local.scheduled) == 0 ? 0 : 1

  name = "${var.project}-${var.environment}-scheduler"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "scheduler.amazonaws.com" }
      Action    = "sts:AssumeRole"
      Condition = { StringEquals = { "aws:SourceAccount" = var.allowed_account_id } }
    }]
  })
}

resource "aws_iam_role_policy" "scheduler" {
  count = length(local.scheduled) == 0 ? 0 : 1

  name = "invoke-targets"
  role = aws_iam_role.scheduler[0].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["lambda:InvokeFunction"]
        Resource = [for t in distinct([for s in local.scheduled : s.target]) : module.manifest.function_arns[t]]
      },
      {
        Effect   = "Allow"
        Action   = ["sqs:SendMessage"]
        Resource = [module.manifest.queue_arns["schedule-failure"]]
      },
    ]
  })
}

resource "aws_scheduler_schedule" "this" {
  for_each = local.scheduled

  name                         = "${var.project}-${var.environment}-${each.key}"
  state                        = (contains(["doc-start-repair", "doc-result-repair"], each.key) ? var.textract_processing_enabled : lookup(var.schedule_state_overrides, each.key, var.schedules_enabled)) ? "ENABLED" : "DISABLED"
  schedule_expression          = each.value.expression
  schedule_expression_timezone = "Asia/Singapore"

  flexible_time_window {
    mode = "OFF"
  }

  target {
    arn      = module.manifest.function_arns[each.value.target]
    role_arn = "arn:aws:iam::${var.allowed_account_id}:role/${var.project}-${var.environment}-scheduler"
    input    = jsonencode(each.value.payload)

    retry_policy {
      maximum_retry_attempts       = 2
      maximum_event_age_in_seconds = 3600
    }

    dead_letter_config {
      arn = module.manifest.queue_arns["schedule-failure"]
    }
  }

  depends_on = [module.function, aws_iam_role_policy.scheduler]
}
