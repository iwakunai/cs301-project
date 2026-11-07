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
  environment        = "prod"
  owner              = "team-g4-t1"
  allowed_account_id = "123456789012"
  domain_name        = "crm.example.test"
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

run "nothing_is_deployed_by_default" {
  command = plan

  variables {
    enabled_slices = []
  }

  assert {
    condition     = length(module.function) == 0 && length(aws_iam_role.this) == 0
    error_message = "With no enabled slices no function or role exists."
  }
}

# default_tags on the provider applies local.tags to every taggable resource, roles included;
# tags_all is not known to a mock plan, so the tag set itself is what the test can check.
run "default_tags_carry_the_g4t1_tag" {
  command = plan

  assert {
    condition     = local.tags["g4t1"] == var.project
    error_message = "The g4t1 tag carries the project name."
  }
}

run "twenty_one_image_functions_outside_the_vpc" {
  command = plan

  assert {
    condition     = length(module.function) == 21
    error_message = "All 21 Lambda deployments exist when every slice is enabled."
  }

  assert {
    condition = alltrue([for f in module.function :
      f.package_type == "Image" && strcontains(f.image_uri, "@sha256:") && f.in_vpc == false
    ])
    error_message = "Functions are digest-pinned container images and run outside the VPC."
  }

  assert {
    condition     = length(distinct([for r in aws_iam_role.this : r.name])) == 21
    error_message = "One role per function."
  }
}

run "image_reference_must_be_a_digest" {
  command = plan

  variables {
    image_digests = {
      core = "latest"
    }
  }

  expect_failures = [var.image_digests]
}

run "slice_names_must_exist" {
  command = plan

  variables {
    enabled_slices = ["no-such-slice"]
  }

  expect_failures = [var.enabled_slices]
}

run "no_wildcard_actions_and_wildcard_resources_only_where_unavoidable" {
  command = plan

  assert {
    condition = alltrue([for fn, p in aws_iam_role_policy.this :
      alltrue([for s in jsondecode(p.policy).Statement :
        !contains(s.Action, "*") && alltrue([for a in s.Action : !endswith(a, ":*")])
      ])
    ])
    error_message = "No service-wide or global wildcard actions."
  }

  assert {
    condition = alltrue([for fn, p in aws_iam_role_policy.this :
      alltrue([for s in jsondecode(p.policy).Statement :
        !contains(s.Resource, "*") || alltrue([for a in s.Action : contains(["textract:StartDocumentAnalysis", "textract:GetDocumentAnalysis"], a)])
      ])
    ])
    error_message = "Resource '*' is allowed only for Textract async calls, which have no resource-level permissions."
  }
}

run "only_the_manifest_function_lacks_crm_database_access" {
  command = plan

  assert {
    condition = alltrue([for fn, p in aws_iam_role_policy.this :
      anytrue([for s in jsondecode(p.policy).Statement : contains(s.Action, "rds-data:ExecuteStatement")]) == (fn != "manifest")
    ])
    error_message = "Every function except the independent manifest function may use the Data API."
  }
}

run "only_audio_start_can_write_processing_input" {
  command = plan

  assert {
    condition = alltrue([for fn, p in aws_iam_role_policy.this :
      anytrue([for s in jsondecode(p.policy).Statement :
        contains(s.Action, "s3:PutObject") && anytrue([for r in s.Resource :
          contains(["arn:aws:s3:::g4t1-crm-prod-audio-123456789012/processing/*", "arn:aws:s3:::g4t1-crm-prod-audio-123456789012/*"], r)
        ])
      ]) == (fn == "audio-start")
    ])
    error_message = "Only Audio Start may write audio/processing (the bucket policy denies everyone else too)."
  }
}

run "only_audit_capture_is_invocable" {
  command = plan

  assert {
    condition = alltrue([for fn, p in aws_iam_role_policy.this :
      alltrue([for s in jsondecode(p.policy).Statement :
        !contains(s.Action, "lambda:InvokeFunction") || s.Resource == ["arn:aws:lambda:ap-southeast-1:123456789012:function:g4t1-crm-prod-capture"]
      ])
    ])
    error_message = "The only invocable function is Audit Capture; Audit Writer is queue-driven only."
  }

  assert {
    condition     = anytrue([for s in jsondecode(aws_iam_role_policy.this["core"].policy).Statement : contains(s.Action, "lambda:InvokeFunction")])
    error_message = "Core dispatches independent audit capture after its outcomes."
  }

  assert {
    condition     = !anytrue([for s in jsondecode(aws_iam_role_policy.this["publisher"].policy).Statement : contains(s.Action, "lambda:InvokeFunction")])
    error_message = "The publisher does not invoke functions."
  }
}

run "channel_adapters_reach_only_their_prefixes" {
  command = plan

  assert {
    condition = toset(flatten([for s in jsondecode(aws_iam_role_policy.this["email-adapter"].policy).Statement : s.Resource if contains(s.Action, "s3:PutObject")])) == toset([
      "arn:aws:s3:::g4t1-crm-prod-evidence-123456789012/originals/*",
      "arn:aws:s3:::g4t1-crm-prod-audio-123456789012/audio/*",
    ])
    error_message = "email-adapter writes attachments only to B08 originals/ and B06 audio/ (never processing/ or B05)."
  }

  assert {
    condition     = contains(flatten([for s in jsondecode(aws_iam_role_policy.this["email-adapter"].policy).Statement : s.Resource if contains(s.Action, "s3:GetObjectVersion")]), "arn:aws:s3:::g4t1-crm-prod-mime-123456789012/raw/*")
    error_message = "email-adapter reads received MIME from B05 raw/."
  }

  assert {
    condition     = !anytrue([for s in jsondecode(aws_iam_role_policy.this["wa-adapter"].policy).Statement : anytrue([for a in s.Action : startswith(a, "s3:")])])
    error_message = "wa-adapter has no bucket access (media is refused in this slice)."
  }
}

run "each_queue_has_exactly_one_consumer_role" {
  command = plan

  assert {
    condition = alltrue([for q, c in module.manifest.work_queues :
      alltrue([for fn, p in aws_iam_role_policy.this :
        anytrue([for s in jsondecode(p.policy).Statement :
          contains(s.Action, "sqs:ReceiveMessage") && contains(s.Resource, "arn:aws:sqs:ap-southeast-1:123456789012:g4t1-crm-prod-${q}")
        ]) == (fn == c.consumer)
      ])
    ])
    error_message = "Only the manifest-declared consumer can receive from each work queue."
  }
}

