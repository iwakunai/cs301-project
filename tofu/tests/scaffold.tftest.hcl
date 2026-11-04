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

run "tags_and_region" {
  command = plan

  assert {
    condition     = alltrue([for k in ["Project", "Environment", "Owner", "ManagedBy", "g4t1"] : contains(keys(local.tags), k)])
    error_message = "local.tags must carry Project, Environment, Owner, ManagedBy and g4t1."
  }

  assert {
    condition     = local.tags["ManagedBy"] == "opentofu"
    error_message = "ManagedBy must be opentofu."
  }

  assert {
    condition     = local.tags["g4t1"] == var.project
    error_message = "The g4t1 tag carries the project name."
  }

  assert {
    condition     = local.region == "ap-southeast-1"
    error_message = "The project requires the Singapore region."
  }
}

run "rejects_malformed_account_id" {
  command = plan

  variables {
    allowed_account_id = "not-an-account"
  }

  expect_failures = [var.allowed_account_id]
}
