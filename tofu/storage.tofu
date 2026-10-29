# The 11 physical buckets. Per-bucket attributes (SSE, versioning, lock) come from
# local.buckets in manifest.tofu. No S3 bucket notification is defined anywhere (CI enforces this): S3
# events are not used as triggers, so no bucket can invoke a function on its own output.

locals {
  browser_upload_buckets = toset(["evidence", "audio"])

  # Policies are built from names (known at plan time), not from resource attributes.
  bucket_policies = {
    for k, n in local.bucket_names : k => {
      Version = "2012-10-17"
      Statement = concat(
        [{
          Sid       = "DenyInsecureTransport"
          Effect    = "Deny"
          Principal = "*"
          Action    = "s3:*"
          Resource  = [local.bucket_arns[k], "${local.bucket_arns[k]}/*"]
          Condition = { Bool = { "aws:SecureTransport" = "false" } }
        }],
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
        # audio/ = accepted originals, processing/ = verified immutable provider input.
        k == "audio" ? [{
          Sid       = "DenyProcessingWritesExceptAudioStart"
          Effect    = "Deny"
          Principal = "*"
          Action    = ["s3:PutObject", "s3:DeleteObject"]
          Resource  = "${local.bucket_arns[k]}/processing/*"
          Condition = { StringNotEquals = { "aws:PrincipalArn" = local.role_arns["audio-start"] } }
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
}

resource "aws_s3_bucket" "this" {
  for_each = local.buckets

  bucket              = local.bucket_names[each.key]
  object_lock_enabled = each.value.object_lock
  force_destroy       = false
}

resource "aws_s3_bucket_public_access_block" "this" {
  for_each = local.buckets

  bucket                  = aws_s3_bucket.this[each.key].id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "this" {
  for_each = local.buckets

  bucket = aws_s3_bucket.this[each.key].id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "this" {
  for_each = local.buckets

  bucket = aws_s3_bucket.this[each.key].id

  rule {
    bucket_key_enabled = each.value.sse == "kms"

    apply_server_side_encryption_by_default {
      sse_algorithm     = each.value.sse == "kms" ? "aws:kms" : "AES256"
      kms_master_key_id = each.value.sse == "kms" ? aws_kms_key.buckets.arn : null
    }
  }
}

resource "aws_s3_bucket_versioning" "this" {
  for_each = { for k, b in local.buckets : k => b if b.versioned }

  bucket = aws_s3_bucket.this[each.key].id

  versioning_configuration {
    status = "Enabled"
  }
}

# Default retention is optional and always GOVERNANCE; Compliance is irreversible.
resource "aws_s3_bucket_object_lock_configuration" "audit" {
  count = var.audit_default_retention_days > 0 ? 1 : 0

  bucket = aws_s3_bucket.this["audit-s3"].id

  rule {
    default_retention {
      mode = "GOVERNANCE"
      days = var.audit_default_retention_days
    }
  }

  depends_on = [aws_s3_bucket_versioning.this]
}

resource "aws_s3_bucket_lifecycle_configuration" "this" {
  for_each = local.buckets

  bucket = aws_s3_bucket.this[each.key].id

  rule {
    id     = "abort-incomplete-multipart"
    status = "Enabled"

    filter {}

    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }

  depends_on = [aws_s3_bucket_versioning.this]
}

resource "aws_s3_bucket_policy" "this" {
  for_each = local.buckets

  bucket = aws_s3_bucket.this[each.key].id
  policy = jsonencode(local.bucket_policies[each.key])

  depends_on = [aws_s3_bucket_public_access_block.this]
}

# Browser uploads go straight to S3 through short-lived signed URLs from Core.
resource "aws_s3_bucket_cors_configuration" "browser" {
  for_each = local.browser_upload_buckets

  bucket = aws_s3_bucket.this[each.key].id

  cors_rule {
    allowed_origins = ["https://${var.domain_name}"]
    allowed_methods = ["GET", "HEAD", "PUT"]
    allowed_headers = ["*"]
    expose_headers  = ["ETag", "x-amz-version-id"]
    max_age_seconds = 600
  }
}

output "bucket_names" {
  value = local.bucket_names
}

output "bucket_arns" {
  value = local.bucket_arns
}
