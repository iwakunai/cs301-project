# One CloudFront distribution serves the SPA from B01 (through OAC) and forwards /api/* to the CRM
# REST API, so the browser sees one origin (no CORS) and one WAF protects both. Deployment of
# the compiled assets (aws s3 sync + invalidation) is a release step, not OpenTofu (M12).
#
# Note: SPA deep links are rewritten by a viewer-request function on the default behavior only.
# Distribution-wide custom error responses would also rewrite API 403/404 responses.
#
# Direct requests to the regional API hostname bypass the WAF; Core's token validation and the
# Cognito authorizer still apply. Restricting the API to CloudFront-origin traffic is an open item.

locals {
  spa_bucket_domain = "${module.manifest.bucket_names["spa"]}.s3.${local.region}.amazonaws.com"
  cognito_domain    = "https://${var.project}-${var.environment}-${var.allowed_account_id}.auth.${local.region}.amazoncognito.com"
  # Presigned SDK URLs can use either virtual-hosted endpoint. Keep both exact
  # bucket hosts: the browser must reach the signed host without rewriting it.
  upload_origins = flatten([for b in ["evidence", "audio"] : [
    "https://${module.manifest.bucket_names[b]}.s3.${local.region}.amazonaws.com",
    "https://${module.manifest.bucket_names[b]}.s3.amazonaws.com",
  ]])

  # Mirrors frontend/nginx.conf, with exact origins for signed S3 transfers and Cognito.
  csp = join("; ", [
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "media-src 'self' blob:",
    "frame-src 'self' blob:",
    "connect-src ${join(" ", concat(["'self'", local.cognito_domain, "https://cognito-idp.${local.region}.amazonaws.com"], local.upload_origins))}",
    "font-src 'self' data:",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ])

  # AWS managed policies: CachingOptimized, CachingDisabled, AllViewerExceptHostHeader.
  cache_policy_static   = "658327ea-f89d-4fab-a63d-7e88639e58f6"
  cache_policy_disabled = "4135ea2d-6df8-44a3-9df3-4b5a84be39ad"
  origin_request_api    = "b689b0a8-53d0-40ab-baf2-68738e2966ac"

  cloudfront_hosted_zone_id = "Z2FDTNDATAQYW2"

  # Only whether a key is set is needed for the plan shape; the value stays sensitive.
  edge_key_enabled = nonsensitive(var.edge_origin_key != "")

  # Every request header the SPA sends or Core reads (backend/app), plus the viewer address. The managed
  # AllViewerExceptHostHeader forwards none of the CloudFront-* headers, and the managed policies that do forward
  # Host, which API Gateway rejects for the CloudFront alias. CloudFront allows 10 headers per policy.
  api_origin_request_headers = [
    "Accept", "Authorization", "CloudFront-Viewer-Address", "Content-Type", "Idempotency-Key", "Origin",
    "X-Channel-Signature", "X-Channel-Timestamp", "X-CSRF-Token", "X-User-Activity",
  ]
}

# Custom policy only while the edge key is set; unsetting edge_origin_key returns the API path to the managed policy.
resource "aws_cloudfront_origin_request_policy" "api" {
  count = local.edge_key_enabled ? 1 : 0

  name    = "${var.project}-${var.environment}-api-origin"
  comment = "Bearer-token API: the headers Core reads plus the viewer address for the audit source IP, never Host."

  cookies_config {
    cookie_behavior = "none"
  }

  headers_config {
    header_behavior = "whitelist"

    headers {
      items = local.api_origin_request_headers
    }
  }

  query_strings_config {
    query_string_behavior = "all"
  }
}

resource "aws_cloudfront_origin_access_control" "spa" {
  name                              = "${var.project}-${var.environment}-spa"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

resource "aws_cloudfront_response_headers_policy" "spa" {
  name = "${var.project}-${var.environment}-security-headers"

  security_headers_config {
    content_security_policy {
      content_security_policy = local.csp
      override                = true
    }

    content_type_options {
      override = true
    }

    frame_options {
      frame_option = "DENY"
      override     = true
    }

    referrer_policy {
      referrer_policy = "no-referrer"
      override        = true
    }

    strict_transport_security {
      access_control_max_age_sec = 31536000
      include_subdomains         = true
      override                   = true
    }
  }
}

resource "aws_cloudfront_function" "spa_routing" {
  name    = "${var.project}-${var.environment}-spa-routing"
  runtime = "cloudfront-js-2.0"
  publish = true
  comment = "Serve index.html for client-side routes (extensionless paths)."

  code = <<-JS
    function handler(event) {
      var request = event.request;
      if (request.uri.indexOf('.') === -1) {
        request.uri = '/index.html';
      }
      return request;
    }
  JS
}

resource "aws_wafv2_web_acl" "this" {
  provider = aws.us_east_1

  name  = "${var.project}-${var.environment}"
  scope = "CLOUDFRONT"

  default_action {
    allow {}
  }

  rule {
    name     = "common"
    priority = 10

    override_action {
      none {}
    }

    statement {
      managed_rule_group_statement {
        name        = "AWSManagedRulesCommonRuleSet"
        vendor_name = "AWS"

        # API JSON bodies can exceed the 8 KB default; counted, not blocked. Tune after load tests.
        rule_action_override {
          name = "SizeRestrictions_BODY"

          action_to_use {
            count {}
          }
        }
      }
    }

    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "common"
      sampled_requests_enabled   = true
    }
  }

  rule {
    name     = "known-bad-inputs"
    priority = 20

    override_action {
      none {}
    }

    statement {
      managed_rule_group_statement {
        name        = "AWSManagedRulesKnownBadInputsRuleSet"
        vendor_name = "AWS"
      }
    }

    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "known-bad-inputs"
      sampled_requests_enabled   = true
    }
  }

  rule {
    name     = "per-ip-rate"
    priority = 30

    action {
      block {}
    }

    statement {
      rate_based_statement {
        limit              = 2000
        aggregate_key_type = "IP"
      }
    }

    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "per-ip-rate"
      sampled_requests_enabled   = true
    }
  }

  visibility_config {
    cloudwatch_metrics_enabled = true
    metric_name                = "${var.project}-${var.environment}"
    sampled_requests_enabled   = true
  }
}

