mock_provider "aws" {}

variables {
  name        = "example-dev-raw-123456789012"
  sse         = "kms"
  kms_key_arn = "arn:aws:kms:ap-southeast-1:123456789012:key/00000000-0000-0000-0000-000000000001"
  versioned   = true
}

run "baseline_is_private_encrypted_and_tls_only" {
  command = plan

  assert {
    condition     = alltrue(values(output.public_access_block))
    error_message = "Every bucket blocks all public access."
  }

  assert {
    condition     = output.sse_algorithm == "aws:kms"
    error_message = "KMS encryption when sse = kms."
  }

  assert {
    condition     = output.versioning_status == "Enabled"
    error_message = "Versioning must be Enabled, not Suspended."
  }

  assert {
    condition     = output.force_destroy == false
    error_message = "force_destroy stays false so destroy cannot silently delete data."
  }

  assert {
    condition = anytrue([for s in jsondecode(output.policy_json).Statement :
    s.Effect == "Deny" && try(s.Condition.Bool["aws:SecureTransport"], "") == "false"])
    error_message = "The bucket policy denies non-TLS requests."
  }

  assert {
    condition     = output.default_retention == null && length(output.cors_allowed_origins) == 0
    error_message = "No retention and no CORS unless asked for."
  }
}

run "sse_s3_unversioned_bucket" {
  command = plan

  variables {
    sse       = "s3"
    versioned = false
  }

  assert {
    condition     = output.sse_algorithm == "AES256" && output.versioning_status == null
    error_message = "SSE-S3 and no versioning when requested."
  }
}

run "kms_requires_a_key" {
  command = plan

  variables {
    kms_key_arn = null
  }

  expect_failures = [var.kms_key_arn]
}

run "retention_is_governance_and_needs_object_lock" {
  command = plan

  variables {
    object_lock            = true
    default_retention_days = 7
  }

  assert {
    condition     = output.default_retention.mode == "GOVERNANCE" && output.default_retention.days == 7
    error_message = "Retention is GOVERNANCE for the requested days; Compliance is irreversible."
  }

  assert {
    condition     = output.object_lock_enabled == true
    error_message = "Object Lock is enabled on the bucket."
  }
}

run "retention_without_object_lock_is_rejected" {
  command = plan

  variables {
    default_retention_days = 7
  }

  expect_failures = [var.default_retention_days]
}

run "cors_names_exact_origins" {
  command = plan

  variables {
    cors_origins = ["https://crm.example.test"]
  }

  assert {
    condition     = output.cors_allowed_origins == ["https://crm.example.test"]
    error_message = "CORS lists exactly the origins given."
  }
}

run "cors_wildcard_is_rejected" {
  command = plan

  variables {
    cors_origins = ["*"]
  }

  expect_failures = [var.cors_origins]
}

run "caller_statements_are_appended_after_the_tls_deny" {
  command = plan

  variables {
    policy_statements = [{
      Sid       = "Extra"
      Effect    = "Deny"
      Principal = "*"
      Action    = "s3:DeleteObject"
      Resource  = "arn:aws:s3:::example-dev-raw-123456789012/*"
    }]
  }

  assert {
    condition     = [for s in jsondecode(output.policy_json).Statement : s.Sid] == ["DenyInsecureTransport", "Extra"]
    error_message = "The TLS deny comes first, then the caller's statements."
  }
}
