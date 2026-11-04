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

run "backend_env_covers_every_function_without_credentials" {
  command = plan

  assert {
    condition     = toset(keys(local.backend_env)) == toset(keys(local.functions))
    error_message = "Every function has an environment map."
  }

  assert {
    condition = alltrue([for fn, env in local.backend_env :
      alltrue([for k in ["AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"] : !contains(keys(env), k)])
    ])
    error_message = "Static credentials never appear in function environments."
  }

  assert {
    condition = alltrue([for fn, env in local.backend_env :
      alltrue([for k in ["AWS_REGION", "AWS_DEFAULT_REGION"] : !contains(keys(env), k)])
    ])
    error_message = "AWS_REGION and AWS_DEFAULT_REGION are reserved by Lambda and must not be set."
  }

  assert {
    condition     = alltrue([for fn, env in local.backend_env : env["APP_ENV"] != "local" && env["AWS_ADAPTERS_ENABLED"] == "1"])
    error_message = "Cloud functions never run as APP_ENV=local and always opt in to live adapters."
  }
}

run "core_receives_the_documented_infrastructure_outputs" {
  command = plan

  assert {
    condition = alltrue([for k in [
      "AURORA_CLUSTER_ARN", "AURORA_SECRET_ARN", "AURORA_DATABASE",
      "COGNITO_USER_POOL_ID", "COGNITO_CLIENT_ID",
      "AWS_PRIVATE_BUCKET", "AWS_PRIVATE_PREFIX", "AWS_PRIVATE_KMS_KEY_ARN",
    ] : contains(keys(local.backend_env["core"]), k)])
    error_message = "Core needs every variable listed in backend/.env.example as an infrastructure output."
  }

  assert {
    condition     = local.backend_env["core"]["AUTH_ALLOWED_ORIGINS"] == "https://crm.example.test" && local.backend_env["core"]["STAFF_APP_ORIGIN"] == "https://crm.example.test"
    error_message = "Only the deployed SPA origin is allowed; no localhost origins in the cloud."
  }
}

run "source_functions_get_no_crm_database_access" {
  command = plan

  assert {
    condition     = alltrue([for fn in ["manifest"] : !contains(keys(local.backend_env[fn]), "AURORA_CLUSTER_ARN")])
    error_message = "The independent manifest function never receives CRM database configuration."
  }
}

run "core_audit_workers_receive_database_configuration" {
  command = plan

  assert {
    condition = alltrue([for fn in ["publisher", "capture", "audit-writer", "auth-worker"] :
      alltrue([for k in ["AURORA_CLUSTER_ARN", "AURORA_SECRET_ARN", "AURORA_DATABASE"] : contains(keys(local.backend_env[fn]), k)])
    ])
    error_message = "The core-audit workers read CRM SQL through the Data API (backend/app/runtime.py requires AURORA_*)."
  }

  assert {
    condition     = alltrue([for fn in ["publisher", "capture", "audit-writer", "auth-worker"] : !contains(keys(local.backend_env[fn]), "COGNITO_CLIENT_ID")])
    error_message = "Only Core verifies staff tokens."
  }
}
