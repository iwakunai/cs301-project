variable "name" {
  description = "Work queue name."
  type        = string
}

variable "dlq_name" {
  description = "Name of the matching dead-letter queue."
  type        = string
}

variable "queue_arn" {
  description = "ARN of the work queue, built by the caller from names so the queue and its DLQ policies have no create-time cycle."
  type        = string
}

variable "dlq_arn" {
  description = "ARN of the dead-letter queue (built from names, see queue_arn)."
  type        = string
}

variable "max_receive" {
  description = "Deliveries before a message moves to the DLQ."
  type        = number

  validation {
    condition     = var.max_receive >= 1 && var.max_receive <= 1000
    error_message = "maxReceiveCount must be between 1 and 1000."
  }
}

variable "visibility_timeout_seconds" {
  description = "Must cover the consumer's timeout (the caller passes six times it)."
  type        = number

  validation {
    condition     = var.visibility_timeout_seconds >= 0 && var.visibility_timeout_seconds <= 43200
    error_message = "SQS visibility timeout is capped at 12 hours."
  }
}

variable "retention_seconds" {
  description = "Message retention on the work queue."
  type        = number
  default     = 345600
}

variable "dlq_retention_seconds" {
  description = "Message retention on the DLQ; the maximum is 14 days."
  type        = number
  default     = 1209600
}
