# Route 53 zone, certificates and the SES sending identity.
# Registering the domain is manual (M4). If it was registered through Route 53 the zone already
# exists: `tofu import aws_route53_zone.this <zone-id>` instead of creating a second one.
# Inbound MX and the SES receipt rule set are added only when the email-adapter slice is chosen
# (SES allows one active receipt rule set per region).

resource "aws_route53_zone" "this" {
  name = var.domain_name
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

  zone_id         = aws_route53_zone.this.zone_id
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

  zone_id = aws_route53_zone.this.zone_id
  name    = try("${aws_sesv2_email_identity.domain.dkim_signing_attributes[0].tokens[tonumber(each.key)]}._domainkey.${var.domain_name}", "unresolved")
  type    = "CNAME"
  ttl     = 600
  records = [try("${aws_sesv2_email_identity.domain.dkim_signing_attributes[0].tokens[tonumber(each.key)]}.dkim.amazonses.com", "unresolved")]
}

output "zone_id" {
  value = aws_route53_zone.this.zone_id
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
