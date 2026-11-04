mock_provider "aws" {}

mock_provider "aws" {
  alias = "us_east_1"
}

variables {
  environment        = "prod"
  owner              = "team-g4-t1"
  allowed_account_id = "123456789012"
  domain_name        = "crm.example.test"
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

run "ses_identity_has_three_dkim_records_in_the_zone" {
  command = plan

  assert {
    condition     = aws_sesv2_email_identity.domain.email_identity == "crm.example.test"
    error_message = "SES verifies the domain, not individual addresses."
  }

  assert {
    condition     = length(aws_route53_record.ses_dkim) == 3 && alltrue([for r in aws_route53_record.ses_dkim : r.type == "CNAME"])
    error_message = "Three DKIM CNAME records are published."
  }

  assert {
    condition     = aws_sesv2_configuration_set.this.delivery_options[0].tls_policy == "REQUIRE"
    error_message = "Outbound mail requires TLS."
  }
}

run "zone_is_created_when_no_existing_zone_is_named" {
  command = plan

  assert {
    condition     = length(aws_route53_zone.this) == 1 && length(data.aws_route53_zone.existing) == 0
    error_message = "Without hosted_zone_name the stack creates a zone for domain_name."
  }
}

# The account's existing hosted zone must survive a teardown, so the stack may not own it.
run "existing_zone_is_looked_up_and_never_created" {
  command = plan

  variables {
    hosted_zone_name = "example.test"
  }

  assert {
    condition     = length(aws_route53_zone.this) == 0 && length(data.aws_route53_zone.existing) == 1
    error_message = "With hosted_zone_name the zone is looked up, not created, so destroy cannot delete it."
  }

  assert {
    condition     = data.aws_route53_zone.existing[0].name == "example.test" && data.aws_route53_zone.existing[0].private_zone == false
    error_message = "The lookup targets the named public zone."
  }

  assert {
    condition     = alltrue([for r in aws_route53_record.cert_validation : r.zone_id == data.aws_route53_zone.existing[0].zone_id]) && alltrue([for r in aws_route53_record.ses_dkim : r.zone_id == data.aws_route53_zone.existing[0].zone_id])
    error_message = "Certificate validation and DKIM records go into the existing zone."
  }

  assert {
    condition     = output.zone_id == data.aws_route53_zone.existing[0].zone_id
    error_message = "The zone ID output (read by the workloads stack) is the existing zone's ID."
  }
}

run "domain_outside_the_existing_zone_is_rejected" {
  command = plan

  variables {
    hosted_zone_name = "example.test"
    domain_name      = "crm.elsewhere.test"
  }

  expect_failures = [var.hosted_zone_name]
}
