# One role and one inline policy per deployed function, generated from the manifest's
# permission fields. Statements always use list Action/Resource so tests can inspect them.
# ARNs come from names (known at plan time) wherever the resource is in the foundation stack.

locals {
  account_id = var.allowed_account_id

  # An APAC profile routes to its model in these regions (aws bedrock get-inference-profile, 6 November 2026
  # for apac.amazon.nova-pro-v1:0). The worker needs the model in each, reachable only through that profile.
  bedrock_apac_regions = ["ap-southeast-1", "ap-southeast-2", "ap-northeast-1", "ap-northeast-2", "ap-northeast-3", "ap-south-1"]
  bedrock_apac_prefix  = "inference-profile/apac."
  bedrock_is_profile   = strcontains(var.bedrock_model_arn, local.bedrock_apac_prefix)

  channel_signing_secret_name = "${var.project}-${var.environment}/channel-signing"

  rds_actions = [
    "rds-data:ExecuteStatement", "rds-data:BatchExecuteStatement",
    "rds-data:BeginTransaction", "rds-data:CommitTransaction", "rds-data:RollbackTransaction",
  ]

  s3_pattern = { for k, arn in module.manifest.bucket_arns : k => arn }

  provider_statements = {
    cognito_admin = [{
      Effect = "Allow"
      Action = [
        "cognito-idp:AdminCreateUser", "cognito-idp:AdminDisableUser", "cognito-idp:AdminEnableUser",
        "cognito-idp:AdminGetUser", "cognito-idp:AdminUserGlobalSignOut",
      ]
      Resource = concat([local.stack.cognito_user_pool_arn],
      try(local.assessment_identity.pool_arn, "") != "" ? [local.assessment_identity.pool_arn] : [])
    }]
    transcribe_start = [{
      Effect   = "Allow"
      Action   = ["transcribe:StartTranscriptionJob"]
      Resource = ["arn:aws:transcribe:${local.region}:${local.account_id}:transcription-job/crm-*"]
    }]
    transcribe_read = [{
      Effect   = "Allow"
      Action   = ["transcribe:GetTranscriptionJob"]
      Resource = ["arn:aws:transcribe:${local.region}:${local.account_id}:transcription-job/crm-*"]
    }]
    # Textract asynchronous operations have no resource-level permissions.
    textract_start = [
      {
        Effect   = "Allow"
        Action   = ["textract:StartDocumentAnalysis"]
        Resource = ["*"]
      },
      {
        Effect    = "Allow"
        Action    = ["iam:PassRole"]
        Resource  = [local.stack.textract_role_arn]
        Condition = { StringEquals = { "iam:PassedToService" = "textract.amazonaws.com" } }
      },
    ]
    textract_read = [{
      Effect   = "Allow"
      Action   = ["textract:GetDocumentAnalysis"]
      Resource = ["*"]
    }]
    ses_send = [{
      Effect = "Allow"
      Action = ["ses:SendEmail"]
      # While SES is in sandbox, SendEmail is also authorized against each recipient's verified identity.
      Resource = concat([
        local.stack.ses_identity_arn,
        "arn:aws:ses:${local.region}:${local.account_id}:configuration-set/${local.stack.ses_configuration_set}",
      ], [for r in var.ses_sandbox_recipients : "arn:aws:ses:${local.region}:${local.account_id}:identity/${r}"])
    }]
    channel_signing_secret = [{
      Effect   = "Allow"
      Action   = ["secretsmanager:GetSecretValue"]
      Resource = ["arn:aws:secretsmanager:${local.region}:${local.account_id}:secret:${local.channel_signing_secret_name}-??????"]
    }]
    # Granted only when a model ARN is supplied; no default model is approved.
    bedrock = concat(var.bedrock_model_arn == "" ? [] : [{
      Effect   = "Allow"
      Action   = ["bedrock:InvokeModel"]
      Resource = [var.bedrock_model_arn]
      }], !local.bedrock_is_profile ? [] : [{
      Effect    = "Allow"
      Action    = ["bedrock:InvokeModel"]
      Resource  = [for region in local.bedrock_apac_regions : "arn:aws:bedrock:${region}::foundation-model/${split(local.bedrock_apac_prefix, var.bedrock_model_arn)[1]}"]
      Condition = { StringEquals = { "bedrock:InferenceProfileArn" = var.bedrock_model_arn } }
    }])
    # Execute-API access to the source API is attached in apis.tofu (its ARN exists only after creation).
    source_api_invoke = []
  }

  policy_statements = {
    for fn, f in local.deployed : fn => concat(
      [{
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = ["arn:aws:logs:${local.region}:${local.account_id}:log-group:/aws/lambda/${module.manifest.function_names[fn]}:*"]
      }],
      f.rds ? [
        { Effect = "Allow", Action = local.rds_actions, Resource = [local.stack.aurora_cluster_arn] },
        { Effect = "Allow", Action = ["secretsmanager:GetSecretValue"], Resource = [local.stack.aurora_secret_arn] },
      ] : [],
      length(local.consumed_queue[fn]) == 0 ? [] : [{
        Effect   = "Allow"
        Action   = ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes", "sqs:ChangeMessageVisibility"]
        Resource = [for q in local.consumed_queue[fn] : module.manifest.queue_arns[q]]
      }],
      length(f.queues_send) == 0 ? [] : [{
        Effect   = "Allow"
        Action   = ["sqs:SendMessage"]
        Resource = [for q in f.queues_send : module.manifest.queue_arns[q]]
      }],
      length(f.buckets_read) == 0 ? [] : [
        {
          Effect   = "Allow"
          Action   = ["s3:GetObject", "s3:GetObjectVersion"]
          Resource = [for b, p in f.buckets_read : p == "*" ? "${module.manifest.bucket_arns[b]}/*" : "${module.manifest.bucket_arns[b]}/${p}"]
        },
        {
          Effect   = "Allow"
          Action   = ["s3:ListBucket"]
          Resource = [for b in keys(f.buckets_read) : module.manifest.bucket_arns[b]]
        },
      ],
      length(f.buckets_write) == 0 ? [] : [{
        Effect   = "Allow"
        Action   = contains(keys(f.buckets_write), "audit-s3") ? ["s3:PutObject", "s3:PutObjectRetention"] : ["s3:PutObject"]
        Resource = [for b, p in f.buckets_write : p == "*" ? "${module.manifest.bucket_arns[b]}/*" : "${module.manifest.bucket_arns[b]}/${p}"]
      }],
      length(f.buckets_read) + length(f.buckets_write) == 0 ? [] : [{
        Effect   = "Allow"
        Action   = length(f.buckets_write) == 0 ? ["kms:Decrypt", "kms:DescribeKey"] : ["kms:Decrypt", "kms:DescribeKey", "kms:Encrypt", "kms:GenerateDataKey"]
        Resource = [local.stack.kms_key_arn]
      }],
      length(f.invokes) == 0 ? [] : [{
        Effect   = "Allow"
        Action   = ["lambda:InvokeFunction"]
        Resource = [for t in f.invokes : module.manifest.function_arns[t]]
      }],
      flatten([for p in f.provider : local.provider_statements[p]]),
    )
  }
}

resource "aws_iam_role" "this" {
  for_each = local.deployed

  name = module.manifest.function_names[each.key]

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
      Condition = { StringEquals = { "aws:SourceAccount" = local.account_id } }
    }]
  })
}

resource "aws_iam_role_policy" "this" {
  for_each = local.deployed

  name   = "function"
  role   = aws_iam_role.this[each.key].id
  policy = jsonencode({ Version = "2012-10-17", Statement = local.policy_statements[each.key] })
}

# Empty container only. The value is set by hand and never enters state (docs/OPENTOFU.md, M10).
resource "aws_secretsmanager_secret" "channel_signing" {
  count = contains(keys(local.deployed), "wa-adapter") ? 1 : 0

  name                    = local.channel_signing_secret_name
  description             = "Signing key for the WhatsApp channel webhook. Value set manually."
  recovery_window_in_days = 7
}
