# ADR 0004: Use the existing management account for the learning deployment

**Status:** Accepted
**Date:** 2026-11-11

## Context

The current AWS organization contains one account, which is its management account.
Creating a separate member account is outside the project's practical setup scope.
The Stage 1 deployment is temporary, synthetic, and limited to a USD 10 experiment.

## Decision

Deploy the Stage 1 learning workload into the existing AWS Organizations management
account in `us-east-1`. Use a separate IAM Identity Center user with MFA and temporary
bootstrap administration; do not create access keys. After bootstrap, use restricted
GitHub OIDC, task, and operator roles for routine access.

Prefix resource names with `support-desk` and tag applicable resources with
`Project=SupportDesk` and `Environment=learning`. Retain account-wide budget alerts,
review each Terraform plan, and tear down temporary application resources after live
verification.

## Consequences

The learning deployment can proceed using short-lived human credentials and explicit
workload roles. Operating in the management account increases the blast radius and
forgoes organization policy isolation. The exception applies only to this bounded
learning deployment.

## Alternatives considered

- **A separate AWS Organizations member account** would provide stronger isolation,
  but account onboarding was outside the setup scope for this temporary experiment.
