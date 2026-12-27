# ADR 0007: Prioritize local AI Engineering

**Status:** Accepted
**Date:** 2026-12-27

## Context

Support Desk is a learning project whose primary focus is AI Engineering.
The early walking skeleton already exercised AWS delivery with Terraform and
GitHub Actions, and prior project work covered that deployment approach.
Requiring a live release at every stage would make local learning depend on
cloud scheduling and spend.

## Decision

Start each stage with a sliced plan. Use feature slices for locally verified,
deployable increments. Reserve the last slice for deployment architecture.
Review the changes required by the stage against the existing AWS baseline and
make a best effort to implement them in Terraform and GitHub Actions. Record
the validation evidence, unresolved work, and specific live checks to carry forward.

Local stage progression requires the local gate and a completed deployment
architecture review. Live verification can proceed earlier with explicit approval
and an agreed destination and budget. The final project stage verifies the
accumulated architecture live, step by step.

## Consequences

Stages can build on local evidence while the AWS release path evolves alongside
the application. Mocked Terraform tests and workflow checks establish repository
readiness. Actual provisioning, operator access, durability, and recovery require
separate live evidence before claiming delivery. Deferred checks can accumulate,
so each stage needs a concrete handoff for the final live verification stage.

## Alternatives considered

- **Require a live release at every stage.** This would expose integration issues
  sooner, with recurring cloud work competing for AI Engineering time.
- **Postpone all deployment architecture until the end.** This would concentrate
  infrastructure work and leave deployment requirements unreviewed as the product
  evolves.
