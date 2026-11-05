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

run "every_bucket_is_private_encrypted_and_tls_only" {
  command = plan

  assert {
    condition     = length(module.bucket) == 11
    error_message = "Eleven physical buckets."
  }

  assert {
    condition     = alltrue([for k, b in module.bucket : alltrue(values(b.public_access_block))])
    error_message = "Every bucket blocks all public access."
  }

  assert {
    condition     = alltrue([for k, b in module.bucket : b.sse_algorithm == (k == "spa" ? "AES256" : "aws:kms")])
    error_message = "KMS everywhere except the SPA origin (SSE-S3 so CloudFront OAC can read it)."
  }

  assert {
    condition = alltrue([for k, b in module.bucket :
      anytrue([for s in jsondecode(b.policy_json).Statement :
        s.Effect == "Deny" && try(s.Condition.Bool["aws:SecureTransport"], "") == "false"
    ])])
    error_message = "Every bucket policy denies non-TLS requests."
  }
}

run "versioning_and_force_destroy" {
  command = plan

  assert {
    condition     = toset([for k, b in module.bucket : k if b.versioning_status != null]) == setsubtract(toset(keys(local.buckets)), toset(["spa"]))
    error_message = "Every bucket except the SPA origin is versioned."
  }

  assert {
    condition     = alltrue([for k, b in module.bucket : b.versioning_status == "Enabled" if k != "spa"])
    error_message = "Versioning must be Enabled, not Suspended."
  }

  assert {
    condition     = alltrue([for b in module.bucket : b.force_destroy == false])
    error_message = "force_destroy stays false so destroy cannot silently delete data."
  }
}

run "only_audit_bucket_has_object_lock" {
  command = plan

  assert {
    condition     = module.bucket["audit-s3"].object_lock_enabled == true
    error_message = "The protected audit bucket enables Object Lock."
  }

  assert {
    condition     = alltrue([for k, b in module.bucket : b.object_lock_enabled == false if k != "audit-s3"])
    error_message = "No other bucket enables Object Lock."
  }

  assert {
    condition     = alltrue([for b in module.bucket : b.default_retention == null])
    error_message = "No default retention until a period is explicitly chosen."
  }
}

run "default_retention_is_governance_never_compliance" {
  command = plan

  variables {
    audit_default_retention_days = 7
  }

  assert {
    condition     = alltrue([for b in module.bucket : b.default_retention == null || b.default_retention.mode == "GOVERNANCE"]) && module.bucket["audit-s3"].default_retention.mode == "GOVERNANCE"
    error_message = "Retention must be GOVERNANCE; Compliance is irreversible in a disposable prototype."
  }

  assert {
    condition     = module.bucket["audit-s3"].default_retention.days == 7 && alltrue([for k, b in module.bucket : b.default_retention == null if k != "audit-s3"])
    error_message = "Retention days follow the variable."
  }
}

run "audio_processing_prefix_is_write_protected" {
  command = plan

  assert {
    condition     = anytrue([for s in jsondecode(module.bucket["audio"].policy_json).Statement : try(s.Sid == "RequireConditionalProcessingCreate" && s.Condition.Null["s3:if-none-match"] == "true", false)])
    error_message = "Even audio-start must use a conditional processing create."
  }
  assert {
    condition     = anytrue([for s in jsondecode(module.bucket["audio"].policy_json).Statement : try(s.Sid == "DenyRuntimeProcessingDeletion" && contains(s.Action, "s3:DeleteObjectVersion") && contains(s.Condition.ArnEquals["aws:PrincipalArn"], local.role_arns["audio-start"]), false)])
    error_message = "Runtime workers cannot delete or replace processing input versions."
  }
  assert {
    condition     = !anytrue([for s in jsondecode(module.bucket["spa"].policy_json).Statement : try(s.Sid == "RequireConditionalProcessingCreate", false)])
    error_message = "Audio policies do not change SPA behavior."
  }

  assert {
    condition = anytrue([for s in jsondecode(module.bucket["audio"].policy_json).Statement :
      try(
        s.Effect == "Deny" &&
        contains(s.Action, "s3:PutObject") &&
        endswith(s.Resource, "/processing/*") &&
        s.Condition.StringNotEquals["aws:PrincipalArn"] == "arn:aws:iam::123456789012:role/g4t1-crm-prod-audio-start",
        false
      )
    ])
    error_message = "Only the Audio Start role may write audio/processing."
  }
}

run "browser_cors_is_explicit" {
  command = plan

  assert {
    condition     = alltrue([for k, b in module.bucket : !contains(b.cors_allowed_origins, "*")])
    error_message = "Browser upload CORS must name exact origins."
  }

  assert {
    condition     = toset([for k, b in module.bucket : k if length(b.cors_allowed_origins) > 0]) == toset(["evidence", "audio"])
    error_message = "Only the original-document and original-audio buckets accept browser uploads."
  }
}

run "spa_bucket_is_readable_only_through_cloudfront_oac" {
  command = plan

  assert {
    condition = anytrue([for s in jsondecode(module.bucket["spa"].policy_json).Statement :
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
    condition = alltrue([for k, b in module.bucket :
      k == "spa" || !anytrue([for s in jsondecode(b.policy_json).Statement : try(s.Principal.Service == "cloudfront.amazonaws.com", false)])
    ])
    error_message = "No bucket other than the SPA origin is readable by CloudFront."
  }
}
