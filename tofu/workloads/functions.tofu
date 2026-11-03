# One container-image Lambda per manifest entry, outside the VPC (Data API, no NAT).
# Handler contract: every image exposes app.lambda_handlers.<function_id_with_underscores>.handler,
# selected by the image command (backend/app/lambda_handlers; only the core-audit slice is implemented).

locals {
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
      fn == "publisher" ? { ENABLED_JOB_KINDS = join(",", var.enabled_job_kinds) } : {},
      contains(f.provider, "bedrock") && var.bedrock_model_arn != "" ? { BEDROCK_MODEL_ARN = var.bedrock_model_arn } : {},
      contains(f.provider, "textract_start") ? { TEXTRACT_SNS_TOPIC_ARN = local.stack.textract_topic_arn, TEXTRACT_PUBLISH_ROLE_ARN = local.stack.textract_role_arn } : {},
      contains(f.provider, "ses_send") ? { SES_IDENTITY_ARN = local.stack.ses_identity_arn, SES_CONFIGURATION_SET_NAME = local.stack.ses_configuration_set } : {},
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

resource "aws_cloudwatch_log_group" "this" {
  for_each = local.deployed

  name              = "/aws/lambda/${module.manifest.function_names[each.key]}"
  retention_in_days = var.log_retention_days
}

resource "aws_lambda_function" "this" {
  for_each = local.deployed

  function_name = module.manifest.function_names[each.key]
  role          = module.manifest.role_arns[each.key]
  package_type  = "Image"
  image_uri     = "${local.stack.ecr_repository_url}@${var.image_digests[each.key]}"
  architectures = [var.lambda_architecture]
  timeout       = each.value.timeout_seconds
  memory_size   = each.value.memory_mb

  reserved_concurrent_executions = lookup(var.reserved_concurrency, each.key, null)

  image_config {
    command = local.handler_commands[each.key]
  }

  environment {
    variables = local.function_env[each.key]
  }

  logging_config {
    log_format = "JSON"
    log_group  = aws_cloudwatch_log_group.this[each.key].name
  }

  lifecycle {
    precondition {
      condition     = contains(keys(var.image_digests), each.key)
      error_message = "image_digests has no entry for ${each.key}."
    }
  }

  depends_on = [aws_iam_role.this, aws_iam_role_policy.this]
}