run "bucket_access_comes_with_key_access_and_secret_values_stay_references" {
  command = plan

  assert {
    condition = alltrue([for fn in ["core", "audio-start", "audio-result", "audit-writer"] :
      anytrue([for s in jsondecode(aws_iam_role_policy.this[fn].policy).Statement : contains(s.Action, "kms:Decrypt")])
    ])
    error_message = "Functions that read encrypted buckets can decrypt with the bucket key."
  }

  assert {
    condition = alltrue([for fn, f in module.function :
      alltrue([for k, v in f.environment_variables :
        !strcontains(upper(k), "PASSWORD") && !strcontains(upper(k), "TOKEN") &&
        (!(strcontains(upper(k), "SECRET") || strcontains(upper(k), "KEY")) || endswith(k, "_ARN") || endswith(k, "_ID") || endswith(k, "_NAME"))
      ])
    ])
    error_message = "Environment variables carry references (ARNs, IDs, names), never secret values."
  }

  assert {
    condition     = alltrue([for fn, f in module.function : !contains(keys(f.environment_variables), "AWS_REGION")])
    error_message = "AWS_REGION is reserved by Lambda."
  }
}

run "queue_triggers_report_batch_failures_and_start_disabled" {
  command = plan

  assert {
    condition     = length(aws_lambda_event_source_mapping.this) == 13
    error_message = "One mapping per work queue when every slice is enabled."
  }

  assert {
    condition = alltrue([for m in aws_lambda_event_source_mapping.this :
      m.function_response_types == toset(["ReportBatchItemFailures"]) && m.batch_size >= 1 && m.batch_size <= 10
    ])
    error_message = "Partial batch responses on, bounded batch sizes."
  }

  assert {
    condition     = alltrue([for m in aws_lambda_event_source_mapping.this : m.enabled == false])
    error_message = "Mappings ship disabled until event_sources_enabled is set."
  }

  assert {
    condition     = aws_lambda_event_source_mapping.this["audit-q"].function_name == "g4t1-crm-prod-audit-writer" && aws_lambda_event_source_mapping.this["audit-q"].event_source_arn == "arn:aws:sqs:ap-southeast-1:123456789012:g4t1-crm-prod-audit-q"
    error_message = "Each queue triggers its manifest-declared consumer."
  }
}

run "event_sources_can_be_switched_on_explicitly" {
  command = plan

  variables {
    event_sources_enabled = true
  }

  assert {
    condition     = alltrue([for key, m in aws_lambda_event_source_mapping.this : m.enabled == !contains(["doc-q", "doc-result-q"], key)])
    error_message = "The global switch enables existing mappings but preserves the explicit document processing gate."
  }
}

run "audit_capture_failures_go_to_the_failure_queue" {
  command = plan

  assert {
    condition     = one(aws_lambda_function_event_invoke_config.capture[0].destination_config).on_failure[0].destination == "arn:aws:sqs:ap-southeast-1:123456789012:g4t1-crm-prod-capture-failure"
    error_message = "Asynchronous capture failures land in the capture-failure queue."
  }
}

run "ten_schedules_all_disabled_with_fixed_payloads" {
  command = plan

  assert {
    condition     = length(aws_scheduler_schedule.this) == 10
    error_message = "Ten schedule responsibilities."
  }

  assert {
    condition     = alltrue([for s in aws_scheduler_schedule.this : s.state == "DISABLED"])
    error_message = "Schedules ship DISABLED."
  }

  assert {
    condition = alltrue([for k, s in aws_scheduler_schedule.this :
      one(s.target).input == jsonencode(module.manifest.schedules[k].payload) &&
      one(s.target).arn == module.manifest.function_arns[module.manifest.schedules[k].target] &&
      one(one(s.target).dead_letter_config).arn == "arn:aws:sqs:ap-southeast-1:123456789012:g4t1-crm-prod-schedule-failure"
    ])
    error_message = "Payloads are fixed by the manifest, targets are exact functions, failures dead-letter."
  }

  assert {
    condition     = aws_scheduler_schedule.this["lifecycle-repair"].schedule_expression_timezone == "Asia/Singapore"
    error_message = "Calendar-day schedules use the Singapore day."
  }

  assert {
    condition     = jsondecode(aws_scheduler_schedule.this["lifecycle-repair"].target[0].input).mode == "LIFECYCLE_REPAIR"
    error_message = "The privileged lifecycle mode comes from the schedule, never an HTTP body."
  }
}

run "schedules_can_be_enabled_explicitly" {
  command = plan

  variables {
    schedules_enabled = true
  }

  assert {
    condition     = alltrue([for key, s in aws_scheduler_schedule.this : s.state == (contains(["doc-start-repair", "doc-result-repair"], key) ? "DISABLED" : "ENABLED")])
    error_message = "The global schedule switch preserves the explicit document processing gate."
  }
}

run "scheduler_role_can_invoke_only_the_ten_targets" {
  command = plan

  assert {
    condition = toset(flatten([for s in jsondecode(aws_iam_role_policy.scheduler[0].policy).Statement : s.Resource if contains(s.Action, "lambda:InvokeFunction")])) == toset([
      for t in distinct([for s in module.manifest.schedules : s.target]) : module.manifest.function_arns[t]
    ])
    error_message = "The scheduler role may invoke exactly the scheduled functions."
  }

  assert {
    condition     = jsondecode(aws_iam_role.scheduler[0].assume_role_policy).Statement[0].Principal.Service == "scheduler.amazonaws.com"
    error_message = "Only EventBridge Scheduler assumes the scheduler role."
  }
}

run "only_deployed_slices_get_triggers_and_schedules" {
  command = plan

  variables {
    enabled_slices = ["core-audit"]
  }

  assert {
    condition     = toset(keys(aws_lambda_event_source_mapping.this)) == toset(["audit-q", "auth-q"])
    error_message = "Only core-audit consumers get queue triggers."
  }

  assert {
    condition     = toset(keys(aws_scheduler_schedule.this)) == toset(["outbox-publish", "audit-repair", "lifecycle-repair"])
    error_message = "Only schedules targeting deployed functions exist."
  }
}

