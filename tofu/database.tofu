resource "aws_db_subnet_group" "this" {
  name       = "${var.project}-${var.environment}"
  subnet_ids = aws_subnet.private[*].id
}

resource "aws_rds_cluster" "this" {
  cluster_identifier = "${var.project}-${var.environment}"
  engine             = "aurora-postgresql"
  engine_mode        = "provisioned"
  engine_version     = var.db_engine_version
  database_name      = "crm"
  master_username    = "crm_admin"

  # RDS creates and rotates the password in Secrets Manager; it never enters configuration.
  manage_master_user_password = true
  enable_http_endpoint        = true

  db_subnet_group_name   = aws_db_subnet_group.this.name
  vpc_security_group_ids = [aws_security_group.database.id]
  storage_encrypted      = true
  copy_tags_to_snapshot  = true

  backup_retention_period   = var.db_backup_retention_days
  deletion_protection       = var.db_deletion_protection
  skip_final_snapshot       = var.db_skip_final_snapshot
  final_snapshot_identifier = var.db_skip_final_snapshot ? null : "${var.project}-${var.environment}-final"

  serverlessv2_scaling_configuration {
    min_capacity = var.db_min_acu
    max_capacity = var.db_max_acu
  }
}

# Two instances in the private AZs. Aurora decides which one is the writer, so the name suffix is the
# promotion tier, not a role. No RDS Proxy: the Data API is the access path.
resource "aws_rds_cluster_instance" "this" {
  for_each = toset(["0", "1"]) # name suffix = promotion tier

  identifier          = "${var.project}-${var.environment}-${each.key}"
  cluster_identifier  = aws_rds_cluster.this.id
  engine              = aws_rds_cluster.this.engine
  instance_class      = "db.serverless"
  publicly_accessible = false
  promotion_tier      = tonumber(each.key)
}

output "aurora_cluster_arn" {
  value = aws_rds_cluster.this.arn
}

output "aurora_secret_arn" {
  description = "RDS-managed master secret used by the Data API."
  value       = one(aws_rds_cluster.this.master_user_secret[*].secret_arn)
}

output "aurora_database" {
  value = aws_rds_cluster.this.database_name
}
