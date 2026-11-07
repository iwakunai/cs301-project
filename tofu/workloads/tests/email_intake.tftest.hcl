mock_provider "aws" {
  # The provider validates ARN-shaped attributes, so computed ARNs need ARN-shaped fake values.
  mock_resource "aws_api_gateway_rest_api" {
    defaults = {
      execution_arn = "arn:aws:execute-api:ap-southeast-1:123456789012:mockrestapi"
    }
  }

  mock_resource "aws_cloudfront_function" {
    defaults = {
      arn = "arn:aws:cloudfront::123456789012:function/mock-spa-routing"
    }
  }

  mock_resource "aws_apigatewayv2_api" {
    defaults = {
      execution_arn = "arn:aws:execute-api:ap-southeast-1:123456789012:mockhttpapi"
    }
  }
}

mock_provider "aws" {
  alias = "us_east_1"
}

# Fixture standing in for the foundation stack's `stack` output (no state is read).
override_data {
  target = data.terraform_remote_state.foundation
  values = {
    outputs = {
      stack = {
        inbound_email         = { provisioned = true, accepting = true, address = "crm@inbox.crm.example.test" }
        zone_id               = "Z0000000000000000000"
        cert_arn_cloudfront   = "arn:aws:acm:us-east-1:123456789012:certificate/00000000-0000-0000-0000-000000000001"
        cert_arn_api          = "arn:aws:acm:ap-southeast-1:123456789012:certificate/00000000-0000-0000-0000-000000000002"
        cognito_user_pool_arn = "arn:aws:cognito-idp:ap-southeast-1:123456789012:userpool/ap-southeast-1_example"
        cognito_client_id     = "exampleclientid"
        kms_key_arn           = "arn:aws:kms:ap-southeast-1:123456789012:key/00000000-0000-0000-0000-000000000003"
        aurora_cluster_arn    = "arn:aws:rds:ap-southeast-1:123456789012:cluster:g4t1-crm-prod"
        aurora_secret_arn     = "arn:aws:secretsmanager:ap-southeast-1:123456789012:secret:rds!cluster-example-AbCdEf"
        ecr_repository_url    = "123456789012.dkr.ecr.ap-southeast-1.amazonaws.com/g4t1-crm-prod"
        textract_topic_arn    = "arn:aws:sns:ap-southeast-1:123456789012:AmazonTextract-g4t1-crm-prod"
        textract_role_arn     = "arn:aws:iam::123456789012:role/g4t1-crm-prod-textract-sns"
        alert_topic_arn       = "arn:aws:sns:ap-southeast-1:123456789012:g4t1-crm-prod-alerts"
        ses_identity_arn      = "arn:aws:ses:ap-southeast-1:123456789012:identity/crm.example.test"
        ses_configuration_set = "g4t1-crm-prod"
        queue_urls = {
          ingestion            = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-ingestion"
          "mime-q"             = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-mime-q"
          "audio-q"            = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-audio-q"
          "audio-result-q"     = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-audio-result-q"
          "ai-q"               = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-ai-q"
          "reminder-q"         = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-reminder-q"
          "doc-q"              = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-doc-q"
          "doc-result-q"       = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-doc-result-q"
          "kyc-q"              = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-kyc-q"
          "notify-q"           = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-notify-q"
          "feedback-q"         = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-feedback-q"
          "auth-q"             = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-auth-q"
          "audit-q"            = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-audit-q"
          "dlq-ingestion"      = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-ingestion"
          "dlq-mime-q"         = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-mime-q"
          "dlq-audio-q"        = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-audio-q"
          "dlq-audio-result-q" = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-audio-result-q"
          "dlq-ai-q"           = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-ai-q"
          "dlq-reminder-q"     = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-reminder-q"
          "dlq-doc-q"          = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-doc-q"
          "dlq-doc-result-q"   = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-doc-result-q"
          "dlq-kyc-q"          = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-kyc-q"
          "dlq-notify-q"       = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-notify-q"
          "dlq-feedback-q"     = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-feedback-q"
          "dlq-auth-q"         = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-auth-q"
          "dlq-audit-q"        = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-audit-q"
          "capture-failure"    = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-capture-failure"
          "target-failure"     = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-target-failure"
          "schedule-failure"   = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-schedule-failure"
        }
        backend_env = {
          core = {
            APP_ENV              = "aws"
            AWS_ADAPTERS_ENABLED = "1"
            AURORA_CLUSTER_ARN   = "arn:aws:rds:ap-southeast-1:123456789012:cluster:g4t1-crm-prod"
          }
        }
        proposed_env = {
          buckets = {
            AWS_BUCKET_SPA        = "g4t1-crm-prod-spa-123456789012"
            AWS_BUCKET_SOURCE_S3  = "g4t1-crm-prod-source-s3-123456789012"
            AWS_BUCKET_RAW        = "g4t1-crm-prod-raw-123456789012"
            AWS_BUCKET_QUARANTINE = "g4t1-crm-prod-quarantine-123456789012"
            AWS_BUCKET_MIME       = "g4t1-crm-prod-mime-123456789012"
            AWS_BUCKET_AUDIO      = "g4t1-crm-prod-audio-123456789012"
            AWS_BUCKET_TRANSCRIPT = "g4t1-crm-prod-transcript-123456789012"
            AWS_BUCKET_EVIDENCE   = "g4t1-crm-prod-evidence-123456789012"
            AWS_BUCKET_TRAIL_S3   = "g4t1-crm-prod-trail-s3-123456789012"
            AWS_BUCKET_AUDIT_S3   = "g4t1-crm-prod-audit-s3-123456789012"
            AWS_BUCKET_ARTIFACTS  = "g4t1-crm-prod-artifacts-123456789012"
          }
          queues = {
            AWS_QUEUE_URL_INGESTION          = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-ingestion"
            AWS_QUEUE_URL_MIME_Q             = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-mime-q"
            AWS_QUEUE_URL_AUDIO_Q            = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-audio-q"
            AWS_QUEUE_URL_AUDIO_RESULT_Q     = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-audio-result-q"
            AWS_QUEUE_URL_AI_Q               = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-ai-q"
            AWS_QUEUE_URL_REMINDER_Q         = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-reminder-q"
            AWS_QUEUE_URL_DOC_Q              = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-doc-q"
            AWS_QUEUE_URL_DOC_RESULT_Q       = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-doc-result-q"
            AWS_QUEUE_URL_KYC_Q              = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-kyc-q"
            AWS_QUEUE_URL_NOTIFY_Q           = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-notify-q"
            AWS_QUEUE_URL_FEEDBACK_Q         = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-feedback-q"
            AWS_QUEUE_URL_AUTH_Q             = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-auth-q"
            AWS_QUEUE_URL_AUDIT_Q            = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-audit-q"
            AWS_QUEUE_URL_DLQ_INGESTION      = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-ingestion"
            AWS_QUEUE_URL_DLQ_MIME_Q         = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-mime-q"
            AWS_QUEUE_URL_DLQ_AUDIO_Q        = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-audio-q"
            AWS_QUEUE_URL_DLQ_AUDIO_RESULT_Q = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-audio-result-q"
            AWS_QUEUE_URL_DLQ_AI_Q           = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-ai-q"
            AWS_QUEUE_URL_DLQ_REMINDER_Q     = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-reminder-q"
            AWS_QUEUE_URL_DLQ_DOC_Q          = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-doc-q"
            AWS_QUEUE_URL_DLQ_DOC_RESULT_Q   = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-doc-result-q"
            AWS_QUEUE_URL_DLQ_KYC_Q          = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-kyc-q"
            AWS_QUEUE_URL_DLQ_NOTIFY_Q       = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-notify-q"
            AWS_QUEUE_URL_DLQ_FEEDBACK_Q     = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-feedback-q"
            AWS_QUEUE_URL_DLQ_AUTH_Q         = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-auth-q"
            AWS_QUEUE_URL_DLQ_AUDIT_Q        = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-audit-q"
            AWS_QUEUE_URL_CAPTURE_FAILURE    = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-capture-failure"
            AWS_QUEUE_URL_TARGET_FAILURE     = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-target-failure"
            AWS_QUEUE_URL_SCHEDULE_FAILURE   = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-schedule-failure"
          }
        }
      }
    }
  }
}