run "crm_api_authorizes_everything_except_health_and_the_signed_webhook" {
  command = plan

  assert {
    condition = alltrue([for k, m in aws_api_gateway_method.crm :
      contains(["health", "whatsapp"], k) || toset(m.authorization_scopes) == toset(["openid", "aws.cognito.signin.user.admin"])
    ])
    error_message = "Protected routes accept hosted and direct-SDK access tokens during rollout; no ID-token-only authorization."
  }

  assert {
    condition = alltrue([for k, m in aws_api_gateway_method.crm :
      m.authorization == (contains(["health", "whatsapp"], k) ? "NONE" : "COGNITO_USER_POOLS")
    ])
    error_message = "Cognito authorizer on every route except /health and the HMAC-verified webhook."
  }

  assert {
    condition     = toset(keys(aws_api_gateway_method.crm)) == toset(["proxy", "health", "whatsapp"])
    error_message = "Catch-all, health and WhatsApp webhook routes."
  }

  assert {
    condition     = aws_api_gateway_integration.crm["whatsapp"].uri == "arn:aws:apigateway:ap-southeast-1:lambda:path/2015-03-31/functions/${module.manifest.function_arns["wa-adapter"]}/invocations"
    error_message = "The webhook route invokes the WhatsApp adapter, not Core."
  }

  assert {
    condition     = aws_api_gateway_domain_name.crm[0].security_policy == "TLS_1_2"
    error_message = "TLS 1.2 minimum on the API domain."
  }
}

run "source_api_requires_sigv4" {
  command = plan

  assert {
    condition     = aws_apigatewayv2_route.source[0].authorization_type == "AWS_IAM"
    error_message = "The independent source API uses IAM (SigV4), never public access."
  }

  assert {
    condition     = length(aws_iam_role_policy.fetch_source_api) == 1
    error_message = "Only the fetch role is granted execute-api access to the source API."
  }
}

run "apis_may_only_be_invoked_by_api_gateway_for_three_functions" {
  command = plan

  assert {
    condition     = toset(keys(aws_lambda_permission.api)) == toset(["core", "wa-adapter", "manifest"])
    error_message = "Only Core, the WhatsApp adapter and the manifest function have API Gateway invoke permission."
  }

  assert {
    condition     = alltrue([for p in aws_lambda_permission.api : p.principal == "apigateway.amazonaws.com"])
    error_message = "API Gateway is the only invoking principal."
  }
}

run "apis_absent_when_their_functions_are_not_deployed" {
  command = plan

  variables {
    enabled_slices = ["reminders-kyc-notify"]
  }

  assert {
    condition     = length(aws_api_gateway_method.crm) == 0 && length(aws_apigatewayv2_api.source) == 0
    error_message = "No API without its integration functions."
  }
}

run "reserved_concurrency_is_unset_by_default" {
  command = plan

  assert {
    condition     = alltrue([for f in module.function : f.reserved_concurrent_executions == null])
    error_message = "No reserved concurrency until the account quota allows it."
  }
}

run "reserved_concurrency_applies_only_where_requested" {
  command = plan

  variables {
    reserved_concurrency = { core = 5 }
  }

  assert {
    condition     = module.function["core"].reserved_concurrent_executions == 5 && module.function["publisher"].reserved_concurrent_executions == null
    error_message = "Reserved concurrency follows the variable per function."
  }
}

run "one_distribution_one_oac_https_only" {
  command = plan

  assert {
    condition     = aws_cloudfront_origin_access_control.spa.signing_behavior == "always" && aws_cloudfront_origin_access_control.spa.origin_access_control_origin_type == "s3"
    error_message = "One S3 OAC that always signs requests."
  }

  assert {
    condition     = aws_cloudfront_distribution.this.aliases == toset(["crm.example.test"])
    error_message = "The distribution answers on the SPA host."
  }

  assert {
    condition     = one(aws_cloudfront_distribution.this.default_cache_behavior).viewer_protocol_policy == "redirect-to-https" && alltrue([for b in aws_cloudfront_distribution.this.ordered_cache_behavior : b.viewer_protocol_policy == "https-only"])
    error_message = "Redirect browsers to HTTPS and refuse plain HTTP on the API path."
  }

  assert {
    condition     = one(aws_cloudfront_distribution.this.viewer_certificate).minimum_protocol_version == "TLSv1.2_2021" && one(aws_cloudfront_distribution.this.viewer_certificate).ssl_support_method == "sni-only"
    error_message = "TLS 1.2 minimum with SNI."
  }
}

run "api_errors_are_not_rewritten_to_the_spa" {
  command = plan

  assert {
    condition     = length(aws_cloudfront_distribution.this.custom_error_response) == 0
    error_message = "Distribution-wide error rewriting would turn API 403/404 responses into index.html."
  }

  assert {
    condition     = length(one(aws_cloudfront_distribution.this.default_cache_behavior).function_association) == 1 && one(one(aws_cloudfront_distribution.this.default_cache_behavior).function_association).event_type == "viewer-request"
    error_message = "SPA routing is a viewer-request function on the default behavior only."
  }

  assert {
    condition     = alltrue([for b in aws_cloudfront_distribution.this.ordered_cache_behavior : length(b.function_association) == 0 && b.path_pattern == "/api/*"])
    error_message = "The API path has no rewrite function."
  }
}

run "edge_key_is_off_by_default" {
  command = plan

  assert {
    condition     = length(aws_cloudfront_origin_request_policy.api) == 0 && alltrue([for b in aws_cloudfront_distribution.this.ordered_cache_behavior : b.origin_request_policy_id == "b689b0a8-53d0-40ab-baf2-68738e2966ac"])
    error_message = "Without an edge key the API path keeps the managed AllViewerExceptHostHeader policy."
  }

  assert {
    condition     = alltrue([for o in aws_cloudfront_distribution.this.origin : length(o.custom_header) == 0])
    error_message = "No origin sends a custom header without an edge key."
  }

  assert {
    condition     = !anytrue([for fn in keys(module.function) : contains(keys(nonsensitive(module.function[fn].environment_variables)), "EDGE_ORIGIN_KEY")])
    error_message = "No function receives an edge key that is not set."
  }
}

