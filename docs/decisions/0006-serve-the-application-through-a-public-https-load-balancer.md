# ADR 0006: Serve the application through a public HTTPS load balancer

**Status:** Accepted
**Date:** 2026-11-26

## Context

The original deployment used CloudFront for browser-trusted HTTPS and a stable
Cognito callback without registering a domain. The existing public `babaksoft.dev`
zone now gives the application a hostname it can use for both requirements.

## Decision

Use the existing public `babaksoft.dev` Route 53 zone for
`support-desk.babaksoft.dev`. An internet-facing Application Load Balancer
terminates HTTPS with a DNS-validated ACM certificate and forwards to Streamlit.
Streamlit owns operator sign-in through Cognito and calls FastAPI over the
task-local network. The application stack owns its alias and certificate
validation records. The parent zone belongs to the shared domain.

## Consequences

The registered domain gives the load balancer a browser-trusted hostname and
stable Cognito callback. This removes the CloudFront distribution and VPC origin
from the application stack. The ALB becomes the public ingress, and security
groups restrict incoming task traffic to the Streamlit port from the ALB.

## Alternatives considered

- **Keep the CloudFront VPC origin.** The existing domain makes direct HTTPS
  possible, so keeping CloudFront would retain an extra ingress layer and VPC
  origin configuration. See [ADR 0003](0003-use-a-cloudfront-vpc-origin-for-domain-free-https.md).
- **Use the load balancer's generated hostname**. The project cannot obtain a
  matching public certificate for that hostname.
