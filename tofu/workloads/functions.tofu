# One container-image Lambda per manifest entry, outside the VPC (Data API, no NAT).
# Handler contract: every image exposes app.lambda_handlers.<function_id_with_underscores>.handler,
# selected by the image command (backend/app/lambda_handlers; only the core-audit slice is implemented).

locals {
  # Legacy foundation outputs fail closed. Availability is an explicit operator publication gate,
  # never inferred from the presence of a bucket, queue or Lambda alone.
  inbound_email = try(local.stack.inbound_email, {})
  email_foundation_ready = try(local.inbound_email.provisioned == true && local.inbound_email.accepting == true
  && can(regex("^[a-z0-9][a-z0-9._-]*@[a-z0-9.-]+$", local.inbound_email.address)), false)
  email_intake_address = var.email_intake_available && local.email_foundation_ready ? local.inbound_email.address : ""

  # Rollout profiles change AUDIO only; preserve kinds owned by other deployed slices.
  audio_publisher_job_kinds = var.transcribe_publication_enabled == null ? var.enabled_job_kinds : distinct(concat(
    ["AUDIT", "IMPORT"],
    [for kind in var.enabled_job_kinds : kind if kind != "AUDIO"],
    var.transcribe_publication_enabled == true ? ["AUDIO"] : [],
  ))

  publisher_job_kinds = distinct(concat([for kind in local.audio_publisher_job_kinds : kind if kind != "DOCUMENT"], var.textract_publication_enabled ? ["DOCUMENT"] : []))

  # Manifest scaling with the operator's overrides applied.
  scaling = {
    for fn, f in module.manifest.functions : fn => {
      provisioned_concurrency = coalesce(try(var.function_scaling[fn].provisioned_concurrency, null), f.provisioned_concurrency)
      max_queue_concurrency   = try(var.function_scaling[fn].max_queue_concurrency, null) != null ? var.function_scaling[fn].max_queue_concurrency : f.max_queue_concurrency
    }
  }

  handler_commands = { for fn in keys(module.manifest.functions) : fn => ["app.lambda_handlers.${replace(fn, "-", "_")}.handler"] }

  # Names of the queue a function consumes and the queues it sends to.
  consumed_queue = { for fn in keys(module.manifest.functions) : fn => [for q, c in module.manifest.work_queues : q if c.consumer == fn] }

  # PROPOSED resource variables: only the resources a function's role can actually reach.
  resource_env = {
    for fn, f in module.manifest.functions : fn => merge(
      { for b in setunion(keys(f.buckets_read), keys(f.buckets_write)) : "AWS_BUCKET_${upper(replace(b, "-", "_"))}" => module.manifest.bucket_names[b] },
      { for q in concat(local.consumed_queue[fn], f.queues_send) : "AWS_QUEUE_URL_${upper(replace(q, "-", "_"))}" => local.stack.queue_urls[q] },
      # S3PrivateObjects writes with SSE-KMS under this key and derives the expected bucket owner from it.
      length(f.buckets_read) + length(f.buckets_write) == 0 ? {} : { AWS_KMS_KEY_ARN = local.stack.kms_key_arn },
      # The publisher bridges only reviewed kinds whose consumers are deployed; the rest stay PENDING.
      fn == "publisher" ? { ENABLED_JOB_KINDS = join(",", local.publisher_job_kinds) } : {},
      fn == "core" ? { TRANSCRIBE_INTAKE_ENABLED = var.transcribe_intake_enabled ? "1" : "0", TEXTRACT_INTAKE_ENABLED = var.textract_intake_enabled ? "1" : "0" } : {},
      fn == "core" ? { EMAIL_INTAKE_AVAILABLE = var.email_intake_available ? "1" : "0", EMAIL_INTAKE_ADDRESS = local.email_intake_address } : {},
      # Core hands each saved revision to Capture after its response; the grant is the manifest's invokes = ["capture"].
      fn == "core" && contains(keys(local.deployed), "capture") ? { AUDIT_CAPTURE_FUNCTION_ARN = module.manifest.function_arns["capture"] } : {},
      # The same key CloudFront sends; Core trusts the viewer address only when a request carries it.
      fn == "core" && local.edge_key_enabled ? { EDGE_ORIGIN_KEY = var.edge_origin_key } : {},
      contains(["doc-start", "doc-result"], fn) ? { TEXTRACT_MAX_INFLIGHT = tostring(var.textract_max_inflight), AWS_BUCKET_EVIDENCE = module.manifest.bucket_names["evidence"], AWS_KMS_KEY_ARN = local.stack.kms_key_arn } : {},
      fn == "core" && try(local.assessment_identity.pool_id, "") != "" ? {
        ASSESSMENT_ACCESS_ENABLED = local.assessment_active ? "1" : "0"
      } : {},
      contains(["audio-start", "audio-result"], fn) ? {
        TRANSCRIBE_LANGUAGE_CODE = var.transcribe_language_code
        TRANSCRIBE_MAX_INFLIGHT  = tostring(var.transcribe_max_inflight)
        # Result reconciliation validates the stored input without reading its bytes.
        AWS_BUCKET_AUDIO = module.manifest.bucket_names["audio"]
      } : {},
      contains(f.provider, "bedrock") && var.bedrock_model_arn != "" ? { BEDROCK_MODEL_ARN = var.bedrock_model_arn } : {},
      contains(["doc-start", "doc-result"], fn) ? { TEXTRACT_SNS_TOPIC_ARN = local.stack.textract_topic_arn, TEXTRACT_PUBLISH_ROLE_ARN = local.stack.textract_role_arn } : {},
      contains(f.provider, "ses_send") ? { SES_IDENTITY_ARN = local.stack.ses_identity_arn, SES_CONFIGURATION_SET_NAME = local.stack.ses_configuration_set, SES_FROM_ADDRESS = "${var.ses_from_local_part}@${var.domain_name}" } : {},
      fn == "notify-worker" ? { SES_REPLY_TO_ADDRESS = local.email_intake_address } : {},
      contains(f.provider, "channel_signing_secret") ? { CHANNEL_SIGNING_SECRET_NAME = local.channel_signing_secret_name } : {},
    )
  }

  function_env = {
    for fn in keys(module.manifest.functions) : fn => merge(
      lookup(local.stack.backend_env, fn, {}),
      local.resource_env[fn],
      fn == "fetch" && local.source_enabled ? { SOURCE_API_URL = aws_apigatewayv2_api.source[0].api_endpoint } : {},
    )
  }
}