run "edge_key_adds_the_header_the_policy_and_core_configuration" {
  command = plan

  variables {
    edge_origin_key = "0123456789abcdefghijklmnopqrstuvwxyzABCD"
  }

  assert {
    condition     = length(aws_cloudfront_origin_request_policy.api) == 1 && one(aws_cloudfront_origin_request_policy.api[0].headers_config).header_behavior == "whitelist"
    error_message = "A custom policy replaces the managed one while the key is set."
  }

  assert {
    condition     = contains(one(one(aws_cloudfront_origin_request_policy.api[0].headers_config).headers).items, "CloudFront-Viewer-Address") && !contains([for h in one(one(aws_cloudfront_origin_request_policy.api[0].headers_config).headers).items : lower(h)], "host")
    error_message = "The policy forwards the viewer address and never Host (API Gateway rejects Host for the alias)."
  }

  assert {
    condition = alltrue([for h in ["Authorization", "Content-Type", "Origin", "X-CSRF-Token", "X-User-Activity", "Idempotency-Key"] :
      contains(one(one(aws_cloudfront_origin_request_policy.api[0].headers_config).headers).items, h)
    ]) && length(one(one(aws_cloudfront_origin_request_policy.api[0].headers_config).headers).items) <= 10
    error_message = "The policy keeps every header the SPA sends and Core reads, within CloudFront's 10 headers per policy."
  }

  assert {
    condition     = [for o in aws_cloudfront_distribution.this.origin : [for h in o.custom_header : h.name] if o.origin_id == "api"] == [["X-CRM-Edge-Key"]] && alltrue([for o in aws_cloudfront_distribution.this.origin : length(o.custom_header) == 0 if o.origin_id == "spa"])
    error_message = "Only the API origin sends the edge key header."
  }

  assert {
    condition     = alltrue([for b in aws_cloudfront_distribution.this.ordered_cache_behavior : b.origin_request_policy_id != "b689b0a8-53d0-40ab-baf2-68738e2966ac"])
    error_message = "The API path uses the custom policy."
  }

  assert {
    condition     = nonsensitive(module.function["core"].environment_variables.EDGE_ORIGIN_KEY == var.edge_origin_key) && !anytrue([for fn in keys(module.function) : contains(keys(nonsensitive(module.function[fn].environment_variables)), "EDGE_ORIGIN_KEY") if fn != "core"])
    error_message = "Only Core receives the key CloudFront sends."
  }
}

run "edge_key_must_be_header_safe" {
  command = plan

  variables {
    edge_origin_key = "too-short"
  }

  expect_failures = [var.edge_origin_key]
}

run "core_gets_the_capture_function_and_nobody_else" {
  command = plan

  assert {
    condition     = module.function["core"].environment_variables.AUDIT_CAPTURE_FUNCTION_ARN == "arn:aws:lambda:ap-southeast-1:123456789012:function:g4t1-crm-prod-capture"
    error_message = "Core invokes Audit Capture by its ARN; the manifest grant allows only this function."
  }

  assert {
    condition     = !anytrue([for fn in keys(module.function) : contains(keys(module.function[fn].environment_variables), "AUDIT_CAPTURE_FUNCTION_ARN") if fn != "core"])
    error_message = "Only Core dispatches revisions to Capture."
  }
}

run "origins_are_the_spa_bucket_and_the_api_only" {
  command = plan

  assert {
    condition = toset([for o in aws_cloudfront_distribution.this.origin : o.domain_name]) == toset([
      "g4t1-crm-prod-spa-123456789012.s3.ap-southeast-1.amazonaws.com",
      "api.crm.example.test",
    ])
    error_message = "Origins are the SPA origin bucket (B01) and the API host; never the build-artifacts bucket (B11)."
  }
}

run "spa_only_distribution_without_the_api_slice" {
  command = plan

  variables {
    enabled_slices = []
  }

  assert {
    condition     = length(aws_cloudfront_distribution.this.origin) == 1 && length(aws_cloudfront_distribution.this.ordered_cache_behavior) == 0
    error_message = "Without Core there is no API origin or behavior."
  }
}

run "waf_protects_the_distribution" {
  command = plan

  assert {
    condition     = aws_wafv2_web_acl.this.scope == "CLOUDFRONT" && length(aws_wafv2_web_acl.this.rule) == 3
    error_message = "One CLOUDFRONT-scope web ACL with managed rules plus a rate limit."
  }

  assert {
    condition     = anytrue([for r in aws_wafv2_web_acl.this.rule : length(one(r.statement).rate_based_statement) == 1])
    error_message = "A per-IP rate-based rule is included."
  }
}

run "csp_names_exact_origins" {
  command = plan

  assert {
    condition = toset(split(" ", one([for directive in split("; ", local.csp) : directive if startswith(directive, "connect-src ")]))) == toset([
      "connect-src", "'self'",
      "https://g4t1-crm-prod-123456789012.auth.ap-southeast-1.amazoncognito.com",
      "https://cognito-idp.ap-southeast-1.amazonaws.com",
      "https://g4t1-crm-prod-evidence-123456789012.s3.ap-southeast-1.amazonaws.com",
      "https://g4t1-crm-prod-evidence-123456789012.s3.amazonaws.com",
      "https://g4t1-crm-prod-audio-123456789012.s3.ap-southeast-1.amazonaws.com",
      "https://g4t1-crm-prod-audio-123456789012.s3.amazonaws.com",
    ])
    error_message = "Signed transfers must reach both exact regional/global audio and evidence hosts, without permitting other buckets or origins."
  }

  assert {
    condition     = contains(split("; ", local.csp), "media-src 'self' blob:")
    error_message = "Original playback remains a bounded authenticated fetch into a local blob; direct third-party media is not enabled."
  }

  assert {
    condition     = strcontains(one(one(aws_cloudfront_response_headers_policy.spa.security_headers_config).content_security_policy).content_security_policy, "https://cognito-idp.ap-southeast-1.amazonaws.com")
    error_message = "Custom staff sign-in can reach only the configured Singapore Cognito API endpoint."
  }

  assert {
    condition     = !strcontains(one(one(aws_cloudfront_response_headers_policy.spa.security_headers_config).content_security_policy).content_security_policy, "*")
    error_message = "The CSP uses no wildcard sources."
  }

  assert {
    condition     = strcontains(one(one(aws_cloudfront_response_headers_policy.spa.security_headers_config).content_security_policy).content_security_policy, "https://g4t1-crm-prod-evidence-123456789012.s3.ap-southeast-1.amazonaws.com") && strcontains(one(one(aws_cloudfront_response_headers_policy.spa.security_headers_config).content_security_policy).content_security_policy, "https://g4t1-crm-prod-123456789012.auth.ap-southeast-1.amazoncognito.com")
    error_message = "connect-src lists the exact upload buckets and the Cognito domain."
  }

  assert {
    condition     = strcontains(one(one(aws_cloudfront_response_headers_policy.spa.security_headers_config).content_security_policy).content_security_policy, "frame-ancestors 'none'")
    error_message = "Framing stays denied."
  }
}

run "dns_points_both_hosts_at_their_front_doors" {
  command = plan

  assert {
    condition     = aws_route53_record.spa.name == "crm.example.test" && aws_route53_record.spa.type == "A" && aws_route53_record.spa6.type == "AAAA"
    error_message = "The SPA host has A and AAAA aliases to CloudFront."
  }

  assert {
    condition     = aws_route53_record.api[0].name == "api.crm.example.test" && aws_route53_record.api[0].type == "A"
    error_message = "The API host aliases the regional API domain."
  }
}

