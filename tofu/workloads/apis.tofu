# Two APIs. (1) The CRM REST API fronts Core: a Cognito authorizer on every route except /health
# and the HMAC-verified WhatsApp webhook. Core still validates the token and re-resolves the
# current active staff row on every request. (2) An independent HTTP API exposes the mock source
# with IAM (SigV4) authorization; the source side never gets CRM SQL access.
#
# PROPOSED / needs live acceptance: Cognito authorizer scope handling for access tokens
# (authorization_scopes accepts hosted and SDK access-token scopes), the webhook path /api/v1/channels/whatsapp (transport C11
# is undecided), and stage throttling values. Account-level API Gateway access logging needs a
# singleton CloudWatch role and is intentionally not created here.

locals {
  api_hostname   = "api.${var.domain_name}"
  crm_enabled    = contains(keys(local.deployed), "core")
  wa_enabled     = contains(keys(local.deployed), "wa-adapter")
  source_enabled = contains(keys(local.deployed), "manifest")

  # parent is "root" or the key of one of the three fixed path segments below.
  crm_routes = merge(
    local.crm_enabled ? {
      proxy  = { parent = "v1", path_part = "{proxy+}", http_method = "ANY", auth = "COGNITO_USER_POOLS", function = "core" }
      health = { parent = "root", path_part = "health", http_method = "GET", auth = "NONE", function = "core" }
    } : {},
    local.crm_enabled && local.wa_enabled ? {
      whatsapp = { parent = "channels", path_part = "whatsapp", http_method = "POST", auth = "NONE", function = "wa-adapter" }
    } : {},
  )

  api_functions = toset(concat(
    [for r in local.crm_routes : r.function],
    local.source_enabled ? ["manifest"] : [],
  ))

  crm_parent_ids = local.crm_enabled ? {
    root     = aws_api_gateway_rest_api.crm[0].root_resource_id
    v1       = aws_api_gateway_resource.v1[0].id
    channels = aws_api_gateway_resource.channels[0].id
  } : {}
}

resource "aws_api_gateway_rest_api" "crm" {
  count = local.crm_enabled ? 1 : 0

  name = "${var.project}-${var.environment}-crm"

  endpoint_configuration {
    types = ["REGIONAL"]
  }
}

resource "aws_api_gateway_authorizer" "cognito" {
  count = local.crm_enabled ? 1 : 0

  name            = "cognito"
  rest_api_id     = aws_api_gateway_rest_api.crm[0].id
  type            = "COGNITO_USER_POOLS"
  provider_arns   = local.cognito_provider_arns
  identity_source = "method.request.header.Authorization"
  lifecycle {
    precondition {
      condition     = var.assessment_rollout != "active" || try(local.assessment_identity.pool_id, "") != ""
      error_message = "Stage assessment infrastructure before planning active API access."
    }
  }
}

resource "aws_api_gateway_resource" "api" {
  count = local.crm_enabled ? 1 : 0

  rest_api_id = aws_api_gateway_rest_api.crm[0].id
  parent_id   = aws_api_gateway_rest_api.crm[0].root_resource_id
  path_part   = "api"
}

resource "aws_api_gateway_resource" "v1" {
  count = local.crm_enabled ? 1 : 0

  rest_api_id = aws_api_gateway_rest_api.crm[0].id
  parent_id   = aws_api_gateway_resource.api[0].id
  path_part   = "v1"
}

resource "aws_api_gateway_resource" "channels" {
  count = local.crm_enabled ? 1 : 0

  rest_api_id = aws_api_gateway_rest_api.crm[0].id
  parent_id   = aws_api_gateway_resource.v1[0].id
  path_part   = "channels"
}

resource "aws_api_gateway_resource" "leaf" {
  for_each = local.crm_routes

  rest_api_id = aws_api_gateway_rest_api.crm[0].id
  parent_id   = local.crm_parent_ids[each.value.parent]
  path_part   = each.value.path_part
}

locals {
  # API Gateway accepts a matching scope. Retain hosted access during rollout/rollback.
  crm_access_scopes = ["openid", "aws.cognito.signin.user.admin"]
}

resource "aws_api_gateway_method" "crm" {
  for_each = local.crm_routes

  rest_api_id          = aws_api_gateway_rest_api.crm[0].id
  resource_id          = aws_api_gateway_resource.leaf[each.key].id
  http_method          = each.value.http_method
  authorization        = each.value.auth
  authorizer_id        = each.value.auth == "COGNITO_USER_POOLS" ? aws_api_gateway_authorizer.cognito[0].id : null
  authorization_scopes = each.value.auth == "COGNITO_USER_POOLS" ? local.crm_access_scopes : null
}

