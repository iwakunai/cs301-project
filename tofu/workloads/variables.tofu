variable "project" {
  type    = string
  default = "g4t1-crm"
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
    condition     = alltrue([for s in var.enabled_slices : contains(["core-audit", "imports", "channels", "transcribe", "textract", "documents-audio", "ai", "reminders-kyc-notify"], s)])
    error_message = "Unknown slice. Valid: core-audit, imports, channels, transcribe, textract, documents-audio, ai, reminders-kyc-notify."
  }

  # Without a model the ai-worker would deploy with no BEDROCK_MODEL_ARN and no Bedrock grant (functions.tofu, iam.tofu).
  validation {
    condition     = !contains(var.enabled_slices, "ai") || var.bedrock_model_arn != ""
    error_message = "The ai slice needs bedrock_model_arn (the reviewed Singapore foundation model or APAC inference profile, also listed in backend/app/aws/providers.py APPROVED_BEDROCK_MODELS)."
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

variable "email_intake_available" {
  description = "Publish shared receiving address and notification Reply-To only after operator acceptance. Requires foundation receipt active and the email-adapter/mime-q consumer enabled. This is configured availability, not a health probe."
  type        = bool
  default     = false
}

variable "event_source_state_overrides" {
  description = "Queue key => enabled, preserving the global switch for other mappings. Start audio-q/audio-result-q false during deployment."
  type        = map(bool)
  default     = {}
  validation {
    condition     = alltrue([for k in keys(var.event_source_state_overrides) : contains(["ingestion", "mime-q", "audio-q", "audio-result-q", "ai-q", "reminder-q", "doc-q", "doc-result-q", "kyc-q", "notify-q", "feedback-q", "auth-q", "audit-q"], k)])
    error_message = "Queue override keys must be manifest work queues."
  }
}

variable "transcribe_event_source_state_overrides" {
  description = "Audio-only settings supplied by the shipped Transcribe rollout profiles. Merged with event_source_state_overrides so the profile cannot erase mail or other queue controls."
  type        = map(bool)
  default     = {}
  validation {
    condition     = alltrue([for k in keys(var.transcribe_event_source_state_overrides) : contains(["audio-q", "audio-result-q"], k)])
    error_message = "Transcribe rollout profiles may override only audio-q and audio-result-q."
  }
}

variable "transcribe_language_code" {
  type    = string
  default = "en-GB"
  validation {
    condition     = contains(["en-GB", "en-US"], var.transcribe_language_code)
    error_message = "Use a reviewed supported English language: en-GB or en-US."
  }
}

variable "transcribe_publication_enabled" {
  description = "Optional staged/active AUDIO publisher override. Null follows enabled_job_kinds; otherwise retain the observed AUDIT/IMPORT baseline and every configured non-audio kind, then remove/add AUDIO."
  type        = bool
  default     = null
  validation {
    condition     = var.transcribe_publication_enabled == null || (contains(var.enabled_slices, "core-audit") && contains(var.enabled_slices, "imports") && (contains(var.enabled_slices, "transcribe") || contains(var.enabled_slices, "documents-audio")))
    error_message = "The audio rollout override requires core-audit, imports and both audio workers."
  }
}

variable "transcribe_intake_enabled" {
  description = "Enable new browser AUDIO registrations only after worker acceptance."
  type        = bool
  default     = false
  validation {
    condition     = !var.transcribe_intake_enabled || (contains(var.enabled_slices, "core-audit") && (contains(var.enabled_slices, "transcribe") || contains(var.enabled_slices, "documents-audio")) && coalesce(var.transcribe_publication_enabled, contains(var.enabled_job_kinds, "AUDIO")))
    error_message = "Audio intake requires core-audit, both audio workers and AUDIO publication."
  }
}

variable "transcribe_max_inflight" {
  type    = number
  default = 2
  validation {
    condition     = contains([1, 2], var.transcribe_max_inflight)
    error_message = "Provider admission is limited to one or two outstanding jobs."
  }
}

variable "schedules_enabled" {
  description = "Master switch for Scheduler schedules of deployed functions. Off means every schedule is DISABLED."
  type        = bool
  default     = false
}

variable "schedule_state_overrides" {
  description = "Schedule key => enabled, overriding schedules_enabled for that schedule (e.g. { lifecycle-repair = false } until staff disable is verified end to end in the account)."
  type        = map(bool)
  default     = {}

  validation {
    condition     = alltrue([for k in keys(var.schedule_state_overrides) : contains(["import-fetch", "reminder-due", "kyc-due", "outbox-publish", "audit-repair", "lifecycle-repair", "audio-start-repair", "audio-result-repair", "doc-start-repair", "doc-result-repair"], k)])
    error_message = "schedule_state_overrides keys must be manifest schedule names."
  }
}

variable "enabled_job_kinds" {
  description = "Job kinds the publisher sends to SQS (ENABLED_JOB_KINDS). Add a kind only when its consumer slice is deployed."
  type        = list(string)
  default     = ["AUDIT"]

  validation {
    condition     = length(var.enabled_job_kinds) > 0 && alltrue([for k in var.enabled_job_kinds : contains(["AUDIT", "IMPORT", "AUDIO", "REMINDER", "KYC_REVIEW", "NOTIFICATION", "AI", "DOCUMENT"], k)])
    error_message = "The publisher code maps only AUDIT, IMPORT, AUDIO, REMINDER, KYC_REVIEW, NOTIFICATION, AI and DOCUMENT to a queue (backend/app/lambda_handlers/publisher.py QUEUE_ENV)."
  }

  # ai-q is consumed only by the ai slice's worker.
  validation {
    condition     = !contains(var.enabled_job_kinds, "AI") || contains(var.enabled_slices, "ai")
    error_message = "AI needs the ai slice in enabled_slices (its worker consumes ai-q)."
  }

  # reminder-q, kyc-q and notify-q are consumed only by the reminders-kyc-notify slice.
  validation {
    condition     = length(setintersection(toset(var.enabled_job_kinds), toset(["REMINDER", "KYC_REVIEW", "NOTIFICATION"]))) == 0 || contains(var.enabled_slices, "reminders-kyc-notify")
    error_message = "REMINDER, KYC_REVIEW and NOTIFICATION need the reminders-kyc-notify slice in enabled_slices."
  }

  # IMPORT goes to the ingestion queue, which only the imports slice's processor consumes.
  validation {
    condition     = !contains(var.enabled_job_kinds, "IMPORT") || contains(var.enabled_slices, "imports")
    error_message = "IMPORT needs the imports slice in enabled_slices (its processor consumes the ingestion queue)."
  }
  validation {
    condition     = !contains(var.enabled_job_kinds, "AUDIO") || (contains(var.enabled_slices, "core-audit") && (contains(var.enabled_slices, "transcribe") || contains(var.enabled_slices, "documents-audio")))
    error_message = "AUDIO requires core-audit and the transcribe alias or documents-audio slice."
  }
}

variable "account_concurrency_limit" {
  description = "The account's Lambda concurrency quota. AWS keeps at least 100 of it unreserved, so reservations may total at most this minus 100. New accounts can start far lower than the default 1000 (docs/OPENTOFU.md, M7)."
  type        = number
  default     = 1000
}

variable "reserved_concurrency" {
  description = "Function ID => reserved concurrent executions. Leave empty until the account concurrency quota is raised (docs/OPENTOFU.md, M7)."
  type        = map(number)
  default     = {}

  validation {
    condition     = sum(concat([0], values(var.reserved_concurrency))) <= var.account_concurrency_limit - 100
    error_message = "Reserved concurrency may total at most account_concurrency_limit minus 100; AWS keeps 100 unreserved."
  }
}

variable "function_scaling" {
  description = "Function ID => scaling overrides on top of the manifest. provisioned_concurrency pre-warms environments (bills while idle); max_queue_concurrency (2-1000) caps parallel invocations the function's queue may cause. Reserved concurrency is separate (reserved_concurrency)."
  type = map(object({
    provisioned_concurrency = optional(number)
    max_queue_concurrency   = optional(number)
  }))
  default = {}
}

variable "bedrock_model_arn" {
  description = "Singapore foundation-model or APAC inference-profile ARN the AI worker may invoke. Empty grants no Bedrock access."
  type        = string
  default     = ""

  validation {
    condition     = var.bedrock_model_arn == "" || can(regex("^arn:aws:bedrock:ap-southeast-1:(:foundation-model/[A-Za-z0-9._:-]+|[0-9]{12}:inference-profile/apac\\.[A-Za-z0-9._:-]+)$", var.bedrock_model_arn))
    error_message = "Use an ap-southeast-1 foundation-model ARN or an APAC inference profile called from ap-southeast-1; other profiles, such as us. or global., are not approved."
  }
}

variable "edge_origin_key" {
  description = "Shared secret CloudFront sends to the API origin as X-CRM-Edge-Key. With it, Core trusts CloudFront-Viewer-Address for the audit source IP; a direct caller of the API hostname cannot fake one. Empty turns this off: the managed origin request policy stays and audit rows show NOT_CAPTURED. Supply it as TF_VAR_edge_origin_key from a secret, not in the tfvars file."
  type        = string
  default     = ""
  sensitive   = true

  validation {
    condition     = var.edge_origin_key == "" || can(regex("^[A-Za-z0-9._~+/=-]{32,128}$", var.edge_origin_key))
    error_message = "Use 32 to 128 characters from A-Z a-z 0-9 . _ ~ + / = - (a header-safe random string), or leave it empty."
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

variable "ses_from_local_part" {
  description = "Local part of the notify-worker sender address; the domain is var.domain_name, the SES domain identity."
  type        = string
  default     = "no-reply"

  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9._-]{0,63}$", var.ses_from_local_part))
    error_message = "Use a plain lowercase local part such as no-reply."
  }
}

variable "ses_sandbox_recipients" {
  description = "Verified recipient email identities notify-worker may send to while the account's SES sandbox is on. Empty once SES production access is granted (docs/OPENTOFU.md, M5)."
  type        = list(string)
  default     = []

  validation {
    condition     = alltrue([for r in var.ses_sandbox_recipients : can(regex("^[^\\s@]+@[^\\s@]+\\.[^\\s@]+$", r))])
    error_message = "Each sandbox recipient must be an email address."
  }
}

variable "textract_publication_enabled" {
  description = "Publish DOCUMENT only after the staged OCR workers and pending attachment backlog are reviewed. Other publisher kinds are preserved."
  type        = bool
  default     = false
  validation {
    condition     = !var.textract_publication_enabled || (contains(var.enabled_slices, "core-audit") && (contains(var.enabled_slices, "textract") || contains(var.enabled_slices, "documents-audio")))
    error_message = "DOCUMENT publication requires core-audit and both document workers."
  }
}
variable "textract_intake_enabled" {
  description = "Accept new browser DOCUMENT uploads only after OCR activation acceptance."
  type        = bool
  default     = false
  validation {
    condition     = !var.textract_intake_enabled || var.textract_publication_enabled
    error_message = "Document intake requires DOCUMENT publication."
  }
}
variable "textract_processing_enabled" {
  description = "Enable only document queue mappings and repair schedules, preserving other workloads."
  type        = bool
  default     = false
  validation {
    condition     = !var.textract_publication_enabled || var.textract_processing_enabled
    error_message = "DOCUMENT publication requires document processing mappings and repair enabled."
  }
}
variable "textract_max_inflight" {
  type    = number
  default = 2
  validation {
    condition     = contains([1, 2], var.textract_max_inflight)
    error_message = "Textract outstanding jobs are bounded to one or two."
  }
}