run "lifecycle_repair_can_stay_disabled_while_other_schedules_run" {
  command = plan

  variables {
    schedules_enabled        = true
    schedule_state_overrides = { "lifecycle-repair" = false }
  }

  assert {
    condition = alltrue([for k, s in aws_scheduler_schedule.this :
      s.state == (contains(["lifecycle-repair", "doc-start-repair", "doc-result-repair"], k) ? "DISABLED" : "ENABLED")
    ])
    error_message = "A per-schedule override keeps lifecycle-repair DISABLED while every other schedule is enabled."
  }
}

run "schedule_overrides_must_name_manifest_schedules" {
  command = plan

  variables {
    schedule_state_overrides = { "not-a-schedule" = true }
  }

  expect_failures = [var.schedule_state_overrides]
}

run "handlers_get_the_bucket_key_and_publisher_gets_reviewed_job_kinds" {
  command = plan

  assert {
    condition = alltrue([for fn in ["core", "audit-writer"] :
      module.function[fn].environment_variables.AWS_KMS_KEY_ARN == "arn:aws:kms:ap-southeast-1:123456789012:key/00000000-0000-0000-0000-000000000003"
    ])
    error_message = "Functions with bucket access receive the bucket KMS key ARN."
  }

  assert {
    condition     = !contains(keys(module.function["publisher"].environment_variables), "AWS_KMS_KEY_ARN")
    error_message = "Functions without bucket access get no key reference."
  }

  assert {
    condition     = module.function["publisher"].environment_variables.ENABLED_JOB_KINDS == "AUDIT"
    error_message = "The publisher sends only reviewed job kinds."
  }

  assert {
    condition = alltrue([for k in ["AWS_BUCKET_AUDIT_S3", "AWS_QUEUE_URL_AUDIT_Q", "AWS_KMS_KEY_ARN"] :
      contains(keys(module.function["audit-writer"].environment_variables), k)
    ])
    error_message = "The audit writer gets the bucket, queue and key variables backend/app/lambda_handlers/audit_writer.py reads (Aurora variables come from the foundation backend_env)."
  }
}

run "unreviewed_job_kinds_are_refused" {
  command = plan

  variables {
    # Unknown kinds must still be rejected after adding the reviewed DOCUMENT mapping.
    enabled_job_kinds = ["AUDIT", "UNIMPLEMENTED"]
  }

  expect_failures = [var.enabled_job_kinds]
}

run "scaling_is_off_by_default" {
  command = plan

  assert {
    condition     = alltrue([for f in module.function : f.provisioned_concurrent_executions == null])
    error_message = "No provisioned concurrency unless asked for."
  }

  assert {
    condition     = alltrue([for q, m in aws_lambda_event_source_mapping.this : length(m.scaling_config) == 0 if !contains(["audio-q", "audio-result-q", "ai-q", "doc-q", "doc-result-q"], q)])
    error_message = "Queues keep their existing default scaling; audio, AI and document queues have a bounded cap."
  }
}

run "scaling_overrides_apply_per_function" {
  command = plan

  variables {
    function_scaling = {
      core         = { provisioned_concurrency = 2 }
      audit-writer = { max_queue_concurrency = 5 }
    }
  }

  assert {
    condition     = module.function["core"].provisioned_concurrent_executions == 2 && module.function["publisher"].provisioned_concurrent_executions == null
    error_message = "Provisioned concurrency applies only to the function that asks for it."
  }

  assert {
    condition     = one(aws_lambda_event_source_mapping.this["audit-q"].scaling_config).maximum_concurrency == 5 && length(aws_lambda_event_source_mapping.this["auth-q"].scaling_config) == 0
    error_message = "A queue cap follows its consumer function only."
  }
}

run "queue_concurrency_below_two_is_rejected" {
  command = plan

  variables {
    function_scaling = {
      audit-writer = { max_queue_concurrency = 1 }
    }
  }

  expect_failures = [aws_lambda_event_source_mapping.this["audit-q"]]
}

run "reservations_must_leave_one_hundred_unreserved" {
  command = plan

  variables {
    account_concurrency_limit = 1000
    reserved_concurrency      = { core = 600, publisher = 301 }
  }

  expect_failures = [var.reserved_concurrency]
}

run "reservations_within_the_quota_are_accepted" {
  command = plan

  variables {
    account_concurrency_limit = 1000
    reserved_concurrency      = { core = 600, publisher = 300 }
  }

  assert {
    condition     = module.function["core"].reserved_concurrent_executions == 600
    error_message = "Reservations up to quota minus 100 are accepted."
  }
}

# --- imports slice (Flow C): what backend/app/lambda_handlers/{manifest,fetch,processor}.py read ---

run "import_jobs_need_the_imports_slice" {
  command = plan

  variables {
    enabled_slices    = ["core-audit"]
    enabled_job_kinds = ["AUDIT", "IMPORT"]
  }

  expect_failures = [var.enabled_job_kinds]
}

run "imports_slice_handlers_get_what_they_read" {
  command = plan

  variables {
    enabled_slices    = ["core-audit", "imports"]
    enabled_job_kinds = ["AUDIT", "IMPORT"]
  }

  assert {
    condition     = module.function["publisher"].environment_variables.ENABLED_JOB_KINDS == "AUDIT,IMPORT"
    error_message = "The publisher sends IMPORT once the imports slice is deployed."
  }

  assert {
    condition = alltrue([for k in ["AWS_BUCKET_SOURCE_S3", "AWS_KMS_KEY_ARN"] :
      contains(keys(module.function["manifest"].environment_variables), k)
    ])
    error_message = "The manifest function reads the fixture from B02 under the bucket key."
  }

  assert {
    condition     = !anytrue([for k in keys(module.function["manifest"].environment_variables) : startswith(k, "AURORA_")])
    error_message = "The manifest function gets no CRM database settings (runtime role 'source' refuses them)."
  }

  assert {
    condition = alltrue([for k in ["SOURCE_API_URL", "AWS_BUCKET_RAW", "AWS_BUCKET_QUARANTINE", "AWS_KMS_KEY_ARN"] :
      contains(keys(module.function["fetch"].environment_variables), k)
    ])
    error_message = "Fetch gets the source API endpoint, B03, B04 and the key (Aurora settings come from the foundation backend_env)."
  }

  assert {
    condition = alltrue([for k in ["AWS_BUCKET_RAW", "AWS_QUEUE_URL_INGESTION", "AWS_KMS_KEY_ARN"] :
      contains(keys(module.function["processor"].environment_variables), k)
    ])
    error_message = "The processor gets B03, its ingestion queue URL and the key (Aurora settings come from the foundation backend_env)."
  }

  assert {
    condition     = jsondecode(aws_scheduler_schedule.this["import-fetch"].target[0].input) == { mode = "DAILY_IMPORT" }
    error_message = "The daily pull sends exactly the payload fetch.py accepts."
  }
}

