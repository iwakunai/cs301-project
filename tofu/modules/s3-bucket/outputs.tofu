output "id" {
  value = aws_s3_bucket.this.id
}

output "arn" {
  value = aws_s3_bucket.this.arn
}

# The settings below are exposed so callers' tests can assert the security baseline.

output "object_lock_enabled" {
  value = aws_s3_bucket.this.object_lock_enabled
}

output "force_destroy" {
  value = aws_s3_bucket.this.force_destroy
}

output "public_access_block" {
  value = {
    block_public_acls       = aws_s3_bucket_public_access_block.this.block_public_acls
    block_public_policy     = aws_s3_bucket_public_access_block.this.block_public_policy
    ignore_public_acls      = aws_s3_bucket_public_access_block.this.ignore_public_acls
    restrict_public_buckets = aws_s3_bucket_public_access_block.this.restrict_public_buckets
  }
}

output "sse_algorithm" {
  value = one(one(aws_s3_bucket_server_side_encryption_configuration.this.rule).apply_server_side_encryption_by_default).sse_algorithm
}

output "versioning_status" {
  description = "Null when the bucket is not versioned."
  value       = one([for v in aws_s3_bucket_versioning.this : one(v.versioning_configuration).status])
}

output "default_retention" {
  description = "Null when no default retention is set."
  value = one([for l in aws_s3_bucket_object_lock_configuration.this : {
    mode = one(one(l.rule).default_retention).mode
    days = one(one(l.rule).default_retention).days
  }])
}

output "cors_allowed_origins" {
  value = flatten([for c in aws_s3_bucket_cors_configuration.this : [for r in c.cors_rule : r.allowed_origins]])
}

output "policy_json" {
  value = aws_s3_bucket_policy.this.policy
}