variables {
  # Isolate unrelated audio intake/publication in this mail suite, including when
  # loading a real profile file to verify its queue-map composition.
  transcribe_intake_enabled      = false
  transcribe_publication_enabled = null
  environment                    = "prod"
  owner                          = "team-g4-t1"
  allowed_account_id             = "123456789012"
  domain_name                    = "crm.example.test"
  foundation_state = {
    bucket = "example-state-bucket"
    key    = "g4t1-crm/foundation/terraform.tfstate"
    region = "ap-southeast-1"
  }
  enabled_slices = ["core-audit", "imports", "channels", "documents-audio", "ai", "reminders-kyc-notify"]
  # Placeholder: the ai slice needs a model ARN (variables.tofu enabled_slices validation).
  bedrock_model_arn = "arn:aws:bedrock:ap-southeast-1::foundation-model/example.model-v1:0"
  image_digests = {
    core              = "sha256:0000000000000000000000000000000000000000000000000000000000000000"
    publisher         = "sha256:0000000000000000000000000000000000000000000000000000000000000000"
    capture           = "sha256:0000000000000000000000000000000000000000000000000000000000000000"
    "audit-writer"    = "sha256:0000000000000000000000000000000000000000000000000000000000000000"
    "auth-worker"     = "sha256:0000000000000000000000000000000000000000000000000000000000000000"
    manifest          = "sha256:0000000000000000000000000000000000000000000000000000000000000000"
    fetch             = "sha256:0000000000000000000000000000000000000000000000000000000000000000"
    processor         = "sha256:0000000000000000000000000000000000000000000000000000000000000000"
    "email-adapter"   = "sha256:0000000000000000000000000000000000000000000000000000000000000000"
    "wa-adapter"      = "sha256:0000000000000000000000000000000000000000000000000000000000000000"
    "audio-start"     = "sha256:0000000000000000000000000000000000000000000000000000000000000000"
    "audio-result"    = "sha256:0000000000000000000000000000000000000000000000000000000000000000"
    "doc-start"       = "sha256:0000000000000000000000000000000000000000000000000000000000000000"
    "doc-result"      = "sha256:0000000000000000000000000000000000000000000000000000000000000000"
    "ai-worker"       = "sha256:0000000000000000000000000000000000000000000000000000000000000000"
    "reminder-due"    = "sha256:0000000000000000000000000000000000000000000000000000000000000000"
    "reminder-worker" = "sha256:0000000000000000000000000000000000000000000000000000000000000000"
    "due-sweep"       = "sha256:0000000000000000000000000000000000000000000000000000000000000000"
    "kyc-worker"      = "sha256:0000000000000000000000000000000000000000000000000000000000000000"
    "notify-worker"   = "sha256:0000000000000000000000000000000000000000000000000000000000000000"
    "feedback-worker" = "sha256:0000000000000000000000000000000000000000000000000000000000000000"
  }
}


