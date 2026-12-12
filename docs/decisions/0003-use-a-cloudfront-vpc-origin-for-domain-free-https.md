# ADR 0003: Use a CloudFront VPC origin for domain-free HTTPS

**Status:** Superseded by [ADR 0006](0006-serve-the-application-through-a-public-https-load-balancer.md)
**Date:** 2026-11-11

## Context

The deployment needs browser-trusted HTTPS and Google OAuth callbacks without
registering a domain. An Application Load Balancer hostname or raw IP address cannot
receive a matching public certificate controlled by this project. The initial
deployment also has a USD 10 experiment budget.

## Decision

Use the default CloudFront `*.cloudfront.net` hostname and certificate as the public
entry point. CloudFront connects through a VPC origin to an internal Application
Load Balancer in two private origin subnets. The load balancer routes only to the
Streamlit container in one ECS service; Streamlit calls the colocated FastAPI
container over the task-local network. Disable caching for authenticated dynamic
traffic and forward the request features needed by Streamlit, including WebSocket
upgrades.

Run one Fargate task across public application subnets with a public IP for bounded
outbound access, avoiding a NAT gateway. Security groups admit task traffic only
from the internal load balancer; the task has no direct public listener. Use two
supported Availability Zone IDs for private origin, public application, and private
database subnet pairs, while accepting that one task does not provide application
high availability.

Reserve private database subnets for a later private Amazon RDS for PostgreSQL
destination. Do not provision RDS in Slice 1.3. Keep the deployment temporary,
monitor the agreed USD 10 account budget, and tear down application resources after
smoke and rollback verification.

## Consequences

CloudFront supplies a trusted AWS-generated HTTPS URL suitable for Cognito callbacks.
The VPC origin avoids exposing the load balancer and keeps origin traffic private.
A public task IP provides low-cost outbound access to model and AWS APIs. Security
groups prevent unsolicited inbound traffic. The single task limits availability,
and deferring RDS leaves durable cloud storage for a later slice.

## Alternatives considered

- **Direct HTTPS on a public load balancer** needed a registered hostname for a
  matching certificate. That was outside the original deployment scope.
- **Private application subnets with a NAT gateway** would add recurring cost for
  the task's outbound traffic during the USD 10 experiment.
- **Provisioning RDS in Slice 1.3** would expand the slice and consume budget before
  durable persistence was needed.
