# Support Desk Master Plan

## Working agreement and status

AI Engineering foundations, agent frameworks, evaluation, and observability are
the primary learning priorities. Familiar application and AWS infrastructure
support that work. Start each stage with a sliced plan and reserve its final slice
for deployment architecture. Local work advances once the stage's local gate and
deployment architecture review are complete. Stage 7 verifies the accumulated
architecture live. See [ADR 0007](docs/decisions/0007-prioritize-local-ai-engineering.md).

Stage 1 is active. Preparation and Slices 1.1–1.8 have recorded evidence.
The early Slice 1.3 AWS deployment was verified and torn down. The updated
release configuration awaits live verification. See the
[Stage 1 closeout report](docs/plans/stage-01-report.md#remaining-before-stage-2).

## Core use cases

| Use case | Intended outcome |
| --- | --- |
| Answer a product question | Grounded draft with evidence or explicit insufficient evidence |
| Investigate an account issue | Combine documentation and synthetic account facts |
| Review and resolve a case | Operator-controlled revision, review, and durable continuation |
| Propose a knowledge improvement | Evidence-backed FAQ proposal from selected resolved cases |

Use the upgraded-account-still-on-free-plan scenario throughout. Product completion
means these four use cases meet the agreed quality and operational gates. Additional
experimentation does not automatically expand the completion criteria.

## Stage 1: Establish the walking skeleton locally

Outcome: an operator asks a product question, receives a draft based on a fixed
reference pack, saves it, and reopens it locally with PostgreSQL.

Learn: a real Agents SDK tool loop, typed boundaries, baseline evaluations, trace
interpretation, and model usage metrics. Use real inference for the budgeted
baseline and prompt comparison, and synthetic responses for deterministic tests.

Gate: locally verified FastAPI/Streamlit journey with a bounded tool, owner-scoped
PostgreSQL persistence across application restarts, a versioned evaluation
baseline and prompt comparison, a Phoenix trace, a Grafana dashboard with verified
usage accounting, and safe failure behavior. Close with a reviewed AWS deployment
architecture, local infrastructure validation, and a live verification handoff.

Detailed plan: [Stage 1](docs/plans/stage-01.md).

## Stage 2: Improve answers with versioned retrieval

Outcome: answers search a larger versioned product knowledge collection and show
citations. Introduce LangChain retrieval and pgvector.

Learn: ingestion, chunking, embeddings, retrieval diagnostics, evidence provenance,
and RAGAS retrieval/grounding evaluations. Compare against the fixed-pack baseline.

Gate: valid source references; version-aware evidence; unanswerable-question tests;
measured retrieval/answer results and latency/cost tradeoffs. Define dataset-specific
acceptance criteria during stage planning rather than inventing universal scores.

## Stage 3: Add durable review and case continuation

Outcome: create, reopen, revise, review, and resolve a case across visits/restarts.
Introduce LangGraph as lifecycle owner.

Learn: explicit state transitions, human review interrupts, checkpointing, replay,
idempotency, transaction boundaries, and execution recovery.

Gate: demonstrated restart/resume; review tied to artifact version; no duplicated
business writes on repeated commands; integration tests and observable stalled work.

## Stage 4: Investigate synthetic account issues with specialists

Outcome: specialist conversations use authorized account/subscription facts to
investigate the recurring scenario and request missing information.

Learn: Agents SDK handoffs, tool contracts and permissions, guardrails, injection
resistance, failure handling, and agent/tool evaluation.

Gate: measured task success against authored scenarios; correct tool arguments;
invalid/unauthorized calls rejected in code; no invented account facts; bounded cost.

## Stage 5: Propose knowledge improvements with a crew

Outcome: selected resolved cases produce an operator-reviewed FAQ proposal.
Introduce a bounded CrewAI analyst/documentation/reviewer job.

Learn: role/task decomposition, dependent tasks, structured artifacts, cross-framework
tracing, job execution, and evaluating collaboration against a simpler baseline.

Gate: traceable supporting cases; no automatic knowledge publication; explicit
job failure/retry handling; measured quality and cost versus a single-agent baseline.

## Stage 6: Improve measured operational weaknesses

Outcome: improve selected core-use-case failures or inefficiencies discovered in
previous stages. Reliability basics remain required in earlier releases.

Learn: failure injection, load/concurrency behavior, alerting, sampled evaluation,
performance/cost tuning, and operational recovery.

Gate: agreed end-to-end scenarios pass locally; budgets and service targets are
justified by evidence; applicable recovery checks pass. Select the specific
improvements from measured results when planning this stage.

## Stage 7: Verify the deployment live

Outcome: step through the deployment architecture prepared by Stages 1–6 in an
approved AWS environment. Resolve any remaining architecture gaps needed for a
verified release.

Gate: review the Terraform plan and confirm the account, budget, verification window,
and teardown owner before provisioning. Verify protected GitHub OIDC delivery
with an immutable image, HTTPS and operator access, the four core journeys,
migrations and data survival across task replacement, private telemetry and
retention, smoke checks, recovery and rollback, and confirmed teardown. Record
the release identity, evidence, and any remaining limitations.

## Release and learning discipline

Every feature slice identifies an observable improvement, its main learning concept,
a hypothesis, local validation, and a short learning conclusion.
A stage can deepen an existing use case without adding a new one. Introduce a new
framework when its product responsibility becomes necessary, not merely to import it.

Keep changes small enough to explain. Offer focused explanations of consequential
classes/functions/blocks; expand on request. Record durable conclusions rather than
large transcripts. Version evaluation examples, evidence, prompts, model/judge
configuration, results, and cost estimates. Human-review early judge scores.

Use deterministic tests in normal CI and explicitly enabled, budgeted networked
evaluations. Establish release thresholds from baselines and human calibration.
Changes ship with applicable integration checks, documentation, and recovery guidance.
In each final slice, review deployment impact against the AWS/Terraform baseline,
implement feasible Terraform and GitHub Actions changes, and validate them locally
or in credential-free CI. Record decisions, remaining gaps, and live checks for
Stage 7. Earlier live verification is optional and requires separate approval.

## Prerequisites and open choices

- Repository preparation, remote configuration, and Stage 1 plan review are done.
- OpenAI credits and an active AWS account with Bedrock model quotas are available.
  OpenAI's Python SDK and Bedrock Converse are the intended provider interfaces;
  verify model-specific capabilities before using either in an adapter. Start with
  one provider path; add another when a comparison justifies it.
- Python 3.12 meets the checked OpenAI SDK Python requirements. Recheck compatibility
  and APIs when adding runtime dependencies in the API slice.
- Boardlight, a fictional team task-board SaaS, is selected. The
  [initial reference pack](docs/product/boardlight/README.md) and example questions
  establish the product evidence for Slice 1.1.
- Choose a cheaper capable initial model and explicit smoke-run/evaluation budgets
  before networked runs. Available credits and quotas do not set spending limits.
- The AWS baseline uses Terraform, GitHub OIDC, ECS/Fargate, public ALB HTTPS,
  Cognito with Google, and private RDS. Review the
  [platform runbook](terraform/platform/README.md) and confirm the target account,
  region, and a fresh budget before authorized live execution.
- Decide cloud telemetry destinations, access, retention, redaction, and durable
  storage in the relevant deployment architecture slice.

Resolve choices when they affect the active slice; independent local work can proceed.

## Optional future roadmap

External ticketing integrations, outbound responses, real customer data, additional
channels, autonomous actions, multilingual support, and larger-scale operations
remain optional. Adding any requires identifying the core use case improved, the
learning value, and the evidence that would justify the added complexity.
