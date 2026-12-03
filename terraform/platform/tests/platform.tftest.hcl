mock_provider "aws" {}

override_resource {
  target          = aws_ecr_repository.application
  override_during = plan
  values = {
    repository_url = "123456789012.dkr.ecr.us-east-1.amazonaws.com/support-desk"
  }
}

run "builds_bounded_learning_platform" {
  command = plan

  variables {
    target_account_id = "123456789012"
    image_digest      = "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
  }

  assert {
    condition     = aws_vpc.application.cidr_block == "10.32.0.0/16"
    error_message = "The application VPC must use its bounded learning CIDR."
  }

  assert {
    condition     = length(aws_subnet.application) == 4
    error_message = "The application and database tiers need two subnets each."
  }

  assert {
    condition = alltrue([
      for key, subnet in aws_subnet.application :
      subnet.map_public_ip_on_launch == false
    ])
    error_message = "Subnets must not assign public addresses implicitly."
  }

  assert {
    condition     = aws_ecr_repository.application.image_tag_mutability == "IMMUTABLE"
    error_message = "Release tags must not be mutable."
  }

  assert {
    condition     = aws_ecr_repository.application.force_delete == false
    error_message = "Terraform must not recursively delete release images."
  }

  assert {
    condition     = aws_ecs_service.application.desired_count == 0
    error_message = "The service must stay stopped until its image and secret are ready."
  }

  assert {
    condition     = aws_ecs_service.application.network_configuration[0].assign_public_ip
    error_message = "The task needs an explicit public address for outbound access without NAT."
  }

  assert {
    condition     = local.image_uri == "123456789012.dkr.ecr.us-east-1.amazonaws.com/support-desk@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    error_message = "The task image reference must use the exact reviewed ECR digest."
  }

  assert {
    condition     = !aws_lb.application.internal
    error_message = "The load balancer must accept public traffic."
  }

  assert {
    condition     = aws_lb_listener.https.protocol == "HTTPS" && aws_lb_listener.https.port == 443
    error_message = "The load balancer must serve HTTPS on port 443."
  }

  assert {
    condition = (
      aws_route53_record.application.zone_id == var.hosted_zone_id &&
      aws_route53_record.application.name == "support-desk.babaksoft.dev" &&
      aws_route53_record.application.type == "A" &&
      aws_acm_certificate.application.domain_name == aws_route53_record.application.name
    )
    error_message = "The app alias and certificate must use the Support Desk hostname in the shared public zone."
  }

  assert {
    condition     = aws_cognito_user_pool.operators.admin_create_user_config[0].allow_admin_create_user_only
    error_message = "Public Cognito sign-up must remain disabled."
  }

  assert {
    condition     = aws_cognito_user_pool_client.operators.callback_urls == toset(["https://support-desk.babaksoft.dev/oauth2callback"])
    error_message = "Cognito must return the authorization code to Streamlit's OIDC callback."
  }

  assert {
    condition     = aws_cognito_user_pool_client.operators.generate_secret
    error_message = "The server-side OIDC client must remain confidential."
  }

  assert {
    condition     = aws_cognito_user_pool_client.operators.supported_identity_providers == toset(["Google"])
    error_message = "Google must be the only enabled operator identity provider."
  }

  assert {
    condition     = aws_cognito_user_pool_client.operators.allowed_oauth_scopes == toset(["email", "openid", "profile"])
    error_message = "Cognito must allow Streamlit's standard OIDC scopes."
  }

  assert {
    condition     = aws_secretsmanager_secret.openai_api_key.recovery_window_in_days == 7
    error_message = "Secret deletion must retain the configured recovery window."
  }

  assert {
    condition     = aws_secretsmanager_secret.streamlit_auth.recovery_window_in_days == 7
    error_message = "OIDC secrets must retain the configured recovery window."
  }
}

run "rejects_a_running_service_above_one_task" {
  command = plan

  variables {
    target_account_id     = "123456789012"
    image_digest          = "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    service_desired_count = 2
  }

  expect_failures = [var.service_desired_count]
}


run "keeps_postgresql_private_and_migrates_before_api_start" {
  command = plan

  variables {
    target_account_id     = "123456789012"
    image_digest          = "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    service_desired_count = 1
  }

  override_resource {
    target          = aws_db_instance.postgresql
    override_during = plan
    values = {
      address = "example.us-east-1.rds.amazonaws.com"
      master_user_secret = [{
        secret_arn = "arn:aws:secretsmanager:us-east-1:123456789012:secret:rds!db-example"
      }]
    }
  }

  override_resource {
    target          = aws_security_group.task
    override_during = plan
    values          = { id = "sg-0123456789abcdef0" }
  }

  override_resource {
    target          = aws_cognito_user_pool.operators
    override_during = plan
    values          = { id = "us-east-1_test" }
  }

  override_resource {
    target          = aws_cognito_user_pool_client.operators
    override_during = plan
    values          = { id = "test-client" }
  }

  override_resource {
    target          = aws_secretsmanager_secret.openai_api_key
    override_during = plan
    values          = { arn = "arn:aws:secretsmanager:us-east-1:123456789012:secret:openai-test" }
  }

  override_resource {
    target          = aws_secretsmanager_secret.streamlit_auth
    override_during = plan
    values          = { arn = "arn:aws:secretsmanager:us-east-1:123456789012:secret:streamlit-test" }
  }

  assert {
    condition = (
      !aws_db_instance.postgresql.publicly_accessible &&
      aws_db_instance.postgresql.storage_encrypted &&
      aws_db_instance.postgresql.backup_retention_period == 7 &&
      aws_db_instance.postgresql.manage_master_user_password
    )
    error_message = "RDS must be private, encrypted, backed up, and use a managed password."
  }

  assert {
    condition = (
      aws_vpc_security_group_ingress_rule.task_to_database.referenced_security_group_id == aws_security_group.task.id &&
      aws_vpc_security_group_ingress_rule.task_to_database.from_port == 5432 &&
      aws_vpc_security_group_ingress_rule.task_to_database.to_port == 5432
    )
    error_message = "Only application tasks should reach the PostgreSQL port."
  }

  assert {
    condition = (
      alltrue([
        for container in jsondecode(aws_ecs_task_definition.application.container_definitions) :
        container.image == local.image_uri
      ]) &&
      anytrue(flatten([
        for container in jsondecode(aws_ecs_task_definition.application.container_definitions) :
        [for dependency in try(container.dependsOn, []) : dependency.containerName == "migrate" && dependency.condition == "SUCCESS"]
        if container.name == "api"
      ]))
    )
    error_message = "All containers must use the release image and the API must wait for successful migration."
  }

  assert {
    condition = alltrue([
      for container in jsondecode(aws_ecs_task_definition.application.container_definitions) :
      anytrue([for setting in container.environment : setting.name == "PGSSLMODE" && setting.value == "verify-full"]) &&
      anytrue([for secret in container.secrets : secret.name == "PGPASSWORD" && secret.valueFrom == "${local.database_secret_arn}:password::"])
      if contains(["api", "migrate"], container.name)
    ])
    error_message = "Database clients must verify the server and receive the password through ECS secret injection."
  }
}
