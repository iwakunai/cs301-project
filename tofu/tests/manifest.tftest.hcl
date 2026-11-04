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

run "manifest_counts" {
  command = plan

  assert {
    condition     = length(local.buckets) == 11
    error_message = "Fixed manifest allocates exactly 11 buckets."
  }

  assert {
    condition     = length(local.work_queues) == 13
    error_message = "Fixed manifest allocates exactly 13 work queues."
  }

  assert {
    condition     = length(local.delivery_failure_queues) == 3
    error_message = "Fixed manifest allocates exactly 3 delivery-failure queues."
  }

  assert {
    condition     = length(local.functions) == 21
    error_message = "Fixed manifest allocates exactly 21 Lambda deployments."
  }

  assert {
    condition     = length(local.schedules) == 10
    error_message = "Fixed manifest allocates exactly 10 schedules."
  }
}

run "manifest_cross_references" {
  command = plan

  assert {
    condition     = alltrue([for s in local.schedules : contains(keys(local.functions), s.target)])
    error_message = "Every schedule target must be a declared function."
  }

  assert {
    condition     = alltrue([for q in local.work_queues : contains(keys(local.functions), q.consumer)])
    error_message = "Every work queue consumer must be a declared function."
  }

  assert {
    condition     = length(distinct([for q in local.work_queues : q.consumer])) == 13
    error_message = "Each work queue has its own consumer function."
  }

  assert {
    condition     = alltrue([for f in local.functions : contains(local.slices, f.slice)])
    error_message = "Every function belongs to a declared enablement slice."
  }
}
