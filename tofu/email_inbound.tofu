# Inbound client email (channels slice; docs/aws-channels/DECISIONS.md D-CH2, D-CH4, D-CH5).
# Diagram F4.1: SES receipt rule -> S3 action writes MIME to B05 raw/ -> ObjectCreated -> mime-q ->
# email-adapter. Everything here exists only while inbound_email_enabled is true.
#
# - The MX for inbox.<domain_name> points at the Singapore SES inbound endpoint. The apex keeps no MX.
# - The rule set is this stack's own and is made active, even when its rule is paused. SES allows
#   one active set per region: inspect the current account before provisioning; old observations expire.
# - The S3 action leaves KmsKeyArn unset (manifest B05): the bucket's default SSE-KMS encrypts the
#   object, so SES needs the key-policy grant in kms.tofu, scoped to this rule.
# - Scanning is always on: the email-adapter trusts only the topmost SES verdict headers and refuses
#   mail without them, so SES must add them to every message.
# - The B05 notification is the one S3 notification the repository allows (the deploy script and
#   crm-checks.yml fail on any other). It cannot loop: email-adapter only reads B05.
#
# PROPOSED / needs live acceptance: SES writing to the KMS-encrypted bucket with this key policy, the
# verdict headers in the stored MIME, and the S3 event shape on mime-q.

locals {
  inbound_enabled = var.inbound_email_enabled ? 1 : 0
  inbound_domain  = "${var.inbound_email_subdomain}.${var.domain_name}"
  inbound_address = "${var.inbound_email_local_part}@${local.inbound_domain}"
  inbound_email = {
    provisioned = var.inbound_email_enabled
    accepting   = var.inbound_email_enabled && var.inbound_email_accepting
    address     = var.inbound_email_enabled ? local.inbound_address : null
  }
  receipt_rule_set_name = "${var.project}-${var.environment}-inbound"
  receipt_rule_name     = "inbox-to-raw-mime"
  receipt_rule_arn      = "arn:aws:ses:${local.region}:${var.allowed_account_id}:receipt-rule-set/${local.receipt_rule_set_name}:receipt-rule/${local.receipt_rule_name}"
  inbound_mime_prefix   = "raw/"
}

resource "aws_route53_record" "inbound_mx" {
  count = local.inbound_enabled

  zone_id = local.zone_id
  name    = local.inbound_domain
  type    = "MX"
  ttl     = 300
  records = ["10 inbound-smtp.${local.region}.amazonaws.com"]
}

resource "aws_ses_receipt_rule_set" "inbound" {
  count = local.inbound_enabled

  rule_set_name = local.receipt_rule_set_name
}

resource "aws_ses_receipt_rule" "inbox" {
  count = local.inbound_enabled

  name          = local.receipt_rule_name
  rule_set_name = aws_ses_receipt_rule_set.inbound[0].rule_set_name
  recipients    = [local.inbound_address]
  enabled       = var.inbound_email_accepting
  scan_enabled  = true
  tls_policy    = "Require"

  s3_action {
    bucket_name       = local.bucket_names["mime"]
    object_key_prefix = local.inbound_mime_prefix
    position          = 1
  }

  # SES writes a setup object when the rule is created, so the bucket policy and key grant come first.
  depends_on = [module.bucket, aws_kms_key.buckets]
}

resource "aws_ses_active_receipt_rule_set" "inbound" {
  count = local.inbound_enabled

  rule_set_name = aws_ses_receipt_rule_set.inbound[0].rule_set_name
  depends_on    = [aws_ses_receipt_rule.inbox]
}

resource "aws_s3_bucket_notification" "mime" {
  count = local.inbound_enabled

  bucket = local.bucket_names["mime"]

  queue {
    id            = "raw-mime-to-mime-q"
    queue_arn     = local.queue_arns["mime-q"]
    events        = ["s3:ObjectCreated:*"]
    filter_prefix = local.inbound_mime_prefix
  }

  # S3 checks it may send to the queue when the notification is saved.
  depends_on = [aws_sqs_queue_policy.this, module.bucket]
}

output "inbound_email_domain" {
  value = var.inbound_email_enabled ? local.inbound_domain : null
}

output "inbound_email_address" {
  description = "Provisioned shared recipient, not proof of live receipt or acceptance."
  value       = local.inbound_email.address
}
