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

run "twenty_nine_queues_all_encrypted" {
  command = plan

  assert {
    condition     = length(local.queue_urls) == 29 && 2 * length(module.work_queue) + length(aws_sqs_queue.failure) == 29
    error_message = "13 work + 13 consumer DLQ + 3 delivery-failure queues."
  }

  assert {
    condition     = alltrue([for q in module.work_queue : q.sse_enabled]) && alltrue([for q in aws_sqs_queue.failure : q.sqs_managed_sse_enabled == true])
    error_message = "Every queue uses SQS-managed SSE."
  }
}

run "every_work_queue_redrives_to_its_own_dlq" {
  command = plan

  assert {
    condition     = length([for q in module.work_queue : q.redrive_policy]) == 13
    error_message = "Each of the 13 work queues has a redrive policy."
  }

  assert {
    condition = alltrue([for k, r in module.work_queue :
      jsondecode(r.redrive_policy).deadLetterTargetArn == "arn:aws:sqs:ap-southeast-1:123456789012:g4t1-crm-prod-dlq-${k}"
    ])
    error_message = "Each work queue must dead-letter to its matching dlq-* queue."
  }

  assert {
    condition = alltrue([for k, r in module.work_queue :
      jsondecode(r.redrive_policy).maxReceiveCount == local.work_queues[k].max_receive
    ])
    error_message = "maxReceiveCount comes from the manifest."
  }

  assert {
    condition     = length([for q in module.work_queue : q.redrive_allow_policy]) == 13
    error_message = "Each DLQ restricts which queues may redrive into it."
  }

  assert {
    condition = alltrue([for k, a in module.work_queue :
      jsondecode(a.redrive_allow_policy).redrivePermission == "byQueue"
    ])
    error_message = "DLQ redrive permission must be byQueue."
  }
}

run "visibility_timeout_covers_consumer_timeout" {
  command = plan

  assert {
    condition = alltrue([for k, q in local.work_queues :
      module.work_queue[k].visibility_timeout_seconds >= 6 * local.functions[q.consumer].timeout_seconds
    ])
    error_message = "Visibility timeout must be at least six times the consumer function timeout."
  }

  assert {
    condition     = alltrue([for k, q in local.work_queues : module.work_queue[k].visibility_timeout_seconds <= 43200])
    error_message = "SQS visibility timeout is capped at 12 hours."
  }
}
