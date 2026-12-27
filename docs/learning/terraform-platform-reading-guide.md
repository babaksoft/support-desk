# Terraform platform: a simple reading guide

Start with the path a request takes. The browser reaches Streamlit through the public load balancer. Streamlit calls FastAPI inside the same ECS task, and FastAPI connects to private PostgreSQL. That path gives you a reason to read each file.

## 1. Read the files in this order

1. **Start with the inputs and outputs.** In `variables.tf`, find the account, region, hostname, image digest, and task count. In `outputs.tf`, see what Terraform hands back after provisioning, such as the public URL, login callback URLs, and ECR and ECS names. [variables.tf](../../terraform/platform/variables.tf) · [outputs.tf](../../terraform/platform/outputs.tf)
2. **Check how Terraform connects to AWS.** `versions.tf` lists the required Terraform and provider versions. `backend.tf` selects S3 for state. `main.tf` configures the AWS account guard and builds reusable values such as names, URLs, and the subnet map. [versions.tf](../../terraform/platform/versions.tf) · [backend.tf](../../terraform/platform/backend.tf) · [main.tf](../../terraform/platform/main.tf)
3. **Draw the network and trace three ports.** Sketch the two public application subnets and two private database subnets. Then follow `443` from the browser to the load balancer, `8501` from the load balancer to Streamlit, and `5432` from the task to PostgreSQL. [network.tf](../../terraform/platform/network.tf) · [security.tf](../../terraform/platform/security.tf) · [database.tf](../../terraform/platform/database.tf)
4. **Read `runtime.tf` from the bottom up.** Start with the ECS service to see how many tasks run and where. Work back to the HTTPS listener and target group, then read the task definition. Inside the task, Alembic runs first, FastAPI starts after migration succeeds, and Streamlit starts after FastAPI becomes healthy. Follow the listener’s certificate reference into `dns.tf`. [runtime.tf](../../terraform/platform/runtime.tf) · [dns.tf](../../terraform/platform/dns.tf)
5. **Finish with login, images, and secrets.** `identity.tf` explains who can sign in. `registry.tf` shows where the release image goes and which secrets Terraform prepares. Return to the task definition and trace which container receives each secret. [identity.tf](../../terraform/platform/identity.tf) · [registry.tf](../../terraform/platform/registry.tf)

As you read, follow references such as `aws_lb.application.arn`. That one means “take the ARN from the load balancer declared elsewhere in this unit.” Terraform uses those references to work out dependencies. The reading order above is for you.

## 2. What the platform creates and uses

| Area | What Terraform configures |
|---|---|
| Network | One VPC, an internet gateway, four subnets across two Availability Zones, a public route table with two subnet associations, and security groups and traffic rules for the load balancer, tasks, and database. |
| HTTPS and DNS | A public Application Load Balancer, an HTTPS listener, a Streamlit target group with a health check, and an ACM certificate with DNS validation. Route 53 gets two records in the existing zone, a validation CNAME and an A alias pointing to the load balancer. |
| Containers and logs | An ECS cluster configured for Fargate, a task definition, an ECS service, and a CloudWatch log group. There are two IAM roles for ECS, with an AWS-managed policy attachment and a scoped secret-reading policy on the execution role. |
| Database | A private, single-AZ PostgreSQL 17 RDS instance and a subnet group spanning the two private subnets. RDS manages the database password in Secrets Manager. |
| Login | A Cognito user pool, an `operators` group, a sign-in domain, and a confidential app client configured for Google sign-in. The Google OAuth client and its connection to Cognito are set up separately. |
| Images and secrets | An ECR repository with immutable tags and a policy to retain the ten newest images. Secrets Manager gets an OpenAI key destination and a populated Streamlit authentication secret. Terraform generates the Streamlit cookie secret, and the deploy workflow supplies the OpenAI key and release image. |

**What about Terraform `data` blocks?** There are none in this unit. It uses existing infrastructure through explicit references, including the Route 53 hosted zone ID, the S3 state bucket created by bootstrap, and the AWS-managed ECS execution policy ARN. Values such as the database endpoint and load balancer DNS name come from resources this unit manages.

One setting worth remembering when you get to provisioning is `service_desired_count`. It defaults to `0`, so the platform can be provisioned before an application image is ready. The load balancer and database still exist and can incur charges with zero tasks. [Platform runbook](../../terraform/platform/README.md:24)