# --- reminders-kyc-notify slice: what backend/app/lambda_handlers/{reminder_due,reminder_worker,due_sweep,kyc_worker,notify_worker,feedback_worker}.py read ---

run "reminder_kyc_notify_jobs_need_their_slice" {
  command = plan

  variables {
    enabled_slices    = ["core-audit", "imports"]
    enabled_job_kinds = ["AUDIT", "IMPORT", "NOTIFICATION"]
  }

  expect_failures = [var.enabled_job_kinds]
}

run "reminders_kyc_notify_handlers_get_what_they_read" {
  command = plan

  variables {
    enabled_slices         = ["core-audit", "imports", "reminders-kyc-notify"]
    enabled_job_kinds      = ["AUDIT", "IMPORT", "REMINDER", "KYC_REVIEW", "NOTIFICATION"]
    ses_sandbox_recipients = ["tester@example.com"]
  }

  assert {
    condition     = module.function["publisher"].environment_variables.ENABLED_JOB_KINDS == "AUDIT,IMPORT,REMINDER,KYC_REVIEW,NOTIFICATION"
    error_message = "The publisher sends the slice's three job kinds."
  }

  assert {
    condition = alltrue([for k in ["AWS_QUEUE_URL_REMINDER_Q", "AWS_QUEUE_URL_KYC_Q", "AWS_QUEUE_URL_NOTIFY_Q"] :
      contains(keys(module.function["publisher"].environment_variables), k)
    ])
    error_message = "The publisher gets the three queue URLs its QUEUE_ENV maps the kinds to."
  }

  assert {
    condition = alltrue([
      contains(keys(module.function["reminder-worker"].environment_variables), "AWS_QUEUE_URL_REMINDER_Q"),
      contains(keys(module.function["kyc-worker"].environment_variables), "AWS_QUEUE_URL_KYC_Q"),
      contains(keys(module.function["notify-worker"].environment_variables), "AWS_QUEUE_URL_NOTIFY_Q"),
      contains(keys(module.function["feedback-worker"].environment_variables), "AWS_QUEUE_URL_FEEDBACK_Q"),
    ])
    error_message = "Each consumer gets the URL of the queue whose ARN it checks."
  }

  assert {
    condition = alltrue([for k in ["SES_FROM_ADDRESS", "SES_CONFIGURATION_SET_NAME"] :
      contains(keys(module.function["notify-worker"].environment_variables), k)
    ])
    error_message = "notify-worker gets the sender address and the feedback configuration set."
  }

  assert {
    condition     = jsondecode(aws_scheduler_schedule.this["reminder-due"].target[0].input) == { mode = "SWEEP" } && jsondecode(aws_scheduler_schedule.this["kyc-due"].target[0].input) == { mode = "SWEEP" }
    error_message = "Both daily sweeps send exactly the payload reminder_due.py and due_sweep.py accept."
  }
}

run "transcribe_alias_preserves_live_slices_without_document_workers" {
  command = plan
  variables {
    enabled_slices               = ["core-audit", "imports", "channels", "transcribe"]
    event_sources_enabled        = true
    event_source_state_overrides = { audio-q = false, audio-result-q = false }
    schedules_enabled            = true
    schedule_state_overrides     = { lifecycle-repair = false, audio-start-repair = false, audio-result-repair = false }
    enabled_job_kinds            = ["AUDIT", "IMPORT"]
  }
  assert {
    condition     = toset(keys(module.function)) == toset(["core", "publisher", "capture", "audit-writer", "auth-worker", "manifest", "fetch", "processor", "email-adapter", "wa-adapter", "audio-start", "audio-result"])
    error_message = "The audio alias adds exactly two workers to the ten-function live baseline."
  }
  assert {
    condition     = !aws_lambda_event_source_mapping.this["audio-q"].enabled && !aws_lambda_event_source_mapping.this["audio-result-q"].enabled && aws_lambda_event_source_mapping.this["ingestion"].enabled && aws_lambda_event_source_mapping.this["mime-q"].enabled
    error_message = "Audio mappings start disabled without disabling imports or channels."
  }
  assert {
    condition     = alltrue([for q in ["audio-q", "audio-result-q"] : aws_lambda_event_source_mapping.this[q].batch_size == 1 && aws_lambda_event_source_mapping.this[q].maximum_batching_window_in_seconds == 0 && aws_lambda_event_source_mapping.this[q].scaling_config[0].maximum_concurrency == 2])
    error_message = "Audio uses one-message partial batches, no window and at most two queue invocations."
  }
  assert {
    condition     = module.function["core"].environment_variables.TRANSCRIBE_INTAKE_ENABLED == "0" && module.function["audio-start"].environment_variables.TRANSCRIBE_LANGUAGE_CODE == "en-GB" && module.function["audio-start"].environment_variables.TRANSCRIBE_MAX_INFLIGHT == "2"
    error_message = "Intake is opt-in with supported language and bounded provider admission."
  }
  assert {
    condition     = aws_scheduler_schedule.this["audio-start-repair"].state == "DISABLED" && aws_scheduler_schedule.this["audio-result-repair"].state == "DISABLED" && aws_scheduler_schedule.this["import-fetch"].state == "ENABLED"
    error_message = "Staging audio repair does not disable the existing daily pull."
  }
  assert {
    condition     = output.slice_functions.transcribe == ["audio-start", "audio-result"] && toset(output.slice_functions["documents-audio"]) == toset(["audio-start", "audio-result", "doc-start", "doc-result"])
    error_message = "Selection and release use the common additive alias mapping."
  }
}

run "audio_publication_requires_deployed_consumers" {
  command = plan
  variables {
    enabled_slices    = ["core-audit"]
    enabled_job_kinds = ["AUDIT", "AUDIO"]
  }
  expect_failures = [var.enabled_job_kinds]
}

run "audio_language_must_be_supported" {
  command = plan
  variables { transcribe_language_code = "en-SG" }
  expect_failures = [var.transcribe_language_code]
}

run "audio_intake_requires_publication_and_workers" {
  command = plan
  variables {
    enabled_slices            = ["core-audit", "transcribe"]
    enabled_job_kinds         = ["AUDIT"]
    transcribe_intake_enabled = true
  }
  expect_failures = [var.transcribe_intake_enabled]
}


