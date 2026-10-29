mock_provider "aws" {}

mock_provider "aws" {
  alias = "us_east_1"
}

variables {
  environment        = "dev"
  owner              = "team-g4-t1"
  allowed_account_id = "123456789012"
  domain_name        = "crm.example.test"
  alert_email        = "alerts@example.test"
}

run "every_bucket_is_private_encrypted_and_tls_only" {
  command = plan

  assert {
    condition     = length(aws_s3_bucket.this) == 11
    error_message = "Eleven physical buckets."
  }

  assert {
    condition = alltrue([for p in aws_s3_bucket_public_access_block.this :
    p.block_public_acls && p.block_public_policy && p.ignore_public_acls && p.restrict_public_buckets])
    error_message = "Every bucket blocks all public access."
  }

  assert {
    condition = alltrue([for k, e in aws_s3_bucket_server_side_encryption_configuration.this :
    one(one(e.rule).apply_server_side_encryption_by_default).sse_algorithm == (k == "spa" ? "AES256" : "aws:kms")])
    error_message = "KMS everywhere except the SPA origin (SSE-S3 so CloudFront OAC can read it)."
  }

  assert {
    condition = alltrue([for k, p in aws_s3_bucket_policy.this :
      anytrue([for s in jsondecode(p.policy).Statement :
        s.Effect == "Deny" && try(s.Condition.Bool["aws:SecureTransport"], "") == "false"
    ])])
    error_message = "Every bucket policy denies non-TLS requests."
  }
}

run "versioning_and_force_destroy" {
  command = plan

  assert {
    condition     = toset(keys(aws_s3_bucket_versioning.this)) == setsubtract(toset(keys(local.buckets)), toset(["spa"]))
    error_message = "Every bucket except the SPA origin is versioned."
  }

  assert {
    condition     = alltrue([for v in aws_s3_bucket_versioning.this : one(v.versioning_configuration).status == "Enabled"])
    error_message = "Versioning must be Enabled, not Suspended."
  }

  assert {
    condition     = alltrue([for b in aws_s3_bucket.this : b.force_destroy == false])
    error_message = "force_destroy stays false so destroy cannot silently delete data."
  }
}

run "only_audit_bucket_has_object_lock" {
  command = plan

  assert {
    condition     = aws_s3_bucket.this["audit-s3"].object_lock_enabled == true
    error_message = "The protected audit bucket enables Object Lock."
  }

  assert {
    condition     = alltrue([for k, b in aws_s3_bucket.this : b.object_lock_enabled == false if k != "audit-s3"])
    error_message = "No other bucket enables Object Lock."
  }

  assert {
    condition     = length(aws_s3_bucket_object_lock_configuration.audit) == 0
    error_message = "No default retention until a period is explicitly chosen."
  }
}

run "default_retention_is_governance_never_compliance" {
  command = plan

  variables {
    audit_default_retention_days = 7
  }

  assert {
    condition     = aws_s3_bucket_object_lock_configuration.audit[0].rule[0].default_retention[0].mode == "GOVERNANCE"
    error_message = "Retention must be GOVERNANCE; Compliance is irreversible in a disposable prototype."
  }

  assert {
    condition     = aws_s3_bucket_object_lock_configuration.audit[0].rule[0].default_retention[0].days == 7
    error_message = "Retention days follow the variable."
  }
}

run "audio_processing_prefix_is_write_protected" {
  command = plan

  assert {
    condition = anytrue([for s in jsondecode(aws_s3_bucket_policy.this["audio"].policy).Statement :
      try(
        s.Effect == "Deny" &&
        contains(s.Action, "s3:PutObject") &&
        endswith(s.Resource, "/processing/*") &&
        s.Condition.StringNotEquals["aws:PrincipalArn"] == "arn:aws:iam::123456789012:role/scrooge-crm-dev-audio-start",
        false
      )
    ])
    error_message = "Only the Audio Start role may write audio/processing."
  }
}

run "browser_cors_is_explicit" {
  command = plan

  assert {
    condition = alltrue([for k, c in aws_s3_bucket_cors_configuration.browser :
    alltrue([for r in c.cors_rule : !contains(r.allowed_origins, "*")])])
    error_message = "Browser upload CORS must name exact origins."
  }

  assert {
    condition     = toset(keys(aws_s3_bucket_cors_configuration.browser)) == toset(["evidence", "audio"])
    error_message = "Only the original-document and original-audio buckets accept browser uploads."
  }
}

run "spa_bucket_is_readable_only_through_cloudfront_oac" {
  command = plan

  assert {
    condition = anytrue([for s in jsondecode(aws_s3_bucket_policy.this["spa"].policy).Statement :
      try(
        s.Effect == "Allow" &&
        s.Principal.Service == "cloudfront.amazonaws.com" &&
        s.Action == "s3:GetObject" &&
        startswith(s.Condition.StringLike["AWS:SourceArn"], "arn:aws:cloudfront::123456789012:distribution/"),
        false
      )
    ])
    error_message = "The SPA origin allows only CloudFront (OAC) in this account to read objects."
  }

  assert {
    condition = alltrue([for k, p in aws_s3_bucket_policy.this :
      k == "spa" || !anytrue([for s in jsondecode(p.policy).Statement : try(s.Principal.Service == "cloudfront.amazonaws.com", false)])
    ])
    error_message = "No bucket other than the SPA origin is readable by CloudFront."
  }
}
