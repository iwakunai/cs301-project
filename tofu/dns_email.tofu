# Route 53 records, certificates and the SES sending identity.
# Registering the domain is manual (M4). The account's existing hosted zone must survive a
# teardown, so set hosted_zone_name: the zone is then looked up here and never created or
# deleted by this stack, and only its own records are added and removed. Do not
# `tofu import` that zone, which would hand it to the stack's state. With hosted_zone_name = null
# the stack creates (and on destroy deletes) a zone named domain_name.
# Inbound MX and the SES receipt rule set are added only when the email-adapter slice is chosen
# (SES allows one active receipt rule set per region).

resource "aws_route53_zone" "this" {
  count = var.hosted_zone_name == null ? 1 : 0

  name = var.domain_name
}

data "aws_route53_zone" "existing" {
  count = var.hosted_zone_name == null ? 0 : 1

  name         = var.hosted_zone_name
  private_zone = false
}

locals {
  zone_id = var.hosted_zone_name == null ? aws_route53_zone.this[0].zone_id : data.aws_route53_zone.existing[0].zone_id
}

# CloudFront requires its certificate in us-east-1.
resource "aws_acm_certificate" "cloudfront" {
  provider = aws.us_east_1

  domain_name       = local.hostnames.spa
  validation_method = "DNS"

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_acm_certificate" "api" {
  domain_name       = local.hostnames.api
  validation_method = "DNS"

  lifecycle {
    create_before_destroy = true
  }
}

# Each certificate has exactly one name, so `one()` selects its single validation record.
# The coalesce fallbacks only matter for offline evaluation (mock providers return no options);
# real plans and applies always resolve the provider-supplied values.
resource "aws_route53_record" "cert_validation" {
  for_each = {
    cloudfront = aws_acm_certificate.cloudfront
    api        = aws_acm_certificate.api
  }

  zone_id         = local.zone_id
  allow_overwrite = true
  ttl             = 60
  name            = coalesce(one(each.value.domain_validation_options[*].resource_record_name), "unresolved")
  type            = coalesce(one(each.value.domain_validation_options[*].resource_record_type), "CNAME")
  records         = [coalesce(one(each.value.domain_validation_options[*].resource_record_value), "unresolved")]
}

resource "aws_acm_certificate_validation" "cloudfront" {
  provider = aws.us_east_1

  certificate_arn         = aws_acm_certificate.cloudfront.arn
  validation_record_fqdns = [aws_route53_record.cert_validation["cloudfront"].fqdn]
}

resource "aws_acm_certificate_validation" "api" {
  certificate_arn         = aws_acm_certificate.api.arn
  validation_record_fqdns = [aws_route53_record.cert_validation["api"].fqdn]
}

resource "aws_sesv2_email_identity" "domain" {
  email_identity         = var.domain_name
  configuration_set_name = aws_sesv2_configuration_set.this.configuration_set_name

  dkim_signing_attributes {
    next_signing_key_length = "RSA_2048_BIT"
  }
}

resource "aws_sesv2_configuration_set" "this" {
  configuration_set_name = "${var.project}-${var.environment}"

  delivery_options {
    tls_policy = "REQUIRE"
  }

  reputation_options {
    reputation_metrics_enabled = true
  }

  sending_options {
    sending_enabled = true
  }
}

# Feedback goes to the default event bus; the rule and consumer queue are in providers.tofu.
resource "aws_sesv2_configuration_set_event_destination" "feedback" {
  configuration_set_name = aws_sesv2_configuration_set.this.configuration_set_name
  event_destination_name = "feedback"

  event_destination {
    enabled              = true
    matching_event_types = ["SEND", "DELIVERY", "BOUNCE", "COMPLAINT", "REJECT", "DELIVERY_DELAY"]

    event_bridge_destination {
      event_bus_arn = "arn:aws:events:${local.region}:${var.allowed_account_id}:event-bus/default"
    }
  }
}

# DKIM tokens are known after the identity exists; try() keeps offline plans evaluable.
resource "aws_route53_record" "ses_dkim" {
  for_each = toset(["0", "1", "2"])

  zone_id = local.zone_id
  name    = try("${aws_sesv2_email_identity.domain.dkim_signing_attributes[0].tokens[tonumber(each.key)]}._domainkey.${var.domain_name}", "unresolved")
  type    = "CNAME"
  ttl     = 600
  records = [try("${aws_sesv2_email_identity.domain.dkim_signing_attributes[0].tokens[tonumber(each.key)]}.dkim.amazonses.com", "unresolved")]
}

output "zone_id" {
  value = local.zone_id
}

output "cert_arn_cloudfront" {
  value = aws_acm_certificate_validation.cloudfront.certificate_arn
}

output "cert_arn_api" {
  value = aws_acm_certificate_validation.api.certificate_arn
}

output "ses_identity_arn" {
  value = aws_sesv2_email_identity.domain.arn
}

output "ses_configuration_set" {
  value = aws_sesv2_configuration_set.this.configuration_set_name
}
