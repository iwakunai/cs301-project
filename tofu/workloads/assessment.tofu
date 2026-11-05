variable "assessment_rollout" {
  type    = string
  default = "disabled"
  validation {
    condition     = contains(["disabled", "staged", "active"], var.assessment_rollout)
    error_message = "assessment_rollout must be disabled, staged or active."
  }
}

locals {
  assessment_identity = try(local.stack.assessment_identity, {})
  assessment_active   = var.assessment_rollout == "active" && try(local.assessment_identity.pool_id, "") != ""
  cognito_provider_arns = concat([local.stack.cognito_user_pool_arn],
  local.assessment_active ? [local.assessment_identity.pool_arn] : [])
}

check "assessment_activation_requires_staged_resources" {
  assert {
    condition     = var.assessment_rollout != "active" || try(local.assessment_identity.pool_id, "") != ""
    error_message = "Deploy staged assessment infrastructure before planning activation; the separate pool must already exist."
  }
}
