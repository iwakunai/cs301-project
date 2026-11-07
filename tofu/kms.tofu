# One customer-managed key for bucket SSE. Per-function use is granted through each
# function role's IAM policy (workloads stack), not through this key policy.
# Granularity (one key vs several) and the secrets allocation remain open decisions
# in docs/OPENTOFU.md; the older "four keys + three secrets" cost assumption is not approved.

# Policies use jsonencode (not the policy-document data source) so offline tests can inspect them.
locals {
  trail_arn = "arn:aws:cloudtrail:${local.region}:${var.allowed_account_id}:trail/${local.trail_name}"

  bucket_key_policy = {
    Version = "2012-10-17"
    Statement = concat([
      {
        Sid       = "EnableIamPolicies"
        Effect    = "Allow"
        Principal = { AWS = "arn:aws:iam::${var.allowed_account_id}:root" }
        Action    = "kms:*"
        Resource  = "*"
      },
      {
        Sid       = "CloudTrailEncryptLogs"
        Effect    = "Allow"
        Principal = { Service = "cloudtrail.amazonaws.com" }
        Action    = ["kms:GenerateDataKey*", "kms:DescribeKey"]
        Resource  = "*"
        Condition = { StringEquals = { "aws:SourceArn" = local.trail_arn } }
      },
      ],
      # SES receipt writes B05 objects under the bucket's default SSE-KMS (the S3 action leaves
      # KmsKeyArn unset, manifest B05). SES receiving's documented bucket SSE-KMS path also needs
      # Decrypt, including for S3 Bucket Keys. Scope every key operation to this account/rule.
      var.inbound_email_enabled ? [{
        Sid       = "SesReceiptRuleEncrypt"
        Effect    = "Allow"
        Principal = { Service = "ses.amazonaws.com" }
        Action    = ["kms:GenerateDataKey*", "kms:Encrypt", "kms:Decrypt"]
        Resource  = "*"
        Condition = {
          StringEquals = {
            "aws:SourceAccount" = var.allowed_account_id
            "aws:SourceArn"     = local.receipt_rule_arn
          }
        }
    }] : [])
  }
}

resource "aws_kms_key" "buckets" {
  description             = "${var.project}-${var.environment} bucket encryption"
  enable_key_rotation     = true
  deletion_window_in_days = 7
  policy                  = jsonencode(local.bucket_key_policy)
}

resource "aws_kms_alias" "buckets" {
  name          = "alias/${var.project}-${var.environment}-buckets"
  target_key_id = aws_kms_key.buckets.key_id
}

output "kms_key_arns" {
  value = { buckets = aws_kms_key.buckets.arn }
}