run "audio_activation_retains_other_publisher_kinds" {
  command = plan
  variables {
    enabled_slices                 = ["core-audit", "imports", "channels", "transcribe", "reminders-kyc-notify", "ai"]
    enabled_job_kinds              = ["AUDIT", "IMPORT", "REMINDER", "KYC_REVIEW", "NOTIFICATION", "AI"]
    transcribe_publication_enabled = true
    transcribe_intake_enabled      = true
  }
  assert {
    condition     = module.function["publisher"].environment_variables.ENABLED_JOB_KINDS == "AUDIT,IMPORT,REMINDER,KYC_REVIEW,NOTIFICATION,AI,AUDIO"
    error_message = "Audio activation must retain every non-audio publisher kind and append AUDIO."
  }
  assert {
    condition     = module.function["core"].environment_variables.TRANSCRIBE_INTAKE_ENABLED == "1"
    error_message = "Intake may be enabled when the AUDIO override and workers are enabled."
  }
}

run "audio_staging_removes_only_audio_publication" {
  command = plan
  variables {
    enabled_slices                 = ["core-audit", "imports", "channels", "transcribe", "reminders-kyc-notify", "ai"]
    enabled_job_kinds              = ["AUDIT", "AUDIO", "IMPORT", "REMINDER", "KYC_REVIEW", "NOTIFICATION", "AI"]
    transcribe_publication_enabled = false
  }
  assert {
    condition     = module.function["publisher"].environment_variables.ENABLED_JOB_KINDS == "AUDIT,IMPORT,REMINDER,KYC_REVIEW,NOTIFICATION,AI"
    error_message = "Staging must suppress AUDIO without suppressing other publishers."
  }
}

run "audio_override_requires_audio_workers" {
  command = plan
  variables {
    enabled_slices                 = ["core-audit"]
    transcribe_publication_enabled = true
  }
  expect_failures = [var.transcribe_publication_enabled]
}

run "audio_intake_rejects_staged_publication_override" {
  command = plan
  variables {
    enabled_slices                 = ["core-audit", "imports", "transcribe"]
    enabled_job_kinds              = ["AUDIT", "AUDIO"]
    transcribe_publication_enabled = false
    transcribe_intake_enabled      = true
  }
  expect_failures = [var.transcribe_intake_enabled]
}


run "audio_rollout_retains_observed_import_publication_with_stale_base" {
  command = plan
  variables {
    enabled_slices                 = ["core-audit", "imports", "channels", "transcribe"]
    enabled_job_kinds              = ["AUDIT"]
    transcribe_publication_enabled = true
    transcribe_intake_enabled      = true
  }
  assert {
    condition     = module.function["publisher"].environment_variables.ENABLED_JOB_KINDS == "AUDIT,IMPORT,AUDIO"
    error_message = "The observed import publisher remains enabled even when the private base still has its old AUDIT-only default."
  }
}

# --- ai slice: what backend/app/lambda_handlers/ai_worker.py reads ---

run "ai_jobs_need_the_ai_slice" {
  command = plan

  variables {
    enabled_slices    = ["core-audit"]
    enabled_job_kinds = ["AUDIT", "AI"]
  }

  expect_failures = [var.enabled_job_kinds]
}

run "ai_slice_needs_a_model_arn" {
  command = plan

  variables {
    enabled_slices    = ["core-audit", "ai"]
    bedrock_model_arn = ""
  }

  expect_failures = [var.enabled_slices]
}

run "model_arn_refuses_a_global_profile" {
  command = plan

  variables {
    bedrock_model_arn = "arn:aws:bedrock:ap-southeast-1:123456789012:inference-profile/global.example.model-v1:0"
  }

  expect_failures = [var.bedrock_model_arn]
}

run "model_arn_refuses_a_foundation_model_outside_singapore" {
  command = plan

  variables {
    bedrock_model_arn = "arn:aws:bedrock:ap-southeast-2::foundation-model/example.model-v1:0"
  }

  expect_failures = [var.bedrock_model_arn]
}

run "ai_worker_reaches_a_profile_model_only_through_that_profile" {
  command = plan

  variables {
    enabled_slices    = ["core-audit", "ai"]
    enabled_job_kinds = ["AUDIT", "AI"]
    bedrock_model_arn = "arn:aws:bedrock:ap-southeast-1:123456789012:inference-profile/apac.amazon.nova-pro-v1:0"
  }

  assert {
    condition = [for s in jsondecode(aws_iam_role_policy.this["ai-worker"].policy).Statement : s if contains(s.Action, "bedrock:InvokeModel")] == [
      {
        Effect   = "Allow"
        Action   = ["bedrock:InvokeModel"]
        Resource = ["arn:aws:bedrock:ap-southeast-1:123456789012:inference-profile/apac.amazon.nova-pro-v1:0"]
      },
      {
        Effect = "Allow"
        Action = ["bedrock:InvokeModel"]
        Resource = [
          "arn:aws:bedrock:ap-southeast-1::foundation-model/amazon.nova-pro-v1:0",
          "arn:aws:bedrock:ap-southeast-2::foundation-model/amazon.nova-pro-v1:0",
          "arn:aws:bedrock:ap-northeast-1::foundation-model/amazon.nova-pro-v1:0",
          "arn:aws:bedrock:ap-northeast-2::foundation-model/amazon.nova-pro-v1:0",
          "arn:aws:bedrock:ap-northeast-3::foundation-model/amazon.nova-pro-v1:0",
          "arn:aws:bedrock:ap-south-1::foundation-model/amazon.nova-pro-v1:0",
        ]
        Condition = { StringEquals = { "bedrock:InferenceProfileArn" = "arn:aws:bedrock:ap-southeast-1:123456789012:inference-profile/apac.amazon.nova-pro-v1:0" } }
      },
    ]
    error_message = "ai-worker may invoke the profile, and its model in the profile's regions only through it."
  }
}

run "ai_worker_gets_its_queue_its_model_and_only_that_model" {
  command = plan

  variables {
    enabled_slices    = ["core-audit", "ai"]
    enabled_job_kinds = ["AUDIT", "AI"]
  }

  assert {
    condition     = module.function["publisher"].environment_variables.ENABLED_JOB_KINDS == "AUDIT,AI" && contains(keys(module.function["publisher"].environment_variables), "AWS_QUEUE_URL_AI_Q")
    error_message = "The publisher sends AI to the queue its QUEUE_ENV maps the kind to."
  }

  assert {
    condition = (contains(keys(module.function["ai-worker"].environment_variables), "AWS_QUEUE_URL_AI_Q")
    && module.function["ai-worker"].environment_variables.BEDROCK_MODEL_ARN == "arn:aws:bedrock:ap-southeast-1::foundation-model/example.model-v1:0")
    error_message = "ai-worker gets the URL of the queue whose ARN it checks and the model it may call."
  }

  assert {
    condition = [for s in jsondecode(aws_iam_role_policy.this["ai-worker"].policy).Statement : s.Resource if contains(s.Action, "bedrock:InvokeModel")] == [
      ["arn:aws:bedrock:ap-southeast-1::foundation-model/example.model-v1:0"]
    ]
    error_message = "ai-worker may invoke exactly the configured model."
  }

  assert {
    condition     = aws_lambda_event_source_mapping.this["ai-q"].batch_size == 1 && one(aws_lambda_event_source_mapping.this["ai-q"].scaling_config).maximum_concurrency == 2
    error_message = "AI uses one-message batches and at most two parallel invocations."
  }
}

