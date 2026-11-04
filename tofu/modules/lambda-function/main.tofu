# One container-image Lambda outside the VPC (Data API, no NAT), with its own log group. The image is a shared
# repository; the handler is chosen by the image command, and scaling is per function.

resource "aws_cloudwatch_log_group" "this" {
  name              = "/aws/lambda/${var.function_name}"
  retention_in_days = var.log_retention_days
}

resource "aws_lambda_function" "this" {
  function_name = var.function_name
  role          = var.role_arn
  package_type  = "Image"
  image_uri     = "${var.image_uri}@${var.image_digest}"
  architectures = [var.architecture]
  timeout       = var.timeout_seconds
  memory_size   = var.memory_mb

  reserved_concurrent_executions = var.reserved_concurrency

  # Provisioned concurrency attaches to a published version, not to $LATEST.
  publish = var.provisioned_concurrency > 0

  image_config {
    command = var.handler_command
  }

  environment {
    variables = var.environment
  }

  logging_config {
    log_format = "JSON"
    log_group  = aws_cloudwatch_log_group.this.name
  }
}

resource "aws_lambda_provisioned_concurrency_config" "this" {
  count = var.provisioned_concurrency > 0 ? 1 : 0

  function_name                     = aws_lambda_function.this.function_name
  qualifier                         = aws_lambda_function.this.version
  provisioned_concurrent_executions = var.provisioned_concurrency
}
