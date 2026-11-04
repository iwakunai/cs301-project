mock_provider "aws" {
  mock_resource "aws_kms_key" {
    defaults = {
      arn = "arn:aws:kms:ap-southeast-1:123456789012:key/00000000-0000-0000-0000-000000000000"
    }
  }
}

mock_provider "aws" {
  alias = "us_east_1"
}

variables {
  environment        = "prod"
  owner              = "team-g4-t1"
  allowed_account_id = "123456789012"
  domain_name        = "crm.example.test"
  hosted_zone_name   = "example.test"
  alert_email        = "alerts@example.test"
}

run "ecr_repository_is_immutable_and_scanned" {
  command = plan

  assert {
    condition     = aws_ecr_repository.this.image_tag_mutability == "IMMUTABLE"
    error_message = "Image tags are immutable so a digest always maps to one build."
  }

  assert {
    condition     = aws_ecr_repository.this.image_scanning_configuration[0].scan_on_push == true
    error_message = "Scan images on push."
  }

  assert {
    condition     = aws_ecr_repository.this.force_delete == false
    error_message = "Teardown must not silently delete images."
  }

  assert {
    condition     = aws_ecr_lifecycle_policy.this.repository == aws_ecr_repository.this.name
    error_message = "A lifecycle policy bounds stored images."
  }
}

run "textract_completion_topic_feeds_the_document_result_queue" {
  command = plan

  assert {
    condition     = startswith(aws_sns_topic.textract.name, "AmazonTextract")
    error_message = "Textract completion topics must be named with the AmazonTextract prefix."
  }

  assert {
    condition     = aws_sns_topic_subscription.textract_to_queue.protocol == "sqs" && aws_sns_topic_subscription.textract_to_queue.endpoint == local.queue_arns["doc-result-q"]
    error_message = "The topic delivers to the Document COMPLETION queue."
  }

  assert {
    condition     = jsondecode(aws_iam_role.textract_publish.assume_role_policy).Statement[0].Principal.Service == "textract.amazonaws.com"
    error_message = "Only Textract may assume the SNS publish role."
  }

  assert {
    condition = anytrue([for s in jsondecode(aws_sqs_queue_policy.this["doc-result-q"].policy).Statement :
      s.Principal.Service == "sns.amazonaws.com" && s.Condition.ArnEquals["aws:SourceArn"] == local.textract_topic_arn
    ])
    error_message = "Only the Textract topic may send to the document result queue."
  }
}

run "eventbridge_rules_route_provider_events_with_dead_letters" {
  command = plan

  assert {
    condition     = length(aws_cloudwatch_event_rule.this) == 2
    error_message = "Transcribe completion and SES feedback rules on the default bus."
  }

  assert {
    condition     = aws_cloudwatch_event_target.this["transcribe-completion"].arn == local.queue_arns["audio-result-q"]
    error_message = "Transcribe completions go to the transcript COMPLETION queue."
  }

  assert {
    condition     = aws_cloudwatch_event_target.this["ses-feedback"].arn == local.queue_arns["feedback-q"]
    error_message = "SES feedback goes to the feedback queue."
  }

  assert {
    condition     = alltrue([for t in aws_cloudwatch_event_target.this : t.dead_letter_config[0].arn == local.queue_arns["target-failure"]])
    error_message = "Every rule target dead-letters to the target-failure queue."
  }

  assert {
    condition     = contains(jsondecode(aws_cloudwatch_event_rule.this["transcribe-completion"].event_pattern).source, "aws.transcribe")
    error_message = "The completion rule matches Transcribe events."
  }
}

run "cloudtrail_writes_to_its_own_bucket" {
  command = plan

  assert {
    condition     = aws_cloudtrail.this[0].s3_bucket_name == local.bucket_names["trail-s3"]
    error_message = "The trail writes to the dedicated CloudTrail bucket."
  }

  assert {
    condition     = aws_cloudtrail.this[0].enable_log_file_validation == true
    error_message = "Log file validation is on."
  }
}

run "cloudtrail_can_be_skipped_when_an_org_trail_exists" {
  command = plan

  variables {
    create_cloudtrail = false
  }

  assert {
    condition     = length(aws_cloudtrail.this) == 0
    error_message = "create_cloudtrail=false creates no trail."
  }
}

run "budget_alerts_at_half_eighty_and_full" {
  command = plan

  assert {
    condition     = aws_budgets_budget.monthly.limit_amount == "400" && aws_budgets_budget.monthly.limit_unit == "USD"
    error_message = "The budget is USD 400."
  }

  assert {
    condition     = alltrue([for t in [50, 80, 100] : contains([for n in aws_budgets_budget.monthly.notification : n.threshold], t)])
    error_message = "Notifications fire at 50, 80 and 100 percent."
  }

  assert {
    condition     = alltrue([for n in aws_budgets_budget.monthly.notification : contains(n.subscriber_email_addresses, "alerts@example.test")])
    error_message = "Budget alerts go to alert_email."
  }
}

run "every_dead_letter_and_failure_queue_has_a_depth_alarm" {
  command = plan

  assert {
    condition = alltrue([for k in concat([for q in keys(local.work_queues) : "dlq-${q}"], keys(local.delivery_failure_queues)) :
    contains(keys(aws_cloudwatch_metric_alarm.queue_depth), k)])
    error_message = "A depth alarm exists for each DLQ and each delivery-failure queue."
  }

  assert {
    condition     = alltrue([for a in aws_cloudwatch_metric_alarm.queue_depth : a.threshold == 1 && a.metric_name == "ApproximateNumberOfMessagesVisible"])
    error_message = "Any message in a DLQ raises an alarm."
  }
}