run "email_capability_stays_off_until_operator_publication" {
  command = plan
  variables { event_sources_enabled = true }
  assert {
    condition     = local.function_env["core"]["EMAIL_INTAKE_AVAILABLE"] == "0" && local.function_env["core"]["EMAIL_INTAKE_ADDRESS"] == "" && local.function_env["notify-worker"]["SES_REPLY_TO_ADDRESS"] == ""
    error_message = "Provisioned mail does not silently publish an address or change notification replies."
  }
}

run "active_audio_profile_preserves_mail_and_other_queue_pauses" {
  command = plan
  variables {
    event_sources_enabled                   = true
    event_source_state_overrides            = { "mime-q" = false, "auth-q" = false, "audio-q" = false }
    transcribe_event_source_state_overrides = { "audio-q" = true, "audio-result-q" = true }
  }
  assert {
    condition     = !aws_lambda_event_source_mapping.this["mime-q"].enabled && !aws_lambda_event_source_mapping.this["auth-q"].enabled && aws_lambda_event_source_mapping.this["ingestion"].enabled && aws_lambda_event_source_mapping.this["audio-q"].enabled && aws_lambda_event_source_mapping.this["audio-result-q"].enabled
    error_message = "Active audio keeps its two queues on while preserving the operator's mail/other pauses and master fallback."
  }
  assert {
    condition     = var.transcribe_event_source_state_overrides["audio-q"] && strcontains(file("transcribe-active.tfvars.example"), "\ntranscribe_event_source_state_overrides = {") && !strcontains(file("transcribe-active.tfvars.example"), "\nevent_source_state_overrides = {")
    error_message = "The actual active profile must use the audio-only input, not replace the operator map."
  }
}

