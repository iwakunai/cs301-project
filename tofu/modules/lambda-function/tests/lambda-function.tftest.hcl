mock_provider "aws" {}

variables {
  function_name   = "example-dev-core"
  role_arn        = "arn:aws:iam::123456789012:role/example-dev-core"
  image_uri       = "123456789012.dkr.ecr.ap-southeast-1.amazonaws.com/example-dev"
  image_digest    = "sha256:0000000000000000000000000000000000000000000000000000000000000001"
  handler_command = ["app.lambda_handlers.core.handler"]
  timeout_seconds = 29
  memory_mb       = 1024
  environment     = { AWS_BUCKET_AUDIT_S3 = "example-dev-audit-s3-123456789012" }
}

run "digest_pinned_image_outside_the_vpc" {
  command = plan

  assert {
    condition     = output.package_type == "Image" && strcontains(output.image_uri, "@sha256:") && output.in_vpc == false
    error_message = "A digest-pinned container image that runs outside the VPC."
  }

  assert {
    condition     = output.handler_command == tolist(["app.lambda_handlers.core.handler"])
    error_message = "The image command selects the handler."
  }

  assert {
    condition     = output.reserved_concurrent_executions == null && output.provisioned_concurrent_executions == null
    error_message = "No reserved or provisioned concurrency unless asked for."
  }
}

run "a_tag_or_an_empty_digest_is_rejected" {
  command = plan

  variables {
    image_digest = "latest"
  }

  expect_failures = [var.image_digest]
}

run "scaling_is_per_function" {
  command = plan

  variables {
    reserved_concurrency    = 5
    provisioned_concurrency = 2
  }

  assert {
    condition     = output.reserved_concurrent_executions == 5 && output.provisioned_concurrent_executions == 2
    error_message = "Reserved and provisioned concurrency follow the inputs."
  }
}

run "limits_are_enforced" {
  command = plan

  variables {
    timeout_seconds = 901
  }

  expect_failures = [var.timeout_seconds]
}
