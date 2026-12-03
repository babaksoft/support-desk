# Terraform application platform

This stack defines the temporary Support Desk learning platform in `us-east-1`.
It creates the network, immutable ECR repository, initially stopped ECS/Fargate
service, public HTTPS load balancer, DNS records, Cognito user pool, private RDS
PostgreSQL instance, runtime secret containers, and log group. The Google OAuth
client, OpenAI credential, and release image are prepared separately.

## Architecture and cost boundary

Route 53 points `support-desk.babaksoft.dev` to the public ALB in two application
subnets. The ALB terminates HTTPS with a DNS-validated ACM certificate and forwards
to Streamlit. Streamlit calls FastAPI over task-local loopback. A task runs in one
of the two public application subnets with an explicitly assigned public IPv4
address for AWS and model calls.

A single-AZ PostgreSQL 17 `db.t4g.micro` instance uses 20 GiB encrypted gp3
storage and retains automated backups for seven days while provisioned. The RDS
subnet group spans two private subnets. The database security group allows port
5432 from the ECS task security group. RDS retains its data across application
deployments, scaling the service to zero, and task replacement. The local Compose
volume has an independent lifecycle.

**Billable:** even at the default task count of zero, provisioning creates an ALB
and RDS instance that accrue charges. Estimate the approved window using instance
hours, storage for the window, backup/storage overages, Secrets Manager, ALB
hours and capacity units, public IPv4, Fargate, logs, ECR and model calls. Allow
for burst CPU credits and teardown time. Agree the target account, budget,
time limit, and teardown owner before applying. The previous USD 10 ceiling
covered the Slice 1.3 experiment. The account alert reports spend after it occurs.
See [RDS pricing](https://aws.amazon.com/rds/postgresql/pricing/) and the
[pricing calculator](https://calculator.aws/).

## Review locally

Copy `backend.tfbackend.example` to the ignored `backend.tfbackend` and replace its
account placeholder. Copy `terraform.tfvars.example` to the ignored
`terraform.tfvars`, set the target account ID, and set an actual image digest before
a live deployment. The all-zero example digest is intentionally not deployable.

Initialize and run the non-mutating checks:

```bash
terraform -chdir=terraform/platform init -backend=false
terraform -chdir=terraform/platform fmt -check
terraform -chdir=terraform/platform validate
terraform -chdir=terraform/platform test
```

Initialize the remote backend only when preparing an authenticated reviewed plan:

```bash
terraform -chdir=terraform/platform init -reconfigure \
  -backend-config=backend.tfbackend
terraform -chdir=terraform/platform plan -out=platform.tfplan
terraform -chdir=terraform/platform show platform.tfplan
```

The saved plan is ignored and can contain sensitive infrastructure values. Applying
it is a separate explicitly approved live action.

Local operations use the `support-desk-bootstrap` profile by default. The GitHub
OIDC workflow sets `use_aws_profile = false`, so Terraform uses the temporary ambient
credentials assumed by the protected environment instead of looking for a developer
profile.

## Domain and deployment permissions

The platform defaults to `support-desk.babaksoft.dev` and the existing public
`babaksoft.dev` hosted zone. Terraform manages the app's A alias and ACM validation
CNAME. The parent zone is managed outside this stack. Keep the CNAME in DNS while
the certificate is in use so ACM can renew it.

Before the first platform plan through GitHub, review and apply the updated
[bootstrap policy](../bootstrap/README.md) so the OIDC roles have the certificate,
DNS, and RDS permissions. Confirm the zone ID and that the former CloudFront platform
was torn down. The platform inputs and bootstrap permissions must agree if the
hostname or zone changes.

## Credentials and federation

Terraform creates the Secrets Manager container and keeps the OpenAI key out of
configuration and state. Before a manual deployment, save the key in
`support-desk/learning/openai-api-key` using Key/value mode with a string field
named `OPENAI_API_KEY`. ECS injects that field into the API container when the
task starts. Start a replacement task after rotating the key. If an older
deployment stored the entire secret as a plain string, save it in this Key/value
format before applying the task definition. Never pass the key as a Terraform
variable.

RDS creates and rotates its master password in Secrets Manager. The API and
migration container receive the password on task startup. Terraform and GitHub
receive only the secret ARN. PostgreSQL clients verify the server hostname with
the regional CA bundle copied into the image. Refresh the checked-in bundle from
AWS when its trust anchors change. [AWS RDS regional CA bundle](https://truststore.pki.rds.amazonaws.com/us-east-1/us-east-1-bundle.pem)

When RDS rotates the password, replace the task to refresh its injected value. Both containers use the same
database administrator in this synthetic-data learning environment, so an API
compromise would have database-wide privileges. The UI receives only its own
authentication secrets.

The first stopped-service `provision` operation produces the exact callbacks. Before
applying the federation update, create a Google Auth Platform web client in testing
mode with only the agreed test users and register the exact
`cognito_google_callback_url` output as its authorized redirect URI. In the existing
Cognito user pool, add Google with scopes `openid email profile`, map `email` and
`email_verified`, and keep the Google client secret in Google and Cognito consoles;
do not put it in source, Terraform inputs, or command output.

The reviewed federation update replaces the transitional public Cognito client with
a confidential client, registers the `cognito_callback_url` output ending in
`/oauth2callback`, and enables only Google. Terraform generates the Cognito client
secret and Streamlit cookie secret into encrypted remote state and a dedicated
recoverable Secrets Manager value; neither is rendered by the plan. Streamlit keeps
the authorization-code session and forwards only the Cognito access token to the
task-local API. Public Cognito sign-up remains disabled.

The first successful Google login creates the federated Cognito user. Add that exact
user to the existing `operators` group, then sign out and back in so the new access
token contains the authorization claim. Group membership, not the Google email
address, grants application access.

The ECR repository refuses recursive deletion. Teardown must first retain or
explicitly delete reviewed release images, then destroy the application stack.
The bootstrap state bucket remains until all dependent state has been handled.

## Delivery workflow

The manually dispatched [AWS platform workflow](../../.github/workflows/aws-platform.yml)
uses only protected GitHub environments and short-lived OIDC credentials. Configure
the `AWS_ACCOUNT_ID` environment variable in both `learning-plan` and `learning`.
Configure `OPENAI_API_KEY` as a secret only in `learning`. The deploy job encodes
it as a JSON object with an `OPENAI_API_KEY` field and writes it to Secrets Manager
through an owner-readable temporary file. Keep required reviewers and master-only
deployment branches on both environments.

Operations are deliberately separate:

- `plan` reads remote state and renders a plan for a supplied image digest and task
  count without changing AWS.
- `provision` applies the stopped platform with the all-zero placeholder digest. It
  creates RDS, the ECR repository, and callback outputs before any application
  task starts.
- `deploy` builds the current commit as `git-<commit>`, reuses that immutable tag on
  a retry, records the ECR digest, populates the runtime secret, and applies exactly
  that digest with one task. The task runs `alembic upgrade head` in a one-shot
  container from the same image. PostgreSQL serializes migration transactions
  during overlapping starts. The API starts only after migration succeeds.
  Review the `migrate` log stream if ECS reports a startup failure.
- `rollback` verifies the prior digest in ECR, reapplies it, and waits for ECS
  steady state. Select a digest with the RDS CA bundle and migrations compatible
  with the current database revision. Preserve forward-compatible schema changes
  across image rollback. The ECS circuit breaker also rolls back a failed
  in-progress deployment to its last completed revision.
- `stop` resolves the currently configured digest and applies a desired count of
  zero while retaining the platform and its database charges.
- `destroy` requires the exact `destroy-support-desk` confirmation, renders the
  destroy plan, deletes retained ECR images, and applies the plan. This permanently
  deletes the synthetic learning database, including automated backups. Export or
  snapshot any approved data to retain before confirmation and track any ongoing
  snapshot charges. The bootstrap state resources and recoverable application
  secrets have separate lifecycles.

Deploy and rollback finish with a non-billable HTTPS/Streamlit reachability smoke.
For the authorized Slice 1.5 release check:

1. Verify the migration container exited successfully and the release task is
   healthy. Sign in as an operator, generate one budgeted draft from an authored
   question, and record its evidence and current ECS task ARN.
2. Open **Saved drafts** and reopen the same question. Use the protected workflow
   to stop the service, then select `rollback` with that same immutable digest. Verify that ECS
   reports a different task ARN and reopen the same draft from a fresh browser
   session. This step uses stored evidence and requires no further inference.
3. Verify that a session outside the operator group receives an authorization
   failure and a different operator cannot see the saved draft. Record the release
   digest, task replacement, and smoke evidence using synthetic data.
4. Run the approved teardown after the verification window. Confirm the RDS
   instance, automated backups, release images, and application stack are gone.
