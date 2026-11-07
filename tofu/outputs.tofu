# Contract between this stack and the workloads stack, and between infrastructure and the
# backend's environment variables. Names reuse backend/.env.example and backend/app/aws/*.py.
#
# Not set on purpose: AWS_REGION / AWS_DEFAULT_REGION (reserved by Lambda, provided by the
# runtime), AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY (the execution role supplies credentials).
#
# PROPOSED (commit 724f4b2 has no matching code yet): the multi-bucket and queue variables in
# local.proposed_resource_env. S3PrivateObjects.from_env reads one AWS_PRIVATE_BUCKET, but the
# manifest has separate evidence, audio, transcript and audit buckets. See docs/OPENTOFU.md.

locals {
  database_env = {
    AURORA_CLUSTER_ARN = aws_rds_cluster.this.arn
    AURORA_SECRET_ARN  = one(aws_rds_cluster.this.master_user_secret[*].secret_arn)
    AURORA_DATABASE    = aws_rds_cluster.this.database_name
  }

  core_env = merge({
    COGNITO_USER_POOL_ID    = aws_cognito_user_pool.this.id
    COGNITO_CLIENT_ID       = aws_cognito_user_pool_client.spa.id
    AWS_PRIVATE_BUCKET      = local.bucket_names["evidence"]
    AWS_PRIVATE_PREFIX      = "originals/"
    AWS_PRIVATE_KMS_KEY_ARN = aws_kms_key.buckets.arn
    STAFF_APP_ORIGIN        = "https://${local.hostnames.spa}"
    AUTH_ALLOWED_ORIGINS    = "https://${local.hostnames.spa}"
  }, local.assessment_env)

  # Functions that never touch CRM SQL: the mock source's export side.
  no_database = toset(["manifest"])

  backend_env = {
    for fn in keys(local.functions) : fn => merge(
      {
        APP_ENV              = "aws"
        AWS_ADAPTERS_ENABLED = "1"
      },
      contains(local.no_database, fn) ? {} : local.database_env,
      fn == "core" ? local.core_env : {},
    )
  }

  # PROPOSED names; the workloads stack hands each function only the resources its role may use.
  proposed_resource_env = {
    buckets = { for k, n in local.bucket_names : "AWS_BUCKET_${upper(replace(k, "-", "_"))}" => n }
    queues  = { for k, u in local.queue_urls : "AWS_QUEUE_URL_${upper(replace(k, "-", "_"))}" => u }
  }
}

output "backend_env" {
  description = "Per-function environment, keyed by Lambda ID."
  value       = local.backend_env
}

output "stack" {
  description = "Everything the workloads stack reads (via remote state)."
  value = {
    region                = local.region
    project               = var.project
    environment           = var.environment
    account_id            = var.allowed_account_id
    tags                  = local.tags
    hostnames             = local.hostnames
    zone_id               = local.zone_id
    cert_arn_cloudfront   = aws_acm_certificate_validation.cloudfront.certificate_arn
    cert_arn_api          = aws_acm_certificate_validation.api.certificate_arn
    cognito_user_pool_arn = aws_cognito_user_pool.this.arn
    cognito_client_id     = aws_cognito_user_pool_client.spa.id
    inbound_email         = local.inbound_email
    assessment_identity = var.assessment_rollout == "disabled" ? null : {
      pool_id   = aws_cognito_user_pool.assessment[0].id
      pool_arn  = aws_cognito_user_pool.assessment[0].arn
      client_id = aws_cognito_user_pool_client.assessment[0].id
      active    = var.assessment_rollout == "active"
    }
    bucket_names          = local.bucket_names
    bucket_arns           = local.bucket_arns
    kms_key_arn           = aws_kms_key.buckets.arn
    queue_arns            = local.queue_arns
    queue_urls            = local.queue_urls
    aurora_cluster_arn    = aws_rds_cluster.this.arn
    aurora_secret_arn     = one(aws_rds_cluster.this.master_user_secret[*].secret_arn)
    ecr_repository_url    = aws_ecr_repository.this.repository_url
    ecr_repository_arn    = aws_ecr_repository.this.arn
    textract_topic_arn    = local.textract_topic_arn
    textract_role_arn     = aws_iam_role.textract_publish.arn
    alert_topic_arn       = local.alert_topic_arn
    ses_identity_arn      = local.ses_identity_arn
    ses_configuration_set = aws_sesv2_configuration_set.this.configuration_set_name
    backend_env           = local.backend_env
    proposed_env          = local.proposed_resource_env
    manifest = {
      slices      = local.slices
      functions   = local.functions
      work_queues = local.work_queues
      schedules   = local.schedules
      role_names  = local.role_names
      role_arns   = local.role_arns
    }
  }
}