run "staged_audio_profile_preserves_mail_pause_and_other_queue_settings" {
  command = plan
  variables {
    event_sources_enabled                   = true
    event_source_state_overrides            = { "mime-q" = false, "audio-q" = true }
    transcribe_event_source_state_overrides = { "audio-q" = false, "audio-result-q" = false }
  }
  assert {
    condition     = !aws_lambda_event_source_mapping.this["mime-q"].enabled && !aws_lambda_event_source_mapping.this["audio-q"].enabled && !aws_lambda_event_source_mapping.this["audio-result-q"].enabled && aws_lambda_event_source_mapping.this["ingestion"].enabled
    error_message = "Staged audio pauses its two queues, retaining the mail pause and unrelated master fallback."
  }
  assert {
    condition     = !var.transcribe_event_source_state_overrides["audio-q"] && strcontains(file("transcribe-staged.tfvars.example"), "\ntranscribe_event_source_state_overrides = {") && !strcontains(file("transcribe-staged.tfvars.example"), "\nevent_source_state_overrides = {")
    error_message = "The actual staged profile must use the audio-only input, not replace the operator map."
  }
}

run "audio_profile_cannot_publish_a_paused_mail_consumer" {
  command = plan
  variables {
    email_intake_available                  = true
    event_sources_enabled                   = true
    event_source_state_overrides            = { "mime-q" = false }
    transcribe_event_source_state_overrides = { "audio-q" = true, "audio-result-q" = true }
  }
  expect_failures = [output.email_intake]
}

run "audio_profile_cannot_override_other_consumers" {
  command = plan
  variables {
    transcribe_event_source_state_overrides = { "mime-q" = true }
  }
  expect_failures = [var.transcribe_event_source_state_overrides]
}

run "email_publication_uses_only_foundation_shared_address" {
  command = plan
  variables {
    event_sources_enabled  = true
    email_intake_available = true
  }
  assert {
    condition     = local.function_env["core"]["EMAIL_INTAKE_AVAILABLE"] == "1" && local.function_env["core"]["EMAIL_INTAKE_ADDRESS"] == "crm@inbox.crm.example.test" && local.function_env["notify-worker"]["SES_REPLY_TO_ADDRESS"] == "crm@inbox.crm.example.test" && output.email_intake.available
    error_message = "Core and the notification worker receive the same exact foundation address only when available."
  }
  assert {
    condition     = alltrue([for fn, env in local.function_env : fn == "core" || (!contains(keys(env), "EMAIL_INTAKE_AVAILABLE") && !contains(keys(env), "EMAIL_INTAKE_ADDRESS"))]) && alltrue([for fn, env in local.function_env : fn == "notify-worker" || !contains(keys(env), "SES_REPLY_TO_ADDRESS")])
    error_message = "Email capability and Reply-To settings are confined to their actual consumers."
  }
  assert {
    condition     = aws_lambda_event_source_mapping.this["audit-q"].enabled && aws_lambda_event_source_mapping.this["mime-q"].enabled && local.function_env["core"]["TRANSCRIBE_INTAKE_ENABLED"] == "0" && local.function_env["core"]["TEXTRACT_INTAKE_ENABLED"] == "0"
    error_message = "Email publication preserves existing intake and queue settings."
  }
}

run "email_publication_refuses_a_paused_mapping" {
  command = plan
  variables {
    event_sources_enabled        = true
    event_source_state_overrides = { "mime-q" = false }
    email_intake_available       = true
  }
  expect_failures = [output.email_intake]
}

