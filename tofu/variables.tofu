variable "project" {
  description = "Short project name used in resource names and tags."
  type        = string
  default     = "scrooge-crm"
}

variable "environment" {
  description = "Environment name. The fixed allocation covers exactly one environment."
  type        = string
}

variable "owner" {
  description = "Team or person accountable for the resources (tag value)."
  type        = string
}

variable "allowed_account_id" {
  description = "The only AWS account these stacks may touch. Confirm it before any plan."
  type        = string

  validation {
    condition     = can(regex("^[0-9]{12}$", var.allowed_account_id))
    error_message = "allowed_account_id must be a 12-digit AWS account ID."
  }
}

variable "domain_name" {
  description = "Route 53 domain for the SPA, API and SES identity."
  type        = string
}
