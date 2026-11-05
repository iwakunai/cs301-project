# The 11 physical buckets, each built from modules/s3-bucket. Per-bucket attributes (SSE, versioning, lock,
# browser upload) come from local.buckets in manifest.tofu. Exactly one S3 bucket notification exists:
# B05 raw/ -> mime-q (email_inbound.tofu, diagram F4.1). The deploy script and CI fail on any other, so
# no bucket can invoke a function on its own output.

locals {
  # Bucket-specific policy statements stay here, next to the manifest, so the security policy is reviewed in
  # one place. The module adds the TLS-only deny to every bucket. Built from names (known at plan time), not
  # from resource attributes.
  bucket_extra_statements = {
    for k, n in local.bucket_names : k => concat(
      # CloudFront OAC read access. The distribution is created by the workloads stack, so its ARN
      # does not exist yet: scope by account instead. One distribution exists per environment.
      k == "spa" ? [{
        Sid       = "CloudFrontOacRead"
        Effect    = "Allow"
        Principal = { Service = "cloudfront.amazonaws.com" }
        Action    = "s3:GetObject"
        Resource  = "${local.bucket_arns[k]}/*"
        Condition = { StringLike = { "AWS:SourceArn" = "arn:aws:cloudfront::${var.allowed_account_id}:distribution/*" } }
      }] : [],
      # SES receipt (email_inbound.tofu) writes received MIME under raw/, only through this rule.
      k == "mime" && var.inbound_email_enabled ? [{
        Sid       = "SesReceiptRuleWrite"
        Effect    = "Allow"
        Principal = { Service = "ses.amazonaws.com" }
        Action    = "s3:PutObject"
        Resource  = "${local.bucket_arns[k]}/raw/*"
        Condition = {
          StringEquals = {
            "AWS:SourceAccount" = var.allowed_account_id
            "AWS:SourceArn"     = local.receipt_rule_arn
          }
        }
      }] : [],
      # audio/ = accepted originals, processing/ = verified immutable provider input.
      k == "audio" ? [{
        Sid       = "DenyProcessingWritesExceptAudioStart"
        Effect    = "Deny"
        Principal = "*"
        Action    = ["s3:PutObject", "s3:DeleteObject"]
        Resource  = "${local.bucket_arns[k]}/processing/*"
        Condition = { StringNotEquals = { "aws:PrincipalArn" = local.role_arns["audio-start"] } }
      }] : [],
      k == "audio" ? [{
        Sid       = "RequireConditionalProcessingCreate"
        Effect    = "Deny"
        Principal = "*"
        Action    = "s3:PutObject"
        Resource  = "${local.bucket_arns[k]}/processing/*"
        Condition = { Null = { "s3:if-none-match" = "true" } }
      }] : [],
      k == "audio" ? [{
        Sid       = "DenyRuntimeProcessingDeletion"
        Effect    = "Deny"
        Principal = "*"
        Action    = ["s3:DeleteObject", "s3:DeleteObjectVersion"]
        Resource  = "${local.bucket_arns[k]}/processing/*"
        Condition = { ArnEquals = { "aws:PrincipalArn" = values(local.role_arns) } }
      }] : [],
      k == "trail-s3" ? [
        {
          Sid       = "CloudTrailAclCheck"
          Effect    = "Allow"
          Principal = { Service = "cloudtrail.amazonaws.com" }
          Action    = "s3:GetBucketAcl"
          Resource  = local.bucket_arns[k]
          Condition = { StringEquals = { "aws:SourceArn" = "arn:aws:cloudtrail:${local.region}:${var.allowed_account_id}:trail/${local.trail_name}" } }
        },
        {
          Sid       = "CloudTrailWrite"
          Effect    = "Allow"
          Principal = { Service = "cloudtrail.amazonaws.com" }
          Action    = "s3:PutObject"
          Resource  = "${local.bucket_arns[k]}/AWSLogs/${var.allowed_account_id}/*"
          Condition = {
            StringEquals = {
              "s3:x-amz-acl"  = "bucket-owner-full-control"
              "aws:SourceArn" = "arn:aws:cloudtrail:${local.region}:${var.allowed_account_id}:trail/${local.trail_name}"
            }
          }
        }
      ] : [],
    )
  }
}

module "bucket" {
  source   = "./modules/s3-bucket"
  for_each = local.buckets

  name        = local.bucket_names[each.key]
  sse         = each.value.sse
  kms_key_arn = aws_kms_key.buckets.arn
  versioned   = each.value.versioned
  object_lock = each.value.object_lock

  # Default retention is optional and always GOVERNANCE; Compliance is irreversible.
  default_retention_days = each.key == "audit-s3" ? var.audit_default_retention_days : 0

  # Browser uploads go straight to S3 through short-lived signed URLs from Core.
  cors_origins      = each.value.browser_upload ? ["https://${var.domain_name}"] : []
  policy_statements = local.bucket_extra_statements[each.key]
}

output "bucket_names" {
  value = local.bucket_names
}

output "bucket_arns" {
  value = local.bucket_arns
}
