resource "aws_security_group" "database" {
  name        = "${local.name}-database"
  description = "Accepts PostgreSQL connections from the application task."
  vpc_id      = aws_vpc.application.id
}

resource "aws_vpc_security_group_ingress_rule" "task_to_database" {
  description                  = "PostgreSQL traffic from the application task."
  from_port                    = 5432
  ip_protocol                  = "tcp"
  referenced_security_group_id = aws_security_group.task.id
  security_group_id            = aws_security_group.database.id
  to_port                      = 5432
}

resource "aws_db_instance" "postgresql" {
  identifier                   = "${local.name}-postgresql"
  engine                       = "postgres"
  engine_version               = "17"
  engine_lifecycle_support     = "open-source-rds-extended-support-disabled"
  instance_class               = "db.t4g.micro"
  allocated_storage            = 20
  storage_type                 = "gp3"
  storage_encrypted            = true
  db_name                      = "support_desk"
  username                     = "support_desk"
  manage_master_user_password  = true
  port                         = 5432
  db_subnet_group_name         = aws_db_subnet_group.postgresql.name
  vpc_security_group_ids       = [aws_security_group.database.id]
  publicly_accessible          = false
  multi_az                     = false
  backup_retention_period      = 7
  auto_minor_version_upgrade   = true
  copy_tags_to_snapshot        = true
  skip_final_snapshot          = true
  delete_automated_backups     = true
  performance_insights_enabled = false
  monitoring_interval          = 0

  depends_on = [aws_vpc_security_group_ingress_rule.task_to_database]
}

locals {
  database_environment = [
    { name = "DATABASE_URL", value = "postgresql+psycopg://" },
    { name = "PGHOST", value = aws_db_instance.postgresql.address },
    { name = "PGPORT", value = tostring(aws_db_instance.postgresql.port) },
    { name = "PGDATABASE", value = aws_db_instance.postgresql.db_name },
    { name = "PGUSER", value = aws_db_instance.postgresql.username },
    { name = "PGCONNECT_TIMEOUT", value = "5" },
    { name = "PGSSLMODE", value = "verify-full" },
    { name = "PGSSLROOTCERT", value = "/app/rds-us-east-1.pem" },
  ]
  database_secret_arn = aws_db_instance.postgresql.master_user_secret[0].secret_arn
  database_secret = {
    name      = "PGPASSWORD"
    valueFrom = "${local.database_secret_arn}:password::"
  }
}
