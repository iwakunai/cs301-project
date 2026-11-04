output "queue_url" {
  value = aws_sqs_queue.this.url
}

output "dlq_url" {
  value = aws_sqs_queue.dlq.url
}

# The settings below are exposed so callers' tests can assert the queue baseline.

output "sse_enabled" {
  value = aws_sqs_queue.this.sqs_managed_sse_enabled && aws_sqs_queue.dlq.sqs_managed_sse_enabled
}

output "visibility_timeout_seconds" {
  value = aws_sqs_queue.this.visibility_timeout_seconds
}

output "redrive_policy" {
  value = aws_sqs_queue_redrive_policy.this.redrive_policy
}

output "redrive_allow_policy" {
  value = aws_sqs_queue_redrive_allow_policy.this.redrive_allow_policy
}
