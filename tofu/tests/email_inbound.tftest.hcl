mock_provider "aws" {
  mock_resource "aws_kms_key" {
    defaults = {
      arn = "arn:aws:kms:ap-southeast-1:123456789012:key/00000000-0000-0000-0000-000000000000"
    }
  }
}

mock_provider "aws" {
  alias = "us_east_1"
}

variables {
  environment        = "prod"
  owner              = "team-g4-t1"
  allowed_account_id = "123456789012"
  domain_name        = "crm.example.test"
  hosted_zone_name   = "example.test"
  alert_email        = "alerts@example.test"
}

run "inbound_email_is_off_by_default" {
  command = plan

  assert {
    condition = alltrue([
      length(aws_route53_record.inbound_mx) == 0, length(aws_ses_receipt_rule_set.inbound) == 0,
      length(aws_ses_receipt_rule.inbox) == 0, length(aws_ses_active_receipt_rule_set.inbound) == 0,
      length(aws_s3_bucket_notification.mime) == 0,
    ])
    error_message = "No MX, rule set, rule, active set or notification until inbound_email_enabled."
  }

  assert {
    condition     = !contains(keys(local.queue_sender_statements), "mime-q")
    error_message = "mime-q accepts no S3 sender while inbound email is off."
  }

  assert {
    condition     = !anytrue([for s in jsondecode(module.bucket["mime"].policy_json).Statement : try(s.Principal.Service, "") == "ses.amazonaws.com"])
    error_message = "B05 grants SES nothing while inbound email is off."
  }

  assert {
    condition     = !anytrue([for s in local.bucket_key_policy.Statement : try(s.Principal.Service, "") == "ses.amazonaws.com"])
    error_message = "The bucket key grants SES nothing while inbound email is off."
  }
}

run "inbound_email_receives_on_the_subdomain_into_raw_mime" {
  command = plan

  variables {
    inbound_email_enabled = true
  }

  assert {
    condition = (aws_route53_record.inbound_mx[0].name == "inbox.crm.example.test" && aws_route53_record.inbound_mx[0].type == "MX"
    && one(aws_route53_record.inbound_mx[0].records) == "10 inbound-smtp.ap-southeast-1.amazonaws.com")
    error_message = "MX for inbox.<domain_name> only, pointing at the Singapore SES inbound endpoint."
  }

  assert {
    condition     = one(aws_ses_receipt_rule.inbox[0].recipients) == "inbox.crm.example.test"
    error_message = "The rule accepts only recipients on the inbound subdomain."
  }

  assert {
    condition     = aws_ses_receipt_rule.inbox[0].scan_enabled == true && aws_ses_receipt_rule.inbox[0].enabled == true
    error_message = "Scanning stays on: the email-adapter refuses mail without SES verdict headers."
  }

  assert {
    condition     = aws_ses_receipt_rule.inbox[0].tls_policy == "Require"
    error_message = "Inbound SMTP must use TLS."
  }

  assert {
    condition = (one(aws_ses_receipt_rule.inbox[0].s3_action).bucket_name == local.bucket_names["mime"]
    && one(aws_ses_receipt_rule.inbox[0].s3_action).object_key_prefix == "raw/")
    error_message = "The S3 action writes into B05 raw/."
  }

  assert {
    condition     = try(one(aws_ses_receipt_rule.inbox[0].s3_action).kms_key_arn, null) == null
    error_message = "KmsKeyArn stays unset (manifest B05): the bucket default SSE-KMS encrypts the object."
  }

  assert {
    condition     = aws_ses_active_receipt_rule_set.inbound[0].rule_set_name == "g4t1-crm-prod-inbound"
    error_message = "The stack activates its own rule set."
  }
}

run "the_one_notification_and_its_grants_are_scoped" {
  command = plan

  variables {
    inbound_email_enabled = true
  }

  assert {
    condition = (aws_s3_bucket_notification.mime[0].bucket == local.bucket_names["mime"]
      && length(aws_s3_bucket_notification.mime[0].queue) == 1
      && one(aws_s3_bucket_notification.mime[0].queue).queue_arn == local.queue_arns["mime-q"]
      && one(aws_s3_bucket_notification.mime[0].queue).filter_prefix == "raw/"
    && one(one(aws_s3_bucket_notification.mime[0].queue).events) == "s3:ObjectCreated:*")
    error_message = "B05 raw/ ObjectCreated goes to mime-q, and nowhere else."
  }

  assert {
    condition = anytrue([for s in jsondecode(module.bucket["mime"].policy_json).Statement :
      try(s.Principal.Service, "") == "ses.amazonaws.com" && s.Action == "s3:PutObject"
      && s.Resource == "${local.bucket_arns["mime"]}/raw/*"
      && s.Condition.StringEquals["AWS:SourceArn"] == local.receipt_rule_arn
    && s.Condition.StringEquals["AWS:SourceAccount"] == "123456789012"])
    error_message = "SES may write only B05 raw/, only through this account's rule."
  }

  assert {
    condition = alltrue([for s in local.queue_sender_statements["mime-q"] :
      s.Principal.Service == "s3.amazonaws.com" && s.Action == "sqs:SendMessage"
    && s.Condition.ArnEquals["aws:SourceArn"] == local.bucket_arns["mime"]])
    error_message = "mime-q accepts SendMessage only from the B05 notification."
  }

  assert {
    condition = anytrue([for s in local.bucket_key_policy.Statement :
      try(s.Principal.Service, "") == "ses.amazonaws.com"
      && s.Condition.StringEquals["aws:SourceArn"] == local.receipt_rule_arn
    && !contains(s.Action, "kms:Decrypt")])
    error_message = "SES may only encrypt with the bucket key, and only through this rule."
  }

  assert {
    condition     = local.receipt_rule_arn == "arn:aws:ses:ap-southeast-1:123456789012:receipt-rule-set/g4t1-crm-prod-inbound:receipt-rule/inbox-to-raw-mime"
    error_message = "The scoped rule ARN names this stack's rule."
  }
}
