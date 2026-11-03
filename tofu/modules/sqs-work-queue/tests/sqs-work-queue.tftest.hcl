mock_provider "aws" {}

variables {
  name                       = "example-dev-ingestion"
  dlq_name                   = "example-dev-dlq-ingestion"
  queue_arn                  = "arn:aws:sqs:ap-southeast-1:123456789012:example-dev-ingestion"
  dlq_arn                    = "arn:aws:sqs:ap-southeast-1:123456789012:example-dev-dlq-ingestion"
  max_receive                = 5
  visibility_timeout_seconds = 360
}

run "queue_and_dlq_are_encrypted_and_wired_together" {
  command = plan

  assert {
    condition     = output.sse_enabled == true
    error_message = "Both queues use SQS-managed SSE."
  }

  assert {
    condition     = jsondecode(output.redrive_policy).deadLetterTargetArn == var.dlq_arn && jsondecode(output.redrive_policy).maxReceiveCount == 5
    error_message = "The work queue dead-letters to its own DLQ after max_receive deliveries."
  }

  assert {
    condition     = jsondecode(output.redrive_allow_policy).redrivePermission == "byQueue" && jsondecode(output.redrive_allow_policy).sourceQueueArns == [var.queue_arn]
    error_message = "Only the work queue may redrive into the DLQ."
  }

  assert {
    condition     = output.visibility_timeout_seconds == 360
    error_message = "Visibility timeout follows the input."
  }
}

run "visibility_timeout_is_capped_at_twelve_hours" {
  command = plan

  variables {
    visibility_timeout_seconds = 43201
  }

  expect_failures = [var.visibility_timeout_seconds]
}

run "max_receive_must_be_positive" {
  command = plan

  variables {
    max_receive = 0
  }

  expect_failures = [var.max_receive]
}
