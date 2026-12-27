# Architectural Decisions

Record consequential decisions in short numbered Markdown ADRs. Below the title,
list the status and the date the ADR was first recorded (`YYYY-MM-DD`). Then use
all four sections in this order.

1. **Context** describes the problem and constraints.
2. **Decision** states the chosen approach.
3. **Consequences** describes the benefits, tradeoffs, and follow-on obligations.
4. **Alternatives considered** names the other approaches and explains why each
   was ruled out.

Start with the [ADR template](template.md). Every section is required. Keep slice
assignments, implementation inventories, and verification procedures in stage plans.

## Decision index

- [ADR 0001: Manage AWS infrastructure with Terraform](0001-manage-aws-infrastructure-with-terraform.md)
- [ADR 0002: Use Cognito with Google for operator access](0002-use-cognito-with-google-for-operator-access.md)
- [ADR 0003: Use a CloudFront VPC origin for domain-free HTTPS](0003-use-a-cloudfront-vpc-origin-for-domain-free-https.md) (superseded by ADR 0006)
- [ADR 0004: Use the existing management account for the learning deployment](0004-use-the-existing-management-account-for-the-learning-deployment.md)
- [ADR 0005: Persist generation attempts around model calls](0005-persist-generation-attempts-around-model-calls.md)
- [ADR 0006: Serve the application through a public HTTPS load balancer](0006-serve-the-application-through-a-public-https-load-balancer.md)
- [ADR 0007: Prioritize local AI Engineering](0007-prioritize-local-ai-engineering.md)

The broader agreed direction remains in [DESIGN.md](../../DESIGN.md).
