variable "function_name" {
  type = string
}

variable "role_arn" {
  description = "Execution role. Roles and policies stay with the caller (least privilege is per function, not per image)."
  type        = string
}

variable "image_uri" {
  description = "Repository URL of the shared image repository, without a tag or digest."
  type        = string
}

variable "image_digest" {
  description = "Immutable sha256 digest of the image to run. Tags are never accepted."
  type        = string

  validation {
    condition     = can(regex("^sha256:[a-f0-9]{64}$", var.image_digest))
    error_message = "image_digest must be a sha256 digest. A missing image_digests entry for this function ends up here as an empty string."
  }
}

variable "handler_command" {
  description = "Image command that selects the handler module, e.g. [\"app.lambda_handlers.core.handler\"]."
  type        = list(string)
}

variable "architecture" {
  type    = string
  default = "arm64"

  validation {
    condition     = contains(["arm64", "x86_64"], var.architecture)
    error_message = "architecture must be arm64 or x86_64."
  }
}

variable "timeout_seconds" {
  type = number

  validation {
    condition     = var.timeout_seconds >= 1 && var.timeout_seconds <= 900
    error_message = "Lambda timeout is 1 to 900 seconds."
  }
}

variable "memory_mb" {
  type = number

  validation {
    condition     = var.memory_mb >= 128 && var.memory_mb <= 10240
    error_message = "Lambda memory is 128 to 10240 MB."
  }
}

variable "reserved_concurrency" {
  description = "Reserved concurrent executions, or null for none. Reserving takes capacity from the account-wide pool."
  type        = number
  default     = null
}

variable "provisioned_concurrency" {
  description = "Pre-warmed execution environments (0 = none). Publishes a version, so use sparingly: it bills while idle."
  type        = number
  default     = 0

  validation {
    condition     = var.provisioned_concurrency >= 0
    error_message = "Provisioned concurrency cannot be negative."
  }
}

variable "environment" {
  description = "Environment variables. References only (ARNs, IDs, names), never secret values."
  type        = map(string)
  default     = {}
}

variable "log_retention_days" {
  type    = number
  default = 14
}
