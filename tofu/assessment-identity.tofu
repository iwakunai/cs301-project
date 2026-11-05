variable "assessment_rollout" {
  description = "disabled: no assessment pool; staged: provision identities with CRM access off; active: permit the two mapped assessment accounts."
  type        = string
  default     = "disabled"
  validation {
    condition     = contains(["disabled", "staged", "active"], var.assessment_rollout)
    error_message = "assessment_rollout must be disabled, staged or active."
  }
}

resource "aws_cognito_user_pool" "assessment" {
  count               = var.assessment_rollout == "disabled" ? 0 : 1
  name                = "${var.project}-${var.environment}-assessment"
  username_attributes = ["email"]
  mfa_configuration   = "OFF"
  deletion_protection = "ACTIVE"
  admin_create_user_config { allow_admin_create_user_only = true }
  password_policy {
    minimum_length                   = 12
    require_lowercase                = true
    require_uppercase                = true
    require_numbers                  = true
    require_symbols                  = true
    temporary_password_validity_days = 7
  }
  lifecycle { prevent_destroy = true }
}

resource "aws_cognito_user_pool_client" "assessment" {
  count                         = var.assessment_rollout == "disabled" ? 0 : 1
  name                          = "assessment-spa"
  user_pool_id                  = aws_cognito_user_pool.assessment[0].id
  generate_secret               = false
  explicit_auth_flows           = ["ALLOW_USER_SRP_AUTH", "ALLOW_REFRESH_TOKEN_AUTH"]
  enable_token_revocation       = true
  prevent_user_existence_errors = "ENABLED"
  access_token_validity         = 15
  id_token_validity             = 15
  refresh_token_validity        = 1
  token_validity_units {
    access_token  = "minutes"
    id_token      = "minutes"
    refresh_token = "hours"
  }
}

locals {
  assessment_env = var.assessment_rollout == "disabled" ? {} : {
    ASSESSMENT_USER_POOL_ID   = aws_cognito_user_pool.assessment[0].id
    ASSESSMENT_CLIENT_ID      = aws_cognito_user_pool_client.assessment[0].id
    ASSESSMENT_ACCESS_ENABLED = var.assessment_rollout == "active" ? "1" : "0"
  }
}

output "assessment_identity" {
  value = var.assessment_rollout == "disabled" ? null : {
    pool_id   = aws_cognito_user_pool.assessment[0].id
    pool_arn  = aws_cognito_user_pool.assessment[0].arn
    client_id = aws_cognito_user_pool_client.assessment[0].id
    active    = var.assessment_rollout == "active"
  }
}
