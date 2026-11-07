variable "project" {
  description = "Short project name used in resource names and tags."
  type        = string
  default     = "g4t1-crm"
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
  description = "Domain for the SPA, API and SES identity. The API is served at api.<domain_name>."
  type        = string
}

variable "hosted_zone_name" {
  description = "Name of the Route 53 public hosted zone that already exists in this account (for example itsag1t7.com). Required: the stack looks it up and only adds and removes its own records in it. It never creates a hosted zone or registers a domain, and it never deletes either, so destroying the stack cannot remove them."
  type        = string

  validation {
    condition     = length(var.hosted_zone_name) > 0 && (var.domain_name == var.hosted_zone_name || endswith(var.domain_name, ".${var.hosted_zone_name}"))
    error_message = "domain_name must be hosted_zone_name or a subdomain of it."
  }
}

variable "availability_zones" {
  description = "Exactly two Singapore AZs for the private database subnets."
  type        = list(string)
  default     = ["ap-southeast-1a", "ap-southeast-1b"]

  validation {
    condition     = length(var.availability_zones) == 2 && length(distinct(var.availability_zones)) == 2
    error_message = "Provide exactly two distinct availability zones."
  }
}

variable "vpc_cidr" {
  description = "CIDR for the database-only VPC."
  type        = string
  default     = "10.20.0.0/16"
}

variable "db_engine_version" {
  description = "Aurora PostgreSQL engine version. Null lets AWS pick its default; pin and confirm Data API support before any apply."
  type        = string
  default     = null
}

variable "db_min_acu" {
  description = "Aurora Serverless v2 minimum capacity (standing cost; see docs/OPENTOFU.md)."
  type        = number
  default     = 0.5
}

variable "db_max_acu" {
  description = "Aurora Serverless v2 maximum capacity."
  type        = number
  default     = 4
}

variable "db_backup_retention_days" {
  description = "Automated backup retention in days (supports point-in-time restore tests)."
  type        = number
  default     = 1
}

variable "db_deletion_protection" {
  description = "Keep true until teardown is explicitly authorized."
  type        = bool
  default     = true
}

variable "db_skip_final_snapshot" {
  description = "Set true only for authorized no-retention teardown."
  type        = bool
  default     = false
}

variable "audit_default_retention_days" {
  description = "Default GOVERNANCE retention for the protected audit bucket. 0 sets no default (the writer supplies per-object retention). Never Compliance mode."
  type        = number
  default     = 0

  validation {
    condition     = var.audit_default_retention_days >= 0
    error_message = "Retention days cannot be negative."
  }
}

variable "local_dev_callback_urls" {
  description = "Optional localhost OAuth callback URLs for development. Empty by default; only http://localhost URLs are accepted."
  type        = list(string)
  default     = []

  validation {
    condition     = alltrue([for u in var.local_dev_callback_urls : startswith(u, "http://localhost")])
    error_message = "Only http://localhost callback URLs may be supplied here."
  }
}

variable "cognito_deletion_protection" {
  description = "Keep true until teardown is explicitly authorized."
  type        = bool
  default     = true
}

variable "alert_email" {
  description = "Address for budget and alarm alerts. The SNS email subscription stays pending until the recipient confirms it (M13)."
  type        = string

  validation {
    condition     = can(regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$", var.alert_email))
    error_message = "alert_email must be a valid email address."
  }
}

variable "budget_usd" {
  description = "Monthly cost budget limit in USD. An alert is not a spending cap."
  type        = number
  default     = 400
}

variable "create_cloudtrail" {
  description = "Set false if an organization trail already records this account's management events."
  type        = bool
  default     = true
}

variable "inbound_email_enabled" {
  description = "Provision shared email resources: MX, active SES receipt rule set and B05 -> mime-q. Off by default; inspect the region's active rule set before enabling. Receipt remains paused until inbound_email_accepting."
  type        = bool
  default     = false
}

variable "inbound_email_accepting" {
  description = "Allow the provisioned SES rule to receive new mail. False pauses receipt without removing mail resources or accepted data. Enable only in a reviewed activation after the fixed adapter is deployed."
  type        = bool
  default     = false

  validation {
    condition     = !var.inbound_email_accepting || var.inbound_email_enabled
    error_message = "Receiving requires inbound_email_enabled; provision shared email infrastructure first."
  }
}

variable "inbound_email_local_part" {
  description = "Exact shared recipient local part; no wildcard, plus alias, whitespace or header characters. Staff identities do not create mailboxes."
  type        = string
  default     = "crm"

  validation {
    condition     = can(regex("^[a-z0-9]([a-z0-9._-]{0,62}[a-z0-9])?$", var.inbound_email_local_part)) && !strcontains(var.inbound_email_local_part, "..")
    error_message = "Use a lowercase shared local part of 1-64 characters, with letters, digits, dots, underscores or hyphens; no consecutive dots."
  }
}

variable "inbound_email_subdomain" {
  description = "Label under domain_name that receives client email (D-CH4: inbox -> inbox.<domain_name>). The apex stays free for a mailbox provider."
  type        = string
  default     = "inbox"

  validation {
    condition     = can(regex("^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$", var.inbound_email_subdomain))
    error_message = "One DNS label: lowercase letters, digits and hyphens."
  }
}
