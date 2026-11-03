variable "name" {
  description = "Globally unique bucket name."
  type        = string
}

variable "sse" {
  description = "\"kms\" encrypts with kms_key_arn; \"s3\" uses SSE-S3 (needed where CloudFront OAC reads the bucket)."
  type        = string

  validation {
    condition     = contains(["kms", "s3"], var.sse)
    error_message = "sse must be \"kms\" or \"s3\"."
  }
}

variable "kms_key_arn" {
  description = "Key used when sse = \"kms\"."
  type        = string
  default     = null

  validation {
    condition     = var.sse != "kms" || var.kms_key_arn != null
    error_message = "kms_key_arn is required when sse = \"kms\"."
  }
}

variable "versioned" {
  type = bool
}

variable "object_lock" {
  description = "Enable Object Lock when the bucket is created. It cannot be added later."
  type        = bool
  default     = false
}

variable "default_retention_days" {
  description = "Default GOVERNANCE retention in days; 0 sets no default. Never Compliance mode."
  type        = number
  default     = 0

  validation {
    condition     = var.default_retention_days >= 0
    error_message = "Retention days cannot be negative."
  }

  validation {
    condition     = var.default_retention_days == 0 || (var.object_lock && var.versioned)
    error_message = "A default retention needs object_lock and versioned."
  }
}

variable "policy_statements" {
  description = "Bucket-specific policy statements, appended to the always-present TLS-only deny. Kept with the caller so security policy stays reviewable next to the manifest."
  type        = any
  default     = []
}

variable "cors_origins" {
  description = "Exact origins allowed to PUT/GET straight from a browser. Empty means no CORS configuration."
  type        = list(string)
  default     = []

  validation {
    condition     = !contains(var.cors_origins, "*")
    error_message = "CORS must name exact origins, not \"*\"."
  }
}

variable "abort_incomplete_multipart_days" {
  type    = number
  default = 7
}