run "email_publication_accepts_the_existing_per_queue_override" {
  command = plan
  variables {
    event_sources_enabled        = false
    event_source_state_overrides = { "mime-q" = true }
    email_intake_available       = true
  }
  assert {
    condition     = aws_lambda_event_source_mapping.this["mime-q"].enabled && !aws_lambda_event_source_mapping.this["audit-q"].enabled && output.email_intake.available
    error_message = "Email uses the existing per-queue override without changing other mappings."
  }
}

run "email_publication_requires_the_deployed_adapter" {
  command = plan
  variables {
    enabled_slices         = ["core-audit", "reminders-kyc-notify"]
    event_sources_enabled  = true
    email_intake_available = true
  }
  expect_failures = [output.email_intake]
}

run "email_publication_refuses_paused_foundation_receipt" {
  command = plan
  variables {
    event_sources_enabled  = true
    email_intake_available = true
  }
  override_data {
    target = data.terraform_remote_state.foundation
    values = {
      outputs = {
        stack = {
          inbound_email         = { provisioned = true, accepting = false, address = "crm@inbox.crm.example.test" }
          zone_id               = "Z0000000000000000000"
          cert_arn_cloudfront   = "arn:aws:acm:us-east-1:123456789012:certificate/00000000-0000-0000-0000-000000000001"
          cert_arn_api          = "arn:aws:acm:ap-southeast-1:123456789012:certificate/00000000-0000-0000-0000-000000000002"
          cognito_user_pool_arn = "arn:aws:cognito-idp:ap-southeast-1:123456789012:userpool/ap-southeast-1_example"
          cognito_client_id     = "exampleclientid"
          kms_key_arn           = "arn:aws:kms:ap-southeast-1:123456789012:key/00000000-0000-0000-0000-000000000003"
          aurora_cluster_arn    = "arn:aws:rds:ap-southeast-1:123456789012:cluster:g4t1-crm-prod"
          aurora_secret_arn     = "arn:aws:secretsmanager:ap-southeast-1:123456789012:secret:rds!cluster-example-AbCdEf"
          ecr_repository_url    = "123456789012.dkr.ecr.ap-southeast-1.amazonaws.com/g4t1-crm-prod"
          textract_topic_arn    = "arn:aws:sns:ap-southeast-1:123456789012:AmazonTextract-g4t1-crm-prod"
          textract_role_arn     = "arn:aws:iam::123456789012:role/g4t1-crm-prod-textract-sns"
          alert_topic_arn       = "arn:aws:sns:ap-southeast-1:123456789012:g4t1-crm-prod-alerts"
          ses_identity_arn      = "arn:aws:ses:ap-southeast-1:123456789012:identity/crm.example.test"
          ses_configuration_set = "g4t1-crm-prod"
          queue_urls = {
            ingestion            = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-ingestion"
            "mime-q"             = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-mime-q"
            "audio-q"            = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-audio-q"
            "audio-result-q"     = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-audio-result-q"
            "ai-q"               = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-ai-q"
            "reminder-q"         = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-reminder-q"
            "doc-q"              = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-doc-q"
            "doc-result-q"       = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-doc-result-q"
            "kyc-q"              = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-kyc-q"
            "notify-q"           = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-notify-q"
            "feedback-q"         = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-feedback-q"
            "auth-q"             = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-auth-q"
            "audit-q"            = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-audit-q"
            "dlq-ingestion"      = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-ingestion"
            "dlq-mime-q"         = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-mime-q"
            "dlq-audio-q"        = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-audio-q"
            "dlq-audio-result-q" = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-audio-result-q"
            "dlq-ai-q"           = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-ai-q"
            "dlq-reminder-q"     = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-reminder-q"
            "dlq-doc-q"          = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-doc-q"
            "dlq-doc-result-q"   = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-doc-result-q"
            "dlq-kyc-q"          = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-kyc-q"
            "dlq-notify-q"       = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-notify-q"
            "dlq-feedback-q"     = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-feedback-q"
            "dlq-auth-q"         = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-auth-q"
            "dlq-audit-q"        = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-audit-q"
            "capture-failure"    = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-capture-failure"
            "target-failure"     = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-target-failure"
            "schedule-failure"   = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-schedule-failure"
          }
          backend_env = {
            core = {
              APP_ENV              = "aws"
              AWS_ADAPTERS_ENABLED = "1"
              AURORA_CLUSTER_ARN   = "arn:aws:rds:ap-southeast-1:123456789012:cluster:g4t1-crm-prod"
            }
          }
          proposed_env = {
            buckets = {
              AWS_BUCKET_SPA        = "g4t1-crm-prod-spa-123456789012"
              AWS_BUCKET_SOURCE_S3  = "g4t1-crm-prod-source-s3-123456789012"
              AWS_BUCKET_RAW        = "g4t1-crm-prod-raw-123456789012"
              AWS_BUCKET_QUARANTINE = "g4t1-crm-prod-quarantine-123456789012"
              AWS_BUCKET_MIME       = "g4t1-crm-prod-mime-123456789012"
              AWS_BUCKET_AUDIO      = "g4t1-crm-prod-audio-123456789012"
              AWS_BUCKET_TRANSCRIPT = "g4t1-crm-prod-transcript-123456789012"
              AWS_BUCKET_EVIDENCE   = "g4t1-crm-prod-evidence-123456789012"
              AWS_BUCKET_TRAIL_S3   = "g4t1-crm-prod-trail-s3-123456789012"
              AWS_BUCKET_AUDIT_S3   = "g4t1-crm-prod-audit-s3-123456789012"
              AWS_BUCKET_ARTIFACTS  = "g4t1-crm-prod-artifacts-123456789012"
            }
            queues = {
              AWS_QUEUE_URL_INGESTION          = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-ingestion"
              AWS_QUEUE_URL_MIME_Q             = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-mime-q"
              AWS_QUEUE_URL_AUDIO_Q            = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-audio-q"
              AWS_QUEUE_URL_AUDIO_RESULT_Q     = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-audio-result-q"
              AWS_QUEUE_URL_AI_Q               = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-ai-q"
              AWS_QUEUE_URL_REMINDER_Q         = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-reminder-q"
              AWS_QUEUE_URL_DOC_Q              = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-doc-q"
              AWS_QUEUE_URL_DOC_RESULT_Q       = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-doc-result-q"
              AWS_QUEUE_URL_KYC_Q              = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-kyc-q"
              AWS_QUEUE_URL_NOTIFY_Q           = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-notify-q"
              AWS_QUEUE_URL_FEEDBACK_Q         = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-feedback-q"
              AWS_QUEUE_URL_AUTH_Q             = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-auth-q"
              AWS_QUEUE_URL_AUDIT_Q            = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-audit-q"
              AWS_QUEUE_URL_DLQ_INGESTION      = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-ingestion"
              AWS_QUEUE_URL_DLQ_MIME_Q         = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-mime-q"
              AWS_QUEUE_URL_DLQ_AUDIO_Q        = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-audio-q"
              AWS_QUEUE_URL_DLQ_AUDIO_RESULT_Q = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-audio-result-q"
              AWS_QUEUE_URL_DLQ_AI_Q           = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-ai-q"
              AWS_QUEUE_URL_DLQ_REMINDER_Q     = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-reminder-q"
              AWS_QUEUE_URL_DLQ_DOC_Q          = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-doc-q"
              AWS_QUEUE_URL_DLQ_DOC_RESULT_Q   = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-doc-result-q"
              AWS_QUEUE_URL_DLQ_KYC_Q          = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-kyc-q"
              AWS_QUEUE_URL_DLQ_NOTIFY_Q       = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-notify-q"
              AWS_QUEUE_URL_DLQ_FEEDBACK_Q     = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-feedback-q"
              AWS_QUEUE_URL_DLQ_AUTH_Q         = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-auth-q"
              AWS_QUEUE_URL_DLQ_AUDIT_Q        = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-dlq-audit-q"
              AWS_QUEUE_URL_CAPTURE_FAILURE    = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-capture-failure"
              AWS_QUEUE_URL_TARGET_FAILURE     = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-target-failure"
              AWS_QUEUE_URL_SCHEDULE_FAILURE   = "https://sqs.ap-southeast-1.amazonaws.com/123456789012/g4t1-crm-prod-schedule-failure"
            }
          }
        }
      }
    }
  }
  expect_failures = [output.email_intake]
}