resource "aws_api_gateway_integration" "crm" {
  for_each = local.crm_routes

  rest_api_id             = aws_api_gateway_rest_api.crm[0].id
  resource_id             = aws_api_gateway_resource.leaf[each.key].id
  http_method             = aws_api_gateway_method.crm[each.key].http_method
  type                    = "AWS_PROXY"
  integration_http_method = "POST"
  uri                     = "arn:aws:apigateway:${local.region}:lambda:path/2015-03-31/functions/${module.manifest.function_arns[each.value.function]}/invocations"
}

resource "aws_api_gateway_deployment" "crm" {
  count = local.crm_enabled ? 1 : 0

  rest_api_id = aws_api_gateway_rest_api.crm[0].id

  triggers = {
    redeploy = sha1(jsonencode([local.crm_routes, local.cognito_provider_arns, local.crm_access_scopes]))
  }

  lifecycle {
    create_before_destroy = true
  }

  depends_on = [aws_api_gateway_integration.crm]
}

resource "aws_api_gateway_stage" "crm" {
  count = local.crm_enabled ? 1 : 0

  rest_api_id   = aws_api_gateway_rest_api.crm[0].id
  deployment_id = aws_api_gateway_deployment.crm[0].id
  stage_name    = "live"
}

resource "aws_api_gateway_method_settings" "crm" {
  count = local.crm_enabled ? 1 : 0

  rest_api_id = aws_api_gateway_rest_api.crm[0].id
  stage_name  = aws_api_gateway_stage.crm[0].stage_name
  method_path = "*/*"

  settings {
    throttling_rate_limit  = var.api_rate_limit
    throttling_burst_limit = var.api_burst_limit
  }
}

resource "aws_api_gateway_domain_name" "crm" {
  count = local.crm_enabled ? 1 : 0

  domain_name              = local.api_hostname
  regional_certificate_arn = local.stack.cert_arn_api
  security_policy          = "TLS_1_2"

  endpoint_configuration {
    types = ["REGIONAL"]
  }
}

resource "aws_api_gateway_base_path_mapping" "crm" {
  count = local.crm_enabled ? 1 : 0

  api_id      = aws_api_gateway_rest_api.crm[0].id
  stage_name  = aws_api_gateway_stage.crm[0].stage_name
  domain_name = aws_api_gateway_domain_name.crm[0].domain_name
}

# Independent mock-source API: IAM (SigV4) only.
resource "aws_apigatewayv2_api" "source" {
  count = local.source_enabled ? 1 : 0

  name          = "${var.project}-${var.environment}-source"
  protocol_type = "HTTP"
}

resource "aws_apigatewayv2_integration" "source" {
  count = local.source_enabled ? 1 : 0

  api_id                 = aws_apigatewayv2_api.source[0].id
  integration_type       = "AWS_PROXY"
  integration_uri        = module.manifest.function_arns["manifest"]
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "source" {
  count = local.source_enabled ? 1 : 0

  api_id             = aws_apigatewayv2_api.source[0].id
  route_key          = "ANY /{proxy+}"
  authorization_type = "AWS_IAM"
  target             = "integrations/${aws_apigatewayv2_integration.source[0].id}"
}

resource "aws_apigatewayv2_stage" "source" {
  count = local.source_enabled ? 1 : 0

  api_id      = aws_apigatewayv2_api.source[0].id
  name        = "$default"
  auto_deploy = true

  default_route_settings {
    throttling_rate_limit  = 20
    throttling_burst_limit = 40
  }
}

# Only API Gateway may invoke these three functions over HTTP.
resource "aws_lambda_permission" "api" {
  for_each = local.api_functions

  statement_id  = "AllowApiGateway"
  action        = "lambda:InvokeFunction"
  function_name = module.manifest.function_names[each.key]
  principal     = "apigateway.amazonaws.com"
  source_arn    = each.key == "manifest" ? "${aws_apigatewayv2_api.source[0].execution_arn}/*/*" : "${aws_api_gateway_rest_api.crm[0].execution_arn}/*/*"

  depends_on = [module.function]
}

# Fetch is the only caller of the source API. Its ARN exists only after creation, so this policy is
# separate from the generated per-function policies.
resource "aws_iam_role_policy" "fetch_source_api" {
  count = local.source_enabled && contains(keys(local.deployed), "fetch") ? 1 : 0

  name = "source-api"
  role = aws_iam_role.this["fetch"].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["execute-api:Invoke"]
      Resource = ["${aws_apigatewayv2_api.source[0].execution_arn}/*/*"]
    }]
  })
}

output "crm_api_url" {
  value = local.crm_enabled ? "https://${local.api_hostname}" : null
}

output "source_api_url" {
  value = one(aws_apigatewayv2_api.source[*].api_endpoint)
}
