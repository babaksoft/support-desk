# Stage 1: Coding session reports and summaries

## Remaining before Stage 2

Preparation A and B and Slices 1.1–1.8 are complete. Recorded evidence covers the
local ask/save/reopen journey, owner isolation, PostgreSQL persistence across API
replacement, local Phoenix traces and the Grafana dashboard, and two paid
12-case evaluation baselines. Both baseline runs missed the expected clarification
on two ambiguous questions, and the judge gave a wrong membership claim full
credit. Those are starting points for the prompt comparison.

1. **Slice 1.9 — Compare one prompt.** Agree a fresh budget for the paid run,
   compare one prompt candidate against the versioned baseline, calibrate judge
   results against human review, and record the prompt decision and costs.
2. **Slice 1.10 — Close local verification.** Count usage already returned by the
   provider when a later step fails or times out. Verify that usage is counted once
   and that missing usage remains visible. Confirm the local journey and failure
   checks against the closeout revision, reusing applicable passing evidence.
3. **Slice 1.11 — Close the AWS architecture review.** Review the existing public
   HTTPS, Cognito, private RDS, migration, and deployment workflow configuration.
   Decide the cloud telemetry design, implement feasible Terraform and GitHub
   Actions updates, and record local validation, gaps, and live verification steps.

The early Slice 1.3 CloudFront-based deployment verified operator access, one
grounded draft, rollback, and teardown. The later public ALB and private RDS path
has local Terraform evidence. Live checks for the current stack, including data
survival across ECS task replacement and cloud telemetry, carry forward to
[Stage 7](../../PLAN.md#stage-7-verify-the-deployment-live). Stage 2 can begin after
the three slices above meet the [Stage 1 completion criteria](stage-01.md#completion-evidence).

## Slice 1.1

Implementation record (2026-11-08): added the typed question/draft boundaries,
`POST /questions`, a packaged Boardlight v1 lookup, and an OpenAI Agents SDK adapter.
The application admits one generation per process with a 45-second deadline.
Input/body, turn, tool-call, and output-token limits are enforced in code;
provider retries are disabled. Citations must identify evidence actually returned
by the tool. Drafts remain unreviewed; these checks establish source identity,
not semantic grounding. SDK traces are disabled and Responses requests set
`store=False`. See the [local run/configuration path](../../README.md#run-the-local-api)
and [learning conclusion](../learning/slice-1.1.md).

Design revision (2026-11-08): separated health and question routers, kept business
values in the domain and the use-case request in the application layer, and added
HTTP-only health and stable error schemas. Corrected the bounded ASGI request stream,
declared Starlette directly, added an API-owned generic lifespan, and registered the
OpenAI client only for enabled inference. Composition settings are immutable Pydantic
values, direct asynchronous tests use pytest-asyncio, stable agent configuration is
reused, executable limits are centralized, and architecture checks are recursive.
Focused verification was added for these contracts. The final evidence below
supersedes the earlier verification runs.

Final local verification (2026-11-09): the capped Black check completed with all
40 files unchanged. isort, Ruff, strict mypy, lock consistency, OpenAPI generation,
source/wheel builds, `git diff --check`, and 41 deterministic tests passed. The
tests cover API contracts, composition, body-stream replay, domain and application
invariants, generic resource lifecycle, architecture rules, and the actual Agents
SDK loop with synthetic provider responses. The suite passed outside the restricted
sandbox, where its first asynchronous HTTP test stalls.

The current non-root image built as
`sha256:682a945b758c550e055e97c9bc365393c1b9b29805a7b3935c0e6878e965bad2`.
Its Docker health check, liveness endpoint, unconfigured readiness and question
responses, runtime UID 10001, packaged evidence, and paid-smoke module passed a
local smoke check. The wheel contains both route modules, the smoke runner, and all
four evidence documents.

Follow-up local verification (2026-11-09): after adding sanitized provider usage
diagnostics and the fixed paid-smoke runner, 43 deterministic tests, isort, Ruff,
strict mypy, and `git diff --check` passed. Black reformatted the two new modules
but exited at the mandatory 30-second cap, so it was not retried and remains
incomplete for that invocation. The user subsequently completed Black manually and
reported that it fixed one formatting issue. Lock consistency, OpenAPI generation,
source/wheel builds, and the rebuilt container smoke also passed.

The approved paid smoke used
`gpt-5.4-mini-2026-03-17` for exactly two authored questions: Free board capacity
(expect `BL-PLANS` v1) and refund policy (expect insufficient evidence).
The total experiment budget was USD 0.25; at most six model calls and 6,144
output tokens across both attempts, with no automatic retries. Stop after the two
attempts, including failures; further attempts need a new agreed budget. This is
an experiment budget, not an account-level spending control. The
[official model page](https://developers.openai.com/api/docs/models/gpt-5.4-mini)
lists Responses, function calling, and structured outputs, with standard input/
output prices of USD 0.75/4.50 per million tokens as checked on 2026-11-08.
Only authored questions and product evidence go to OpenAI; SDK tracing stays off.

Smoke execution (2026-11-09): `.env.smoke` passed existence, mode-`600`, and Git
ignore checks without its contents being read. The board-capacity attempt failed
with `APIConnectionError` and was not retried. Separate unauthenticated curl and
synthetic-key SDK checks then confirmed general OpenAI connectivity. The remaining
refund-policy attempt completed far enough to build live provider/tool diagnostics,
then failed a runner postcondition with `RuntimeError`. The runner emitted results
only after postconditions, so its draft, response IDs, usage, and cost were lost.
No secret appeared in output, and no further paid attempt was made.

The runner now flushes each sanitized case record before validating postconditions
and supports selecting one remaining authored case without retrying earlier work.
A regression test verifies that a completed case remains recoverable when a
postcondition fails.

Paid follow-up (2026-11-09): the approved USD 0.10 experiment ran each authored
case once with no retries. Both used one lookup and two model calls. Board capacity
returned `answered`, cited and read only `BL-PLANS`, and passed human review and all
postconditions. It used 1,801 input and 74 output tokens in 7.983 seconds, for an
estimated USD 0.00168375.

Refund policy returned `insufficient_evidence`, invented no eligibility or refund
rule, and appropriately requested authoritative clarification. It read and cited
`BL-PLANS` and `BL-UPGRADES`, rather than the authored expectation of no evidence,
so the strict postcondition failed. Human review accepts the safe evidence-gap
answer but records a semantic citation limitation: those sources show what the
agent inspected but do not prove that no refund policy exists. It used 2,158 input
and 169 output tokens in 3.872 seconds, for an estimated USD 0.00237900.

The follow-up totaled four model calls, 3,959 input tokens, no cached input, 243
output tokens, no reported reasoning tokens, and estimated cost USD 0.00406275.
SDK tracing remained disabled, Responses storage was false, and no credential
appeared in output. Live SDK/tool compatibility, bounded execution, structural
grounding, usage capture, and safe insufficient-evidence behavior are verified.
The semantic citation mismatch becomes a baseline case for Slice 1.8 rather than
being hidden or treated as proof of grounding quality. Slice 1.1 is complete.

## Slice 1.2

### Implementation

Implementation record (2026-11-09): added a Streamlit question form, draft and
evidence display, explicit unreviewed labeling, and safe empty-input, API, transport,
and invalid-contract failures. A typed HTTP client validates requests and parses
FastAPI results into the existing domain draft. The UI imports no repository or
agent adapter. Locked Streamlit and HTTPX runtime dependencies and two-service local
Compose orchestration provide API startup ordering and health checks.

### Deterministic and static verification

Streamlit AppTest followed the authored Free-board question through the form and
verified the draft and `BL-PLANS` evidence display. Client tests covered valid
results, declared API errors, transport failure, and invalid response payloads. All
55 deterministic tests passed outside the restricted sandbox, where the existing
asynchronous HTTP test stalls. isort, Ruff, strict mypy, lock consistency, Compose
configuration, source/wheel builds, relative-link verification, and
`git diff --check` passed.

Final formatting verification (2026-11-09): the required capped command completed
within 30 seconds and reported all 50 files unchanged:

```text
timeout 30s env UV_CACHE_DIR=<writable-cache> uv run black --check src tests
All done! ✨ 🍰 ✨
50 files would be left unchanged.
```

### Compose and browser verification

The networked Compose build completed from the locked dependency set. Compose waited
for the API health check before starting Streamlit. Both containers became healthy,
ran as the image's non-root `app` user, and exposed only localhost ports. The verified
image identities were:

- API: `sha256:204da36d9ca8e02113152893666127a3cef7492428b2f9639912b79e8b15b4c1`
- UI: `sha256:400c8d41944958ffd7b2367da0883dc896a1285fd0a29890c784e16754233851`

`GET /health/live` returned `{"status":"alive"}`, and Streamlit's health endpoint
returned `ok`. With inference explicitly disabled, the authored question returned
HTTP 503 with the declared `generation_unavailable` code and safe message. A real
headless Chromium session submitted the same question through the Compose-served UI
and displayed that safe message.

Browser review also used a temporary deterministic API adapter to verify the success
display without another paid model call. It returned the authored Free-workspace
capacity guidance with `BL-PLANS` v1, and the UI displayed the unreviewed warning,
draft, and evidence identity. The adapter and browser helper were temporary
verification tools and are not product dependencies.

Initial question form:

![Slice 1.2 question form](assets/slice-1.2/question-form.png)

Successful deterministic draft and evidence:

![Slice 1.2 answered draft](assets/slice-1.2/answered-draft.png)

Safe response from the inference-disabled Compose API:

![Slice 1.2 safe API failure](assets/slice-1.2/safe-api-failure.png)

No model call was made and no additional inference cost was incurred during Slice
1.2 verification.

### Learning conclusion

The typed HTTP boundary lets Streamlit distinguish safe application failures from
transport and contract failures without depending on repositories or agent internals.
Deterministic tests establish boundary behavior; the Compose and browser checks add
evidence for packaging, startup ordering, service connectivity, and operator-visible
behavior. See the [learning record](../learning/slice-1.2.md). Slice 1.2 is complete.

## Slice 1.3

Decisions recorded on 2026-11-11: use the existing AWS Organizations management
account in `us-east-1` as a bounded learning-environment exception, Terraform with
remote S3 state, GitHub OIDC, Cognito hosted login with Google and an explicit operator
group, and a default CloudFront HTTPS URL backed by a VPC origin, internal Application
Load Balancer, and one ECS/Fargate service. Reserve private database subnets for later
private RDS PostgreSQL. Treat USD 10 as a temporary deployment-experiment budget, not
an enforced service limit. The user completed the account budget alert, installed
Terraform 1.17.1, and verified temporary caller identity through the
`support-desk-bootstrap` Identity Center profile. No workload resources have been
provisioned. See [ADR 0001](../decisions/0001-manage-aws-infrastructure-with-terraform.md),
[ADR 0002](../decisions/0002-use-cognito-with-google-for-operator-access.md), and
[ADR 0003](../decisions/0003-use-a-cloudfront-vpc-origin-for-domain-free-https.md),
and [ADR 0004](../decisions/0004-use-the-existing-management-account-for-the-learning-deployment.md).

Implement Slice 1.3 in these review units:

1. Bootstrap encrypted, versioned, locked Terraform state and the restricted GitHub
   OIDC roles.
2. Add application authorization and deterministic authorized/unauthorized tests.
3. Add reviewable networking, ECR, ECS, load-balancing, CloudFront, Cognito, secret,
   health-check, and future database-subnet infrastructure.
4. Add immutable image build/deployment, smoke, rollback, and teardown workflows and
   guidance.
5. After explicit live-execution approval, provision, configure Google federation,
   deploy, verify, roll back, and tear down within the agreed budget.

### Bootstrap implementation

Local preparation on 2026-11-11 added the account-guarded Terraform bootstrap for
the encrypted, versioned, non-public S3 state bucket and repository-scoped GitHub
OIDC roles. The roles initially have state-only permissions; service permissions
wait for the concrete infrastructure review. Separate protected GitHub environments
gate state-reading plans and infrastructure applies so untrusted pull-request code
cannot obtain state credentials.

Terraform formatting and validation passed with Terraform 1.17.1 and locked AWS
provider 6.72.0. Two mocked Terraform tests passed, covering bounded resource names,
state retention, versioning, GitHub role names, and reuse of an existing account-level
GitHub provider. Provider download required network access; validation and tests made
no AWS API calls. An authenticated saved plan proposed the expected 11 additions with
no changes or deletions. The ignored inputs and plan are owner-readable only.

Live execution on 2026-11-11 applied that saved plan with 11 additions, no changes,
and no deletions. Terraform then migrated the bootstrap state from the ignored local
file to `bootstrap/terraform.tfstate` in the encrypted, versioned S3 bucket using
native lockfile locking. Remote state listed all 11 resources, and a fresh refresh
reported no configuration drift. The retained ignored migration backup is
owner-readable only. IAM has no direct charge; the small S3 state object and requests
begin minimal usage-based billing within the agreed budget.

### Authentication and authorization implementation

Local implementation on 2026-11-11 added a domain authentication contract, an
application-owned `operators` group decision, and infrastructure adapters for local
development and Cognito access tokens. The Cognito adapter verifies the RS256
signature, expiry, issuer, app client, access-token use, subject, and bounded group
claims. The API fails closed when authentication is unavailable, returns stable 401
and 403 responses, and keeps liveness public. Local Compose explicitly uses the
synthetic local operator; shared deployment must use Cognito.

PyJWT and its cryptography support are locked as runtime dependencies. The focused
authentication suite passed 13 tests and the complete deterministic suite passed all
77 tests. isort, Ruff, and strict mypy passed. Black identified one formatting change
before reaching its 30-second cap; the file was reformatted with the compatible Ruff
formatter, and Black was not retried as required after a timeout. Cognito and Google
resources and browser login remain for the infrastructure review unit.

### Application-platform infrastructure

Local implementation on 2026-11-12 added the account-guarded application stack under
`terraform/platform`. It defines six subnets across two supported Availability Zone IDs:
private CloudFront-origin subnets for the internal ALB, public application subnets
for an explicitly addressed Fargate task, and private subnets plus a subnet group for
the later RDS PostgreSQL destination. There is no NAT gateway. Security groups admit
ALB traffic only from the CloudFront origin-facing prefix list and task traffic only
from the ALB on the Streamlit port; FastAPI remains task-local.

The stack also defines an immutable, scan-on-push ECR repository, one API/UI task
definition pinned by image digest, an ECS service with deployment-circuit-breaker
rollback, seven-day CloudWatch logs, an internal ALB with Streamlit health checks,
a non-caching CloudFront VPC origin, a closed-sign-up Cognito user pool and operator
group, and a recoverable Secrets Manager container. Terraform creates no secret
version, so the OpenAI credential does not enter configuration or state. The service
desired count defaults to zero and is capped at one. Google federation, browser
authorization-code session handling, secret population, and task startup remain
explicit prerequisites rather than claimed capabilities.

Terraform 1.17.1 formatting and validation passed with locked AWS provider 6.73.0.
Two mocked tests passed, covering the subnet topology, stopped-by-default and one-task
service limits, immutable repository, exact image-digest construction, internal ALB,
disabled dynamic caching, closed public sign-up, and secret recovery window. The
provider download was networked; validation and mocked tests made no AWS API calls.
At this local implementation checkpoint, no platform plan had been produced against
the live account and no application resource had been provisioned. Delivery
operations are recorded below; the browser authentication session remains necessary
for the live Cognito journey.

### Delivery operations

Local implementation on 2026-11-12 added a manually dispatched, environment-gated
GitHub workflow for read-only planning, stopped-service provisioning, immutable
commit-image deployment, prior-digest rollback, retained-platform stop, and confirmed
teardown. It uses short-lived OIDC credentials and account checks. Deploy writes the
GitHub environment's OpenAI credential to the pre-created Secrets Manager container
without printing it; Terraform state still contains no secret value. Release tags
are immutable and retries reuse the existing digest. Teardown requires an exact
confirmation and explicitly deletes retained images before the non-force-deletable
repository.

The bootstrap roles now have separate read-only plan and enumerated apply policies.
IAM role management remains restricted to the platform's task-role names; other
platform APIs with no consistent resource-level authorization use explicit actions
with the protected GitHub environment and provider account guard as controls. A local
bootstrap apply is required before the workflow can use these permissions.

A bounded standard-library deployment smoke checks the HTTPS entry point, exact
Streamlit health body, and application root without authenticating or invoking a
model. Deterministic tests cover healthy, unsafe-URL, unhealthy, and transport-failure
paths. This does not satisfy the live authenticated journey or unauthorized API
evidence. Google federation and browser token forwarding remain prerequisites to
starting the service.

Local verification passed Terraform formatting and validation for both stacks, two
bootstrap mocked tests, two platform mocked tests, workflow YAML parsing, isort,
Ruff, strict mypy across 59 files, all 83 deterministic tests, relative-link checks,
and `git diff --check`. The required Black command identified the new smoke module
for reformatting but reached the 30-second cap, so it was not retried; Ruff's
Black-compatible formatter applied that change and the subsequent static checks
passed. No workflow was dispatched and no live resource, secret, image, or state was
changed during that implementation unit.

OIDC correction (2026-11-13): the first protected plan workflow reached AWS but STS
rejected its web-identity token. CloudTrail showed that GitHub issued the repository's
new immutable subject format with numeric owner and repository IDs, while the role
trusted the legacy name-only subject. The bootstrap now validates and includes both
public immutable IDs in the plan and apply trust policies. Mocked tests pin the exact
repository-and-environment subjects and reject malformed IDs. Applying this correction
updated only the two role trust policies before the workflow was retried.

### Live stopped-platform provision

Live execution on 2026-11-13 used the approved existing account in `us-east-1` and
the USD 10 experiment budget. The protected plan completed successfully before the
provision operation. Initial applies exposed four AWS provider read calls missing
from the least-privilege GitHub policies:
`cognito-idp:GetUserPoolMfaConfig`, `ec2:GetSecurityGroupsForVpc`,
`ecs:ListServiceDeployments`, and `ecs:DescribeServiceDeployments`. Each correction
updated only the plan and apply inline policies, with `0` resources added and
destroyed, and a mocked bootstrap assertion now covers all four actions.

Recovery run `43402855195` completed the idempotent provision. Terraform reported one
ECS service replacement while reconciling the partial state; the service never ran a
task. A read-only post-apply check reported the service `ACTIVE` with desired,
running, and pending counts all zero. The Secrets Manager container reported zero
versions, confirming that provisioning did not copy the OpenAI credential. No image
was built, no model was invoked, and deploy, smoke, rollback, stop, and teardown
evidence remain pending.

### Federation preparation

Local preparation on 2026-11-13 corrected the browser authorization-code boundary
before starting a task. Streamlit's supported OIDC integration requires the exact
`/oauth2callback` path and a confidential client, so the planned update replaces the
transitional public Cognito client, enables only Google, and generates separate
Cognito-client and identity-cookie secrets into encrypted remote state and a
recoverable Secrets Manager value. The UI starts through a bounded wrapper that
writes owner-only runtime OIDC settings, prompts for login, and forwards only the
Cognito access token to the task-local API. Application authorization remains the
`operators` group decision.

Focused UI tests passed all 15 cases, and the complete deterministic suite passed all
86 tests. isort, Ruff, and strict mypy passed. Black identified the new server wrapper
for formatting before reaching its 30-second cap, so it was not retried; the compatible
Ruff formatter applied the change and the subsequent static checks passed. Terraform
format and validation passed, and both mocked platform tests passed after adding
assertions for the callback, confidential client, Google-only provider, and secret recovery.
A read-only live plan against the stopped stack proposed 6 additions, 2 in-place
updates, and 3 replacements/deletions; it keeps the ECS desired count at zero and
renders generated secret values only as sensitive. No plan was applied. The exact
Google redirect URI remains
`https://support-desk-509399640122.auth.us-east-1.amazoncognito.com/oauth2/idpresponse`.
Manual configuration then created the Google web client and added Google to the
existing Cognito user pool. Read-only verification reported provider type `Google`,
scopes `openid email profile`, mappings for `email`, `email_verified`, and the
automatic username mapping, plus Cognito's expected generated provider group. The
separate `operators` group remains the application authorization boundary. The
transitional app client still supports only `COGNITO` with the root callback, as
expected before the reviewed stopped-stack apply. Verification queries selected
only non-secret fields; the Google client secret remained in the provider consoles.

Pre-commit review separated `secretsmanager:GetSecretValue` from the wildcard
Terraform refresh actions and limited it to the generated Streamlit authentication
secret ARN pattern for both GitHub roles. Three mocked bootstrap tests passed, and
the live bootstrap plan proposed only two in-place policy updates with no additions
or deletions. This preserves Terraform refresh while preventing either workflow role
from reading unrelated account secret values through that permission.

### Live deployment and recovery

The reviewed federation update and first baseline deployment completed on 2026-11-13.
Baseline run `43452134530` deployed image
`sha256:ac7ab818e2b82e436891b444848697ad44d4b034d1aad3b60f19f830635bba68`.
The first authentication release reached a healthy task but its post-apply read failed
because the apply role lacked scoped access to the generated Streamlit authentication
secret. A saved bootstrap plan added `secretsmanager:GetSecretValue` only for that
secret's ARN pattern to the plan and apply roles, with two in-place changes and no
additions or deletions. Recovery run `43455587809` then deployed digest
`sha256:1bfe212cf9420fb240ff95d2dfd59924ae604935474d393facf936a2bbf052ee`.

Browser verification found two application-boundary defects. The UI launcher encoded
Streamlit's repeatable `secrets.files` option as a JSON array, so the supported OIDC
settings were not loaded and `st.user` lacked `is_logged_in`. A focused regression
test now pins the exact CLI argument. The subsequent login redirect failed with
`invalid_scope` because Streamlit requests `openid email profile` while the Cognito
client allowed only `openid email`; Terraform now allows the required `profile`
scope, with a mocked assertion. PRs 2 and 3 passed CI and deployed through runs
`43457349437` and `43459705433`. Their immutable digests were respectively
`sha256:8908b28c52a1600d7367e0e55fc6bce58dc7440703bd3cc6d6b4f803e133e449`
and `sha256:8faea7d0c19c174a18c3375b50d15f1a60f269ea42e0957526d71314462c6aa5`.

### Live verification, rollback, and teardown

The authenticated browser journey first demonstrated application-owned authorization:
the Google-federated actor without `operators` membership was rejected with
`Operator access is required`, and no model request was made. After the same actor was
added to the Cognito group, one explicitly initiated billable question asked how many
members a Free workspace can have. The deployed application returned an unreviewed
draft stating the five-member limit, including the owner and pending invitations,
and displayed `BL-PLANS` version 1 as evidence. This verifies the intended login,
access-token forwarding, API authorization, model/tool, and evidence-display path
with synthetic product data.

Sign-out retains one known interoperability limitation. Streamlit 1.63 clears its
application cookies and then sends generic OIDC RP-initiated logout parameters to the
discovered end-session endpoint. Amazon Cognito's
[logout endpoint](https://docs.aws.amazon.com/cognito/latest/developerguide/logout-endpoint.html)
instead requires its own `logout_uri` or authorization-request parameter set, and it
does not sign the user out of a social identity provider. Cognito therefore displayed
a required-parameters error after the local app session was cleared; a later fresh app
session could reuse the remaining Cognito/Google session without showing Google again.
This is not evidence of a failed application logout, but provider-level single sign-out
is not delivered in this slice.

Rollback run `43462838459` passed the public post-rollback smoke and restored the
prior digest ending `e133e449` as ECS task-definition revision 6 while retaining the
Cognito scope correction. Cost Explorer then reported an explicitly estimated,
incomplete same-day view of USD 0.001688958 for EC2-related usage and USD 0.0000000495
for EFS, with CloudWatch at zero; billing data can arrive later. The single browser
model request did not expose token usage in the UI, so no unsupported inference-cost
claim is recorded. The account budget alert and USD 10 experiment ceiling remained
the spending controls.

Confirmed teardown run `43464080681` passed in 15 minutes 52 seconds. It permanently
removed the retained ECR images before destroying the platform. The remote platform
state is empty; ECS reports the named cluster `INACTIVE`; the named CloudFront
distribution, VPC, and ECR repository are absent. Both runtime secrets are scheduled
for their recovery window. The encrypted Terraform state bucket and restricted GitHub
OIDC bootstrap roles remain intentionally available for later slices. Slice 1.3 is
complete.

## Slice 1.4

### Persistence semantics and implementation

Implementation record (2026-11-16): added domain-owned generation persistence
contracts and a Db-prefixed async SQLAlchemy adapter. Each accepted initial request
uses a client submission UUID to create one interaction and one started attempt in a
short transaction. Inference runs after that transaction closes. A second transaction
records `succeeded`, `failed`, `timed_out`, or `cancelled`; successful attempts retain
the model identifier, draft, review state, and normalized evidence references, while
failure records exclude provider exception text.

An exact duplicate submission by the same authenticated actor replays its durable
outcome without another model call. Reusing the UUID for different actor/input/retry
fields is a conflict. An explicit retry has a new submission UUID, names one terminal
failed, timed-out, or cancelled attempt, stays on the original interaction, and may be
the only direct retry of that attempt. A later retry can name the latest failed
attempt. Question text alone is not a deduplication key, so deliberate new submissions
remain distinct potentially billable attempts.

Interactions become purge-eligible 30 days after initial acceptance. The repository
implements the purge operation, but no automatic scheduler is claimed. Durable cloud
PostgreSQL provisioning and persisted-result browsing remain in Slice 1.5.

The reviewed Alembic baseline creates interactions, attempts, and evidence with UUID
keys, bounded authored fields, column comments, foreign keys, uniqueness constraints,
outcome/result consistency checks, and retention indexes. Compose uses the pinned
official PostgreSQL 17.12 image, applies migrations before API startup, keeps the
database private to the Compose network, and retains data in a named volume. Runtime
generation now requires an explicit `DATABASE_URL`. SQLAlchemy 2.1.8, psycopg 3.3.9,
and Alembic 1.20.1 are locked. CI adds an explicit PostgreSQL service and separate
migration/repository job; ordinary tests still skip integration checks when no
`TEST_DATABASE_URL` is supplied.

Organization revision (2026-11-16): grouped the persistence foundation under
`support_desk.infrastructure.db`, with separate factory, shared metadata, interaction
mapping, generation-attempt mappings, and repository modules. The package boundaries
export composition-facing factories and the Db-prefixed repository while keeping
mapping ownership explicit. [ADR 0005](../decisions/0005-persist-generation-attempts-around-model-calls.md)
records the durable transaction, idempotency, retry, failure-data, and retention
choices independently of this module layout.

### Verification and learning conclusion

A disposable PostgreSQL 17.12 container verified full upgrade, metadata/schema drift
checking, downgrade to base, re-upgrade, normalized successful-draft replay, a
concurrent duplicate race resolving to one attempt, failed-attempt and retry linkage,
invalid retry rejection, and retention deletion. The final
complete run passed all 95 tests with PostgreSQL enabled. isort, Ruff, strict mypy,
lock consistency, Compose configuration, source/wheel builds, relative-link checks,
and `git diff --check` passed. Alembic offline SQL generation also completed.

The required Black check identified four files but exited at the 30-second cap. It
was not retried, in accordance with repository policy. Ruff's compatible formatter
applied exactly those mechanical changes; Black remains incomplete for this slice's
local verification rather than being reported as a formatting failure.

The evidence supports the hypothesis that durable admission plus separate terminal
finalization makes nondeterministic failures explainable without holding a database
transaction across the model call. Idempotency is an authenticated request property,
while explicit retry linkage preserves the provenance of deliberate repeated work.
See the [learning record](../learning/slice-1.4.md). Slice 1.4 is complete.

Implementation and verification record (2026-11-16): a submission UUID now provides
idempotency per authenticated request; exact repeats replay the stored outcome without
another model call, conflicting reuse is rejected, and retries use a new submission
UUID linked to one failed, timed-out, or cancelled attempt. PostgreSQL stores model,
time, outcome, draft, and evidence provenance but not provider exception text. The
application creates and finalizes attempts in separate transactions around inference.
Interactions become purge-eligible after 30 days.

SQLAlchemy 2.1.8, psycopg 3.3.9, Alembic 1.20.1, a reviewed baseline, Compose
PostgreSQL 17.12, and a dedicated CI service implement the slice. The disposable
database tests exercised upgrade, schema/metadata comparison, downgrade, re-upgrade,
success replay, a concurrent duplicate race, failure/retry linkage, invalid retry
rejection, and retention purge.
All 95 tests passed with PostgreSQL enabled; isort, Ruff, strict mypy, lock consistency,
Compose validation, package builds, and documentation/link checks passed. Black found
four files to reformat but reached its required 30-second cap; the compatible formatter
applied those changes, and Black was not retried after timeout. See the
[implementation report](stage-01-report.md#slice-14) and
[learning conclusion](../learning/slice-1.4.md).

## Slice 1.5: Save and reopen through the UI

The learning hypothesis was that a product-question interaction can support
reopening before the application needs a case lifecycle. The generation path
already records the question, attempt, draft, and evidence. The read path
projects only successful drafts into the authenticated owner's history. The
operator can reopen the same unreviewed output without a provider call. A
support case later adds investigation, review, and resolution.

The Streamlit form reuses the submission UUID when resending the same question
in a session. The API lists summaries newest first and loads the stored draft by
interaction ID. Failed attempts retain their safe outcome for provenance and
stay out of saved-draft history. The existing Alembic revision is unchanged.

Local verification on 2026-12-02 used PostgreSQL 17.12 and a deterministic
generator. The API saved one result for duplicate submissions, reopened the
same draft and evidence after replacing the API instance, rejected access by
another operator, and left synthetic bearer and provider diagnostic values out
of stored records. A Streamlit test reopened a saved draft in a fresh session.
Terraform validation and mocked tests covered the private encrypted database,
ECS secret injection, and the migration prerequisite for API startup. All 97
pytest tests passed with PostgreSQL enabled. The local image built successfully,
loaded the three bundled RDS trust anchors, and ran Alembic to the expected head
using the deployment-style PostgreSQL environment variables. isort, Ruff, mypy,
and documentation checks passed. Black reached its 30-second cap.

A local Chromium session reopened a saved draft served by a synthetic API fixture.

![Saved question, unreviewed draft, and versioned evidence](assets/slice-1.5/saved-draft.png)

The release configuration uses private, encrypted RDS storage and a one-shot
migration container with a PostgreSQL advisory lock. The short synthetic-data
experiment shares an RDS administrator between the API and migrator. Task
replacement refreshes the injected password after rotation. The
[platform runbook](../../terraform/platform/README.md) covers the budget,
schema-compatible image rollback, replacement smoke, and teardown. Carry live RDS
provisioning and verification forward through the Slice 1.11 architecture handoff.

## Slice 1.6: Trace the agent journey in Phoenix

The hypothesis was that static operation names, timing, and outcomes would show
where generation failed while keeping support content out of telemetry. Two local
traces from the real Agents SDK with synthetic Responses output each showed
the question request, the agent run, and the reference tool on the same trace.
The successful request returned HTTP 200. The rejected source selection returned
HTTP 502, with `lookup_failed` on the tool span. Serialized OTLP tests verified
the attribute allowlist and the absence of support content, identifiers, and raw
exceptions. These traces identify the failed step. Assessing grounding still
requires the draft and its cited evidence.

Local verification on 2026-12-03 used Phoenix 20.1.0, OpenTelemetry 1.45.2,
and PostgreSQL 17.12. The two traces survived Phoenix container replacement.
With Phoenix stopped, export failed in the background and the API still saved
and reopened a new draft. The built API image also sent an HTTP 503 span over
the Compose network with inference disabled. The local Phoenix port was bound
to loopback.

All 94 deterministic tests and all five PostgreSQL integration tests passed.
isort, Ruff, strict mypy, Compose configuration, and documentation checks passed.
Black reformatted three files before reaching the 30-second cap. Black verification
remains incomplete for that run. Cloud tracing is part of the Slice 1.11
architecture handoff.

## Slice 1.7: Add operational metrics and a dashboard

The hypothesis was that aggregate metrics could show failure frequency and
latency while keeping support content in the application. In local Compose,
Prometheus 3.11.1 scraped the API's private listener and Grafana 13.0.1 loaded
the nine provisioned panels. With inference disabled, saved history returned 200,
generation returned 503, and `/metrics` on the application port returned 404.

Three successful synthetic SDK runs and three rejected tool calls produced six
observed model calls, three unknown runs, and three tool failures. Three
idempotent replays and saved-draft reads added HTTP activity only. The dashboard's
estimated USD 0.000639 matched the observed synthetic usage at the documented
pricing basis. Automated tests checked route-template labels, omitted support
content, and unknown usage after validation failure, cancellation, or a missing
usage payload. Metrics show how often a failure occurs. Phoenix traces show
which part of a particular run failed, and provider billing establishes the charge.

Chromium rendered all nine panels against the synthetic request series. With
Prometheus stopped, the API saved, replayed, and reopened another draft.
A replacement Prometheus retained prior samples on the named volume and
scraped the counter increment from the outage period.

![Local operations dashboard with synthetic request and token metrics](assets/slice-1.7/operations-dashboard.png)

After switching Compose to the cached hardened images, Prometheus 3.11.3
retained the HTTP 200 and 503 samples across replacement. Grafana 13.2.0
provisioned the nine panels and queried those samples using the pinned
Prometheus data source plugin. Docker reused the existing images for these checks.
The Compose configuration now pins those image digests, uses Grafana's default
data source installation, and persists `/var/lib/grafana` in one named volume.

All 98 deterministic and five disposable PostgreSQL integration tests passed.
Black, isort, Ruff, strict mypy, package build, Compose, Prometheus configuration,
and relative documentation links passed. The
[usage accounting follow-up](stage-01.md#slice-110-close-out-local-verification)
belongs to local closeout. Cloud metrics verification carries forward through the
Slice 1.11 architecture handoff.

## Slice 1.8: Establish the evaluation baseline

The versioned dataset covers 12 authored Boardlight questions. Fixture replay
is repeatable and records independent schema, citation, status, and tool checks.
The grounding control passed those checks while its cited source contradicted
its claim. The human rubric records that failure. New abstentions return an empty
evidence list and existing saved abstentions reopen under the same contract.

![Streamlit showing the synthetic refund abstention](assets/slice-1.8/abstention.png)

Local verification on 2026-12-03 passed 109 tests, including six disposable
PostgreSQL integration cases and the locked RAGAS integration through a synthetic
OpenAI transport. Black formatted the changed files and reached the 30-second
cap, so formatting verification remains incomplete. The
[evaluation runbook](../learning/slice-1.8.md) records the opt-in paid procedure.

### Slice 1.8 pre-smoke refactor

Pre-smoke refactor step 1 (2026-12-04): the relocated Compose file resolved to
the same configuration with tracing and metrics enabled. The comparison covered
the `support-desk` project, all four named volumes, metrics mounts, loopback
bindings, and repository-root build contexts. A disposable project with host ports
disabled applied migration `20261116_01`. API liveness and Streamlit health
returned HTTP 200. With inference disabled, API readiness and question submission
returned HTTP 503 with `generation_unavailable`. The disposable resources were
removed after verification.

Pre-smoke refactor step 2 (2026-12-04): Compose built the shared API image once
through the migration service. FastAPI and Alembic used the same image ID, and
the dedicated Streamlit image supplied its own command and health check. Both
images ran as UID 10001 and installed the same locked Python dependencies.
Both optional profiles resolved. Standalone migration and full-stack startup
each applied migration `20261116_01` in a disposable project. The full stack
passed the API and UI health checks and returned HTTP 503 for question submission
with inference disabled.

The AWS workflow now builds the API Dockerfile for the single ECS release image.
A local `linux/amd64` build verified the Uvicorn and Alembic entry points, the
migration files, and the RDS CA bundle. The Cognito UI launcher reached Streamlit
health with synthetic settings and networking disabled.

Pre-smoke refactor step 3 (2026-12-04): both Dockerfiles use the same locked
dependency layer and BuildKit `uv` download cache. The builder installs the
project non-editably after copying the source. The runtime keeps the installed
environment and the files required by the existing commands, including the
Streamlit script at its existing absolute path.

On the same builder, both warm rebuilds reused the dependency and project layers.
A source-only change rebuilt the project layer once. Both images reused the
dependency layer, and the second build reused the new project layer. Changing
only the locked `idna` version in a temporary build context reran dependency
installation. `uv` prepared one package and reused the cached downloads for
the other packages. The second image reused the resulting dependency layer.

The disposable Compose stack applied migration `20261116_01`, passed the API
and UI health checks, and returned the expected HTTP 503 with inference disabled.
Both images ran as UID 10001 and imported the project from the installed wheel.
The local `linux/amd64` release build verified all three ECS entry points, the
RDS CA bundle, and the packaged Boardlight references. The Cognito launcher
reached Streamlit health with synthetic settings and networking disabled.

Pre-smoke refactor step 4 (2026-12-04): Pydantic Settings loads API and UI
configuration from the process environment and an optional `.env` in the
working directory. Synthetic fixtures verified startup with defaults, file
loading, shell precedence including empty overrides, and inference validation.
Compose interpolation passed with both optional profiles and preserved the
standard project volume names. A disposable Compose stack applied migration
`20261116_01`, passed the API and UI health checks, and returned HTTP 503 with
inference disabled. Host Alembic applied the same migration using an explicit
synthetic env file. The local `linux/amd64` release build preserved the ECS
entry points and started the Cognito launcher with synthetic settings.

The default suite passed 105 tests, and all six PostgreSQL integration tests
passed separately. isort, Ruff, mypy, the package build, lockfile validation,
and relative-link checks passed. Black reached its 30-second cap and remains
incomplete. Paid smoke and evaluation continue to require explicit
`.env.smoke` loading and an agreed budget.

### Paid evaluation closeout

On 2026-12-04, two full 12-case evaluations completed using the pinned
GPT-5.4 mini snapshot and RAGAS 0.4.4. An earlier networked attempt produced
all drafts and received authentication errors from Chat Completions for the
judge. The final adapter uses structured outputs on the Responses API for
the same RAGAS prompts and scoring. Synthetic Boardlight data was approved
for both model roles. No cloud deployment was performed.

Both completed runs passed all schema and tool checks. Both answered the
two ambiguous questions instead of asking the expected clarifying questions.
Rubric review also found an incorrect Free-plan membership implication that
the judge scored 1.00. The reports, per-case verdicts, latency, and cost are
summarized in the [learning record](../learning/slice-1.8.md#paid-baseline-on-2026-12-04).
Across all attempts, USD 1.29961 was reserved against the approved USD 2.00.
Observed usage implied USD 0.14822, with eight calls missing usage.

The fixture reports matched byte for byte. The credential-free suite passed
105 tests, including the updated RAGAS mock-transport test, with six PostgreSQL
tests skipped in this run. isort, Ruff, and mypy passed. Black reached the
30-second cap in the initial check. The maintainer then ran the quality check
script and confirmed all checks passed, including Black. Slice 1.9 will use the
completed baseline to compare prompt changes and calibrate the judge.
