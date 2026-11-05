# Release image repository and the completion paths for managed providers.
# Transcribe and SES publish to the default event bus; Textract publishes to SNS. Each path
# lands in a work queue (or a delivery-failure queue). Payloads are job identifiers only.

locals {
  textract_topic_name = "AmazonTextract-${var.project}-${var.environment}"
  textract_topic_arn  = "arn:aws:sns:${local.region}:${var.allowed_account_id}:${local.textract_topic_name}"

  event_rules = {
    transcribe-completion = {
      queue = "audio-result-q"
      pattern = {
        source        = ["aws.transcribe"]
        "detail-type" = ["Transcribe Job State Change"]
        detail        = { TranscriptionJobStatus = ["COMPLETED", "FAILED"], TranscriptionJobName = [{ prefix = "crm-" }] }
      }
    }
    ses-feedback = {
      queue = "feedback-q"
      pattern = {
        source        = ["aws.ses"]
        "detail-type" = [{ prefix = "Email" }]
      }
    }
  }

  event_rule_arns = { for k, r in local.event_rules : k => "arn:aws:events:${local.region}:${var.allowed_account_id}:rule/${var.project}-${var.environment}-${k}" }

  # Queues that managed services write to, and who may do so.
  queue_sender_statements = merge(var.inbound_email_enabled ? {
    mime-q = [{
      Sid       = "RawMimeNotificationOnly"
      Effect    = "Allow"
      Principal = { Service = "s3.amazonaws.com" }
      Action    = "sqs:SendMessage"
      Resource  = local.queue_arns["mime-q"]
      Condition = {
        ArnEquals    = { "aws:SourceArn" = local.bucket_arns["mime"] }
        StringEquals = { "aws:SourceAccount" = var.allowed_account_id }
      }
    }]
    } : {}, {
    doc-result-q = [{
      Sid       = "TextractTopicOnly"
      Effect    = "Allow"
      Principal = { Service = "sns.amazonaws.com" }
      Action    = "sqs:SendMessage"
      Resource  = local.queue_arns["doc-result-q"]
      Condition = { ArnEquals = { "aws:SourceArn" = local.textract_topic_arn } }
    }]
    audio-result-q = [{
      Sid       = "TranscribeRuleOnly"
      Effect    = "Allow"
      Principal = { Service = "events.amazonaws.com" }
      Action    = "sqs:SendMessage"
      Resource  = local.queue_arns["audio-result-q"]
      Condition = { ArnEquals = { "aws:SourceArn" = local.event_rule_arns["transcribe-completion"] } }
    }]
    feedback-q = [{
      Sid       = "SesFeedbackRuleOnly"
      Effect    = "Allow"
      Principal = { Service = "events.amazonaws.com" }
      Action    = "sqs:SendMessage"
      Resource  = local.queue_arns["feedback-q"]
      Condition = { ArnEquals = { "aws:SourceArn" = local.event_rule_arns["ses-feedback"] } }
    }]
    target-failure = [{
      Sid       = "EventRulesDeadLetter"
      Effect    = "Allow"
      Principal = { Service = "events.amazonaws.com" }
      Action    = "sqs:SendMessage"
      Resource  = local.queue_arns["target-failure"]
      Condition = { ArnEquals = { "aws:SourceArn" = values(local.event_rule_arns) } }
    }]
  })
}

resource "aws_ecr_repository" "this" {
  name                 = "${var.project}-${var.environment}"
  image_tag_mutability = "IMMUTABLE"
  force_delete         = false

  image_scanning_configuration {
    scan_on_push = true
  }

  encryption_configuration {
    encryption_type = "AES256"
  }
}

resource "aws_ecr_lifecycle_policy" "this" {
  repository = aws_ecr_repository.this.name

  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Keep the 30 most recent images"
      selection    = { tagStatus = "any", countType = "imageCountMoreThan", countNumber = 30 }
      action       = { type = "expire" }
    }]
  })
}

resource "aws_sqs_queue_policy" "this" {
  for_each = local.queue_sender_statements

  queue_url = local.queue_urls[each.key]
  policy    = jsonencode({ Version = "2012-10-17", Statement = each.value })
}

resource "aws_sns_topic" "textract" {
  name = local.textract_topic_name
}

resource "aws_sns_topic_subscription" "textract_to_queue" {
  topic_arn            = local.textract_topic_arn
  protocol             = "sqs"
  endpoint             = local.queue_arns["doc-result-q"]
  raw_message_delivery = true
}

# Role Textract assumes to publish job-completion messages. doc-start needs iam:PassRole on it.
resource "aws_iam_role" "textract_publish" {
  name = "${var.project}-${var.environment}-textract-sns"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "textract.amazonaws.com" }
      Action    = "sts:AssumeRole"
      Condition = { StringEquals = { "aws:SourceAccount" = var.allowed_account_id } }
    }]
  })
}

resource "aws_iam_role_policy" "textract_publish" {
  name = "publish-completion"
  role = aws_iam_role.textract_publish.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "sns:Publish"
      Resource = local.textract_topic_arn
    }]
  })
}

resource "aws_cloudwatch_event_rule" "this" {
  for_each = local.event_rules

  name          = "${var.project}-${var.environment}-${each.key}"
  event_pattern = jsonencode(each.value.pattern)
}

resource "aws_cloudwatch_event_target" "this" {
  for_each = local.event_rules

  rule      = aws_cloudwatch_event_rule.this[each.key].name
  target_id = each.value.queue
  arn       = local.queue_arns[each.value.queue]

  dead_letter_config {
    arn = local.queue_arns["target-failure"]
  }

  retry_policy {
    maximum_retry_attempts       = 5
    maximum_event_age_in_seconds = 3600
  }
}

# Management events only, to the dedicated bucket. Skip if an organization trail already exists.
resource "aws_cloudtrail" "this" {
  count = var.create_cloudtrail ? 1 : 0

  name                       = local.trail_name
  s3_bucket_name             = local.bucket_names["trail-s3"]
  kms_key_id                 = aws_kms_key.buckets.arn
  enable_log_file_validation = true
  is_multi_region_trail      = false

  depends_on = [module.bucket["trail-s3"]]
}

output "ecr_repository_url" {
  value = aws_ecr_repository.this.repository_url
}

output "textract_topic_arn" {
  value = local.textract_topic_arn
}

output "textract_publish_role_arn" {
  value = aws_iam_role.textract_publish.arn
}
