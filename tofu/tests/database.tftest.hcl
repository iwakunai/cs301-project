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

run "aurora_writer_and_reader_with_data_api" {
  command = plan

  assert {
    condition     = length(aws_rds_cluster_instance.this) == 2
    error_message = "One writer and one reader instance are allocated."
  }

  assert {
    condition     = aws_rds_cluster.this.enable_http_endpoint == true
    error_message = "The RDS Data API endpoint must be enabled."
  }

  assert {
    condition     = aws_rds_cluster.this.engine == "aurora-postgresql"
    error_message = "Aurora PostgreSQL only."
  }

  assert {
    condition     = aws_rds_cluster.this.storage_encrypted == true
    error_message = "Aurora storage must be encrypted."
  }

  assert {
    condition     = alltrue([for i in aws_rds_cluster_instance.this : i.publicly_accessible == false])
    error_message = "No instance may be publicly accessible."
  }
}

run "no_password_in_configuration_or_state" {
  command = plan

  assert {
    condition     = aws_rds_cluster.this.manage_master_user_password == true
    error_message = "The master password must be RDS-managed (Secrets Manager), never a literal."
  }

  assert {
    condition     = aws_rds_cluster.this.master_password == null
    error_message = "No master_password literal may be set."
  }
}

run "network_is_private_and_two_az" {
  command = plan

  assert {
    condition     = length(aws_subnet.private) == 2
    error_message = "Two private database subnets are allocated."
  }

  assert {
    condition     = length(distinct([for s in aws_subnet.private : s.availability_zone])) == 2
    error_message = "The two subnets must be in distinct availability zones."
  }

  assert {
    condition     = alltrue([for s in aws_subnet.private : s.map_public_ip_on_launch == false])
    error_message = "Private subnets must not assign public IPs."
  }

  assert {
    condition     = length(aws_route_table.private.route) == 0
    error_message = "The private route table has no routes to an internet or NAT gateway."
  }

  assert {
    condition     = length(aws_security_group.database.ingress) == 0
    error_message = "Data API needs no network ingress to the database."
  }
}

run "safe_destroy_defaults" {
  command = plan

  assert {
    condition     = aws_rds_cluster.this.deletion_protection == true
    error_message = "Deletion protection defaults on; teardown must disable it explicitly."
  }

  assert {
    condition     = aws_rds_cluster.this.skip_final_snapshot == false
    error_message = "A final snapshot is taken by default; skipping it must be an explicit variable."
  }
}

run "teardown_variables_are_overridable" {
  command = plan

  variables {
    db_deletion_protection = false
    db_skip_final_snapshot = true
  }

  assert {
    condition     = aws_rds_cluster.this.deletion_protection == false && aws_rds_cluster.this.skip_final_snapshot == true
    error_message = "Explicit variables must be able to open the teardown path."
  }
}
