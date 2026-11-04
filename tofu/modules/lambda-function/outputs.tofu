output "function_name" {
  value = aws_lambda_function.this.function_name
}

output "arn" {
  value = aws_lambda_function.this.arn
}

# The settings below are exposed so callers' tests can assert the function baseline.

output "package_type" {
  value = aws_lambda_function.this.package_type
}

output "image_uri" {
  value = aws_lambda_function.this.image_uri
}

output "in_vpc" {
  value = length(aws_lambda_function.this.vpc_config) > 0
}

output "reserved_concurrent_executions" {
  value = aws_lambda_function.this.reserved_concurrent_executions
}

output "provisioned_concurrent_executions" {
  value = one([for p in aws_lambda_provisioned_concurrency_config.this : p.provisioned_concurrent_executions])
}

output "environment_variables" {
  value = one(aws_lambda_function.this.environment).variables
}

output "handler_command" {
  value = one(aws_lambda_function.this.image_config).command
}