# Output preconditions are blocking plan errors (unlike advisory check blocks).
output "email_intake" {
  description = "Operator-published shared email capability, not measured service health."
  value       = { available = var.email_intake_available, address = local.email_intake_address }
  precondition {
    condition     = !var.email_intake_available || local.email_foundation_ready
    error_message = "Publish email intake only after foundation shared email resources are provisioned and accepting."
  }
  precondition {
    condition     = !var.email_intake_available || (contains(keys(local.deployed), "email-adapter") && lookup(local.event_source_states, "mime-q", var.event_sources_enabled))
    error_message = "Publish email intake only with the channels email-adapter deployed and mime-q enabled."
  }
}

module "function" {
  source   = "../modules/lambda-function"
  for_each = local.deployed

  function_name = module.manifest.function_names[each.key]
  role_arn      = module.manifest.role_arns[each.key]
  image_uri     = local.stack.ecr_repository_url
  # A missing entry becomes an empty string, which the module rejects as "not a sha256 digest".
  image_digest    = lookup(var.image_digests, each.key, "")
  handler_command = local.handler_commands[each.key]
  architecture    = var.lambda_architecture
  timeout_seconds = each.value.timeout_seconds
  memory_mb       = each.value.memory_mb

  reserved_concurrency    = lookup(var.reserved_concurrency, each.key, null)
  provisioned_concurrency = local.scaling[each.key].provisioned_concurrency

  environment        = local.function_env[each.key]
  log_retention_days = var.log_retention_days

  depends_on = [aws_iam_role.this, aws_iam_role_policy.this]
}

# A misspelt function ID in function_scaling would otherwise be ignored without a trace.
check "function_scaling_names_exist" {
  assert {
    condition     = alltrue([for fn in keys(var.function_scaling) : contains(keys(module.manifest.functions), fn)])
    error_message = "function_scaling names a function that is not in the manifest."
  }
}
