# Cognito supplies sign-in, TOTP and tokens only. Authorization stays in the CRM database:
# a verified token subject is resolved to the current active staff row on every request.
# No users are created here (docs/OPENTOFU.md, M9); credentials must never enter state.

locals {
  hostnames = {
    spa = var.domain_name
    api = "api.${var.domain_name}"
  }

  callback_urls = concat(["https://${local.hostnames.spa}/auth/callback"], var.local_dev_callback_urls)
  logout_urls   = concat(["https://${local.hostnames.spa}/"], [for u in var.local_dev_callback_urls : replace(u, "/auth/callback", "/")])
}

resource "aws_cognito_user_pool" "this" {
  name                = "${var.project}-${var.environment}"
  mfa_configuration   = "ON"
  username_attributes = ["email"]
  deletion_protection = var.cognito_deletion_protection ? "ACTIVE" : "INACTIVE"

  software_token_mfa_configuration {
    enabled = true
  }

  admin_create_user_config {
    allow_admin_create_user_only = true
  }

  password_policy {
    minimum_length                   = 12
    require_lowercase                = true
    require_uppercase                = true
    require_numbers                  = true
    require_symbols                  = true
    temporary_password_validity_days = 1
  }

  # Deliberately no sms_configuration: TOTP is the only second factor.
}

resource "aws_cognito_user_pool_client" "spa" {
  name         = "spa"
  user_pool_id = aws_cognito_user_pool.this.id

  generate_secret                      = false
  allowed_oauth_flows_user_pool_client = true
  allowed_oauth_flows                  = ["code"]
  allowed_oauth_scopes                 = ["openid", "email", "profile", "aws.cognito.signin.user.admin"]
  supported_identity_providers         = ["COGNITO"]
  callback_urls                        = local.callback_urls
  logout_urls                          = local.logout_urls

  explicit_auth_flows           = ["ALLOW_USER_SRP_AUTH", "ALLOW_REFRESH_TOKEN_AUTH"]
  enable_token_revocation       = true
  prevent_user_existence_errors = "ENABLED"

  # Matches the local contract: 15 idle minutes, 1 hour overall.
  access_token_validity  = 15
  id_token_validity      = 15
  refresh_token_validity = 1

  token_validity_units {
    access_token  = "minutes"
    id_token      = "minutes"
    refresh_token = "hours"
  }
}

resource "aws_cognito_user_pool_domain" "this" {
  domain       = "${var.project}-${var.environment}-${var.allowed_account_id}"
  user_pool_id = aws_cognito_user_pool.this.id
}

output "cognito_user_pool_id" {
  value = aws_cognito_user_pool.this.id
}

output "cognito_client_id" {
  value = aws_cognito_user_pool_client.spa.id
}
