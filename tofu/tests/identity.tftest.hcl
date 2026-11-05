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

run "cognito_requires_totp_and_admin_created_users" {
  command = plan

  assert {
    condition     = aws_cognito_user_pool.this.mfa_configuration == "ON"
    error_message = "MFA must be required for every staff member."
  }

  assert {
    condition     = aws_cognito_user_pool.this.software_token_mfa_configuration[0].enabled == true
    error_message = "TOTP authenticator apps must be enabled."
  }

  assert {
    condition     = length(aws_cognito_user_pool.this.sms_configuration) == 0
    error_message = "SMS MFA is not part of the design."
  }

  assert {
    condition     = aws_cognito_user_pool.this.admin_create_user_config[0].allow_admin_create_user_only == true
    error_message = "No self sign-up: staff are created by administrators."
  }

  assert {
    condition     = aws_cognito_user_pool.this.deletion_protection == "ACTIVE"
    error_message = "Deletion protection defaults on."
  }
}

run "app_client_is_pkce_public_client" {
  command = plan

  assert {
    condition     = toset(aws_cognito_user_pool_client.spa.explicit_auth_flows) == toset(["ALLOW_USER_SRP_AUTH", "ALLOW_REFRESH_TOKEN_AUTH"])
    error_message = "Custom sign-in uses SRP and refresh; no admin/password-only/custom Lambda auth flows."
  }

  assert {
    condition     = contains(aws_cognito_user_pool_client.spa.allowed_oauth_scopes, "aws.cognito.signin.user.admin")
    error_message = "Own-account password and TOTP operations require the self-service scope."
  }

  assert {
    condition     = aws_cognito_user_pool_client.spa.generate_secret == false
    error_message = "The browser client cannot hold a secret."
  }

  assert {
    condition     = toset(aws_cognito_user_pool_client.spa.allowed_oauth_flows) == toset(["code"])
    error_message = "Authorization-code flow only; no implicit flow."
  }

  assert {
    condition     = alltrue([for u in aws_cognito_user_pool_client.spa.callback_urls : startswith(u, "https://")])
    error_message = "Callback URLs are HTTPS only unless localhost URLs are explicitly supplied."
  }

  assert {
    condition     = aws_cognito_user_pool_client.spa.enable_token_revocation == true
    error_message = "Token revocation must be enabled."
  }

  assert {
    condition     = aws_cognito_user_pool_client.spa.prevent_user_existence_errors == "ENABLED"
    error_message = "Avoid user-enumeration signals."
  }
}

run "localhost_callback_is_explicit" {
  command = plan

  variables {
    local_dev_callback_urls = ["http://localhost:3000/auth/callback"]
  }

  assert {
    condition     = contains(aws_cognito_user_pool_client.spa.callback_urls, "http://localhost:3000/auth/callback")
    error_message = "A supplied localhost callback is allowed."
  }
}

run "non_localhost_http_callback_is_rejected" {
  command = plan

  variables {
    local_dev_callback_urls = ["http://evil.example.test/cb"]
  }

  expect_failures = [var.local_dev_callback_urls]
}

run "two_certificates_one_per_region" {
  command = plan

  assert {
    condition     = aws_acm_certificate.cloudfront.domain_name == "crm.example.test"
    error_message = "The CloudFront certificate covers the SPA host."
  }

  assert {
    condition     = aws_acm_certificate.api.domain_name == "api.crm.example.test"
    error_message = "The regional certificate covers the API host."
  }

  assert {
    condition     = aws_acm_certificate.cloudfront.validation_method == "DNS" && aws_acm_certificate.api.validation_method == "DNS"
    error_message = "Certificates validate through Route 53 DNS."
  }
}

run "ses_identity_is_external_and_only_its_arn_is_exported" {
  command = plan

  assert {
    condition     = output.ses_identity_arn == "arn:aws:ses:ap-southeast-1:123456789012:identity/crm.example.test"
    error_message = "The SES domain identity is owned outside OpenTofu; only its ARN is derived."
  }

  assert {
    condition     = aws_sesv2_configuration_set.this.delivery_options[0].tls_policy == "REQUIRE"
    error_message = "Outbound mail requires TLS."
  }
}

# The account's existing hosted zone must survive a teardown, so the stack may only look it up.
run "existing_zone_is_looked_up_and_never_created" {
  command = plan

  assert {
    condition     = data.aws_route53_zone.existing.name == "example.test" && data.aws_route53_zone.existing.private_zone == false
    error_message = "The lookup targets the named public zone; the stack defines no zone resource."
  }

  assert {
    condition     = alltrue([for r in aws_route53_record.cert_validation : r.zone_id == data.aws_route53_zone.existing.zone_id])
    error_message = "Certificate validation records go into the existing zone."
  }

  assert {
    condition     = output.zone_id == data.aws_route53_zone.existing.zone_id
    error_message = "The zone ID output (read by the workloads stack) is the existing zone's ID."
  }
}

run "domain_outside_the_existing_zone_is_rejected" {
  command = plan

  variables {
    domain_name = "crm.elsewhere.test"
  }

  expect_failures = [var.hosted_zone_name]
}

run "empty_zone_name_is_rejected" {
  command = plan

  variables {
    hosted_zone_name = ""
  }

  expect_failures = [var.hosted_zone_name]
}


run "assessment_pool_is_isolated_and_staged_by_explicit_choice" {
  command = plan
  variables { assessment_rollout = "staged" }
  assert {
    condition = (aws_cognito_user_pool.this.mfa_configuration == "ON"
      && aws_cognito_user_pool.assessment[0].mfa_configuration == "OFF"
      && aws_cognito_user_pool.assessment[0].deletion_protection == "ACTIVE"
      && aws_cognito_user_pool.assessment[0].admin_create_user_config[0].allow_admin_create_user_only
    && !aws_cognito_user_pool_client.assessment[0].generate_secret)
    error_message = "The two-account assessment pool must not weaken staff MFA or allow public registration."
  }
  assert {
    condition     = local.assessment_env.ASSESSMENT_ACCESS_ENABLED == "0"
    error_message = "Staging creates identities without granting CRM access."
  }
  assert {
    condition     = output.assessment_identity.active == false && output.stack.assessment_identity.active == false
    error_message = "Staged outputs must carry a boolean false, never the truthy string false."
  }

}

run "assessment_is_absent_by_default" {
  command = plan
  assert {
    condition     = length(aws_cognito_user_pool.assessment) == 0 && length(aws_cognito_user_pool_client.assessment) == 0
    error_message = "Assessment infrastructure is opt-in."
  }
}

run "assessment_activation_is_explicit" {
  command = plan
  variables { assessment_rollout = "active" }
  assert {
    condition     = local.assessment_env.ASSESSMENT_ACCESS_ENABLED == "1" && output.assessment_identity.active == true && output.stack.assessment_identity.active == true && aws_cognito_user_pool.this.mfa_configuration == "ON"
    error_message = "Activation must preserve the original pool's required MFA."
  }
}