# Copies tofu/workloads/transcribe-staged.tfvars.example (tofu test cannot load the overlay file):
# update these values when that overlay changes.
run "ai_deploys_without_traffic_under_the_staged_transcribe_overlay" {
  command = plan

  variables {
    enabled_slices                          = ["core-audit", "imports", "channels", "transcribe", "reminders-kyc-notify", "ai"]
    event_sources_enabled                   = true
    schedules_enabled                       = true
    enabled_job_kinds                       = ["AUDIT", "IMPORT"]
    transcribe_event_source_state_overrides = { audio-q = false, audio-result-q = false }
    schedule_state_overrides                = { lifecycle-repair = false, audio-start-repair = false, audio-result-repair = false }
    transcribe_intake_enabled               = false
  }

  assert {
    condition     = contains(keys(module.function), "ai-worker") && aws_lambda_event_source_mapping.this["ai-q"].enabled
    error_message = "ai-worker deploys and its ai-q mapping follows event_sources_enabled."
  }

  assert {
    condition     = !contains(split(",", module.function["publisher"].environment_variables.ENABLED_JOB_KINDS), "AI")
    error_message = "Nothing is sent to ai-q until AI is added to the overlay's enabled_job_kinds."
  }
}


run "textract_alias_deploys_only_document_workers_and_starts_inert" {
  command = plan
  variables {
    enabled_slices        = ["core-audit", "imports", "channels", "textract"]
    enabled_job_kinds     = ["AUDIT", "IMPORT"]
    event_sources_enabled = true
    schedules_enabled     = true
  }
  assert {
    condition     = contains(keys(module.function), "doc-start") && contains(keys(module.function), "doc-result") && !contains(keys(module.function), "audio-start")
    error_message = "Textract selects two document workers without changing Transcribe membership."
  }
  assert {
    condition     = !aws_lambda_event_source_mapping.this["doc-q"].enabled && !aws_lambda_event_source_mapping.this["doc-result-q"].enabled && aws_lambda_event_source_mapping.this["ingestion"].enabled && aws_scheduler_schedule.this["doc-start-repair"].state == "DISABLED"
    error_message = "New document mappings/repair start off even with global switches on; imports remain on."
  }
  assert {
    condition     = module.function["core"].environment_variables.TEXTRACT_INTAKE_ENABLED == "0" && module.function["publisher"].environment_variables.ENABLED_JOB_KINDS == "AUDIT,IMPORT"
    error_message = "No browser intake or backlog publication before explicit activation."
  }
}
run "textract_activation_preserves_transcribe_ai_and_notifications" {
  command = plan
  variables {
    enabled_slices                 = ["core-audit", "imports", "channels", "transcribe", "textract", "ai", "reminders-kyc-notify"]
    enabled_job_kinds              = ["AUDIT", "IMPORT", "AI", "NOTIFICATION"]
    transcribe_publication_enabled = true
    transcribe_intake_enabled      = true
    textract_publication_enabled   = true
    textract_processing_enabled    = true
    textract_intake_enabled        = true
    event_sources_enabled          = true
  }
  assert {
    condition     = toset(split(",", module.function["publisher"].environment_variables.ENABLED_JOB_KINDS)) == toset(["AUDIT", "IMPORT", "AI", "NOTIFICATION", "AUDIO", "DOCUMENT"])
    error_message = "Document activation must preserve the complete existing publisher configuration."
  }
  assert {
    condition     = module.function["core"].environment_variables.TRANSCRIBE_INTAKE_ENABLED == "1" && module.function["core"].environment_variables.TEXTRACT_INTAKE_ENABLED == "1" && aws_lambda_event_source_mapping.this["doc-q"].enabled && aws_lambda_event_source_mapping.this["doc-result-q"].enabled
    error_message = "Both intakes and document mappings are explicitly active."
  }
  assert {
    condition     = module.function["doc-start"].environment_variables.AWS_BUCKET_EVIDENCE == module.manifest.bucket_names["evidence"] && module.function["doc-result"].environment_variables.TEXTRACT_SNS_TOPIC_ARN != "" && aws_lambda_event_source_mapping.this["doc-q"].batch_size == 1 && one(aws_lambda_event_source_mapping.this["doc-q"].scaling_config).maximum_concurrency == 2
    error_message = "Workers receive their exact binding configuration and bounded queue admission."
  }
  assert {
    condition = alltrue([
      for name in ["doc-start-repair", "doc-result-repair"] :
      aws_scheduler_schedule.this[name].state == "ENABLED" && aws_scheduler_schedule.this[name].schedule_expression == "rate(2 minutes)"
    ])
    error_message = "Both active document repair schedules must check for stalled work every two minutes."
  }
}
run "textract_publication_requires_document_workers" {
  command = plan
  variables {
    enabled_slices               = ["core-audit"]
    textract_processing_enabled  = true
    textract_publication_enabled = true
  }
  expect_failures = [var.textract_publication_enabled]
}
run "textract_intake_requires_publication" {
  command = plan
  variables { textract_intake_enabled = true }
  expect_failures = [var.textract_intake_enabled]
}
run "textract_publication_requires_processing" {
  command = plan
  variables {
    enabled_slices               = ["core-audit", "textract"]
    textract_publication_enabled = true
  }
  expect_failures = [var.textract_processing_enabled]
}


run "legacy_foundation_does_not_publish_email" {
  command = plan
  assert {
    condition     = local.function_env["core"]["EMAIL_INTAKE_AVAILABLE"] == "0" && local.function_env["core"]["EMAIL_INTAKE_ADDRESS"] == "" && local.function_env["notify-worker"]["SES_REPLY_TO_ADDRESS"] == ""
    error_message = "Legacy foundation output remains compatible and publishes no email address."
  }
}

run "legacy_foundation_cannot_activate_email" {
  command = plan
  variables {
    event_sources_enabled  = true
    email_intake_available = true
  }
  expect_failures = [output.email_intake]
}