resource "aws_cloudfront_distribution" "this" {
  enabled             = true
  is_ipv6_enabled     = true
  http_version        = "http2and3"
  price_class         = "PriceClass_200"
  default_root_object = "index.html"
  aliases             = [var.domain_name]
  web_acl_id          = aws_wafv2_web_acl.this.arn

  origin {
    origin_id                = "spa"
    domain_name              = local.spa_bucket_domain
    origin_access_control_id = aws_cloudfront_origin_access_control.spa.id
  }

  dynamic "origin" {
    for_each = local.crm_enabled ? [1] : []

    content {
      origin_id   = "api"
      domain_name = local.api_hostname

      custom_origin_config {
        http_port              = 80
        https_port             = 443
        origin_protocol_policy = "https-only"
        origin_ssl_protocols   = ["TLSv1.2"]
      }

      # Proves to Core that the request came through this distribution (see the origin request policy above).
      dynamic "custom_header" {
        for_each = local.edge_key_enabled ? [1] : []

        content {
          name  = "X-CRM-Edge-Key"
          value = var.edge_origin_key
        }
      }
    }
  }

  default_cache_behavior {
    target_origin_id           = "spa"
    viewer_protocol_policy     = "redirect-to-https"
    allowed_methods            = ["GET", "HEAD"]
    cached_methods             = ["GET", "HEAD"]
    compress                   = true
    cache_policy_id            = local.cache_policy_static
    response_headers_policy_id = aws_cloudfront_response_headers_policy.spa.id

    function_association {
      event_type   = "viewer-request"
      function_arn = aws_cloudfront_function.spa_routing.arn
    }
  }

  dynamic "ordered_cache_behavior" {
    for_each = local.crm_enabled ? [1] : []

    content {
      path_pattern               = "/api/*"
      target_origin_id           = "api"
      viewer_protocol_policy     = "https-only"
      allowed_methods            = ["DELETE", "GET", "HEAD", "OPTIONS", "PATCH", "POST", "PUT"]
      cached_methods             = ["GET", "HEAD"]
      cache_policy_id            = local.cache_policy_disabled
      origin_request_policy_id   = local.edge_key_enabled ? aws_cloudfront_origin_request_policy.api[0].id : local.origin_request_api
      response_headers_policy_id = aws_cloudfront_response_headers_policy.spa.id
    }
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    acm_certificate_arn      = local.stack.cert_arn_cloudfront
    ssl_support_method       = "sni-only"
    minimum_protocol_version = "TLSv1.2_2021"
  }
}

resource "aws_route53_record" "spa" {
  zone_id = local.stack.zone_id
  name    = var.domain_name
  type    = "A"

  alias {
    name                   = aws_cloudfront_distribution.this.domain_name
    zone_id                = local.cloudfront_hosted_zone_id
    evaluate_target_health = false
  }
}

resource "aws_route53_record" "spa6" {
  zone_id = local.stack.zone_id
  name    = var.domain_name
  type    = "AAAA"

  alias {
    name                   = aws_cloudfront_distribution.this.domain_name
    zone_id                = local.cloudfront_hosted_zone_id
    evaluate_target_health = false
  }
}

resource "aws_route53_record" "api" {
  count = local.crm_enabled ? 1 : 0

  zone_id = local.stack.zone_id
  name    = local.api_hostname
  type    = "A"

  alias {
    name                   = aws_api_gateway_domain_name.crm[0].regional_domain_name
    zone_id                = aws_api_gateway_domain_name.crm[0].regional_zone_id
    evaluate_target_health = false
  }
}

output "cloudfront_domain" {
  value = aws_cloudfront_distribution.this.domain_name
}
