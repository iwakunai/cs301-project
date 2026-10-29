variable "project" {
  type    = string
  default = "scrooge-crm"
}

variable "environment" {
  type = string
}

variable "owner" {
  type = string
}

variable "allowed_account_id" {
  description = "The only AWS account this stack may touch."
  type        = string

  validation {
    condition     = can(regex("^[0-9]{12}$", var.allowed_account_id))
    error_message = "allowed_account_id must be a 12-digit AWS account ID."
  }
}

variable "domain_name" {
  description = "Same domain as the foundation stack."
  type        = string
}

variable "foundation_state" {
  description = "Where the foundation stack's state lives (read-only remote state)."
  type = object({
    bucket = string
    key    = string
    region = string
  })
}

variable "enabled_slices" {
  description = "Slices to deploy: their functions, roles and log groups exist only while listed. Enable one slice at a time, after its handlers exist."
  type        = set(string)
  default     = []

  validation {
    condition     = alltrue([for s in var.enabled_slices : contains(["core-audit", "imports", "channels", "documents-audio", "ai", "reminders-kyc-notify"], s)])
    error_message = "Unknown slice. Valid: core-audit, imports, channels, documents-audio, ai, reminders-kyc-notify."
  }
}

variable "image_digests" {
  description = "Function ID => image digest (sha256:...) pushed to the ECR repository. No default: digests come from a release step (docs/OPENTOFU.md, M11)."
  type        = map(string)

  validation {
    condition     = alltrue([for k, d in var.image_digests : can(regex("^sha256:[a-f0-9]{64}$", d))])
    error_message = "Every image must be referenced by an immutable sha256 digest, not a tag."
  }
}

variable "event_sources_enabled" {
  description = "Master switch for SQS event-source mappings of deployed functions."
  type        = bool
  default     = false
}

variable "schedules_enabled" {
  description = "Master switch for Scheduler schedules of deployed functions. Off means every schedule is DISABLED."
  type        = bool
  default     = false
}

variable "reserved_concurrency" {
  description = "Function ID => reserved concurrent executions. Leave empty until the account concurrency quota is raised (docs/OPENTOFU.md, M7)."
  type        = map(number)
  default     = {}
}

variable "bedrock_model_arn" {
  description = "Singapore foundation-model ARN the AI worker may invoke. Empty grants no Bedrock access."
  type        = string
  default     = ""

  validation {
    condition     = var.bedrock_model_arn == "" || can(regex("^arn:aws:bedrock:ap-southeast-1::foundation-model/[A-Za-z0-9._:-]+$", var.bedrock_model_arn))
    error_message = "Use an in-region ap-southeast-1 foundation-model ARN; cross-region inference profiles are not approved."
  }
}

variable "lambda_architecture" {
  description = "Must match the architecture the images were built for."
  type        = string
  default     = "arm64"

  validation {
    condition     = contains(["arm64", "x86_64"], var.lambda_architecture)
    error_message = "lambda_architecture must be arm64 or x86_64."
  }
}

variable "log_retention_days" {
  description = "CloudWatch log retention for function logs."
  type        = number
  default     = 14
}

variable "api_rate_limit" {
  description = "Steady-state requests per second for the CRM API stage. Provisional until the load test."
  type        = number
  default     = 150
}

variable "api_burst_limit" {
  description = "Burst requests for the CRM API stage. Provisional until the load test."
  type        = number
  default     = 300
}
