# Terraform bootstrap

This unit prepares remote Terraform state and narrowly trusted GitHub Actions roles.
It does not create the application network, runtime, authentication, or database.

## Safety boundaries

- The AWS provider refuses any account other than `target_account_id`.
- The local profile uses temporary IAM Identity Center credentials.
- The S3 bucket blocks public access, rejects non-TLS access and SSE-C uploads,
  encrypts objects with SSE-S3, retains versions, and refuses recursive deletion.
- GitHub trust is limited to the immutable numeric identities for
  `babaksoft/support-desk`, so namespace reuse cannot transfer access after an owner
  or repository rename. Only the protected `learning-plan` environment may assume
  the state-reading plan role, and only the protected `learning` environment may
  assume the apply role.
- The plan role can read only the state and application-platform resource types.
  The apply role has the explicit service actions needed to provision, deploy,
  roll back, stop, and tear down this learning platform. IAM mutation and
  `iam:PassRole` are restricted to `support-desk-learning-*` roles. Several AWS
  create/list APIs do not support resource-level constraints, so the apply policy
  uses `Resource = "*"` for its enumerated platform actions; the protected
  environment and account guard remain material controls.

The platform policy scopes Route 53 writes to the Support Desk A alias and
ACM validation CNAME in the existing `babaksoft.dev` zone. Review and update the
bootstrap policy before planning the HTTPS platform through GitHub.

Configure required reviewers and restrict deployment branches on the GitHub
`learning-plan` and `learning` environments before any workflow uses either role.
The AWS trust policy checks environment names but cannot configure GitHub's
protection rules. Requiring review for the plan environment prevents untrusted pull
request code from reading potentially sensitive Terraform state.

## Local preparation

Authenticate without creating long-lived access keys:

```bash
aws sso login --profile support-desk-bootstrap
```

Copy `terraform.tfvars.example` to the ignored `terraform.tfvars` file, replace the
target-account placeholder, and confirm the public immutable GitHub owner and
repository IDs against the GitHub API. Do not commit that file.

```bash
gh api repos/babaksoft/support-desk \
  --jq '{github_owner_id: (.owner.id | tostring), github_repository_id: (.id | tostring)}'
```

GitHub uses these IDs in the default OIDC subject for repositories created after
July 15, 2026. AWS trust must match the complete immutable subject, including the
protected environment name.

Format and validate locally:

```bash
terraform -chdir=terraform/bootstrap init
terraform -chdir=terraform/bootstrap fmt -check
terraform -chdir=terraform/bootstrap validate
terraform -chdir=terraform/bootstrap test
```

These commands download the pinned provider but do not create AWS resources.

## Review before the first apply

Check whether the account already has a GitHub Actions OIDC provider:

```bash
aws iam list-open-id-connect-providers --profile support-desk-bootstrap
```

If the GitHub provider already exists, set `create_github_oidc_provider = false`
and set `github_oidc_provider_arn` in the ignored `terraform.tfvars` file. Never
paste credentials or SSO cache data into Terraform inputs.

Create a saved plan only after refreshing the SSO session:

```bash
terraform -chdir=terraform/bootstrap plan -out=bootstrap.tfplan
terraform -chdir=terraform/bootstrap show bootstrap.tfplan
```

The plan file is ignored because it can contain sensitive values. Applying it is a
separate, explicitly approved live action.

## State migration after apply

The first apply necessarily uses local state because it creates the remote backend.
Immediately afterward, copy `backend.tfbackend.example` to the ignored
`backend.tfbackend`, replace its account ID placeholder, and run:

```bash
terraform -chdir=terraform/bootstrap init -migrate-state \
  -backend-config=backend.tfbackend
```

Verify the migrated state before removing the ignored local copy. The application
stack will use `learning/platform.tfstate` with native S3 lockfile locking.

The bucket and IAM resources incur no meaningful steady compute cost, but stored S3
data and requests are billable. Application teardown will retain this bootstrap
until all dependent Terraform state has been migrated or destroyed deliberately.

## Enable the delivery workflow

Apply the reviewed bootstrap update locally before the workflow can manage platform
resources. This is the one-time permission bootstrap; the state-only apply role
cannot grant itself the new permissions:

```bash
terraform -chdir=terraform/bootstrap plan -out=bootstrap.tfplan
terraform -chdir=terraform/bootstrap show bootstrap.tfplan
terraform -chdir=terraform/bootstrap apply bootstrap.tfplan
```

Applying is a live account change and requires renewed approval. Verify that the
saved plan changes only the two inline GitHub role policies before applying it.
