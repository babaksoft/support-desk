# Support Desk

Support Desk is a Python learning project for building and operating a small,
evidence-based support application for one fictional SaaS product. Its primary
learning focus is AI Engineering, LLMOps, and DevOps.

The local Streamlit interface sends product questions to FastAPI, which drafts
guidance through an OpenAI Agents SDK reference-lookup tool. It displays an
unreviewed answer with versioned evidence or an explicit evidence gap. Deterministic
tests exercise the UI, API, and real SDK loop with synthetic provider responses. A
bounded paid smoke verified live inference, including one recorded semantic citation
limitation. When inference is enabled, PostgreSQL records interactions and safe
generation-attempt outcomes. Operators can reopen their saved questions, drafts,
and evidence in Streamlit. The cloud deployment is currently torn down.

## Capabilities

- `POST /questions`: bounded question generation with structured drafts and citations.
- `GET /interactions` and `GET /interactions/{interaction_id}`: paged saved questions
  and draft detail for the authenticated operator.
- `GET /health/live`: process liveness; `GET /health/ready`: local configuration readiness.
- Streamlit question form and Saved drafts view with evidence and safe failures.
- Application-enforced operator authorization with local and Cognito adapters.
- Durable PostgreSQL interactions, generation provenance, idempotent submissions,
  explicit retry linkage, and safe failure categories.
- Optional local Prometheus metrics and a provisioned Grafana operations dashboard.
- Packaged Boardlight v1 evidence, also included in the wheel and container.

## Product scope

The fictional supported product is Boardlight, a team task-board SaaS with Free and
Pro workspace subscriptions. The [initial reference pack](docs/product/boardlight/README.md)
defines its authored product rules and example questions.

Support Desk has four intended use cases: answer a product question,
investigate an account issue, review and resolve a case, and propose a knowledge
improvement. Support responses and knowledge proposals require operator review.
This increment covers general product guidance using authored documentation.
Account tools and case workflows remain planned.

## Data and cloud usage

Model inference and model-based evaluations may transmit selected inputs to cloud
providers and incur charges. AWS deployment incurs infrastructure charges.
The OpenAI Agents SDK trace exporter stays disabled. Optional local Phoenix
tracing sends timing and outcome metadata to the local collector. PostgreSQL
stores the authenticated subject, question,
submission/retry identities, model identifier, timestamps, safe outcome, and a
successful draft with evidence. Failures are stored as safe categories. Saved
drafts are visible only to the operator who asked the question. Interactions
become purge-eligible after 30 days. Automatic purge scheduling is planned. The OpenAI Responses request
sets `store=False`; this does not establish provider-side zero retention. Inference
sends the question, instructions, output schema, and selected evidence to OpenAI.
Use authored questions only. Local telemetry does not imply local inference.

## Architecture overview

The intended architecture is a modular monolith with domain values, application
use cases, and infrastructure adapters. FastAPI serves the application boundary;
the Streamlit operator interface calls it through a typed HTTP client. Framework
responsibilities and the planned production stack are recorded in [DESIGN.md](DESIGN.md).

## Technology

Streamlit and HTTPX implement the operator client. FastAPI, Starlette, Pydantic,
PyJWT, Uvicorn, OpenAI Agents SDK, and the OpenAI client implement the current API.
PostgreSQL, SQLAlchemy's async API, psycopg, and Alembic implement persistence.
Starlette supplies ASGI types and response primitives for the bounded request
middleware. Prometheus and Grafana collect and display local operational metrics.
Pydantic Settings loads API and UI configuration.
Python 3.12 and uv manage the package and locked dependencies. Black
and isort format code; Ruff checks lint, annotations, and Google-style docstrings;
mypy checks types in strict mode; pytest, pytest-asyncio, and Streamlit AppTest run
deterministic tests. GitHub Actions configures independent checks for pull requests
and pushes to `master`.

## Quick start

From the repository root, use Python 3.12 and uv 0.12.7 (the CI version).
See the official [uv installation instructions](https://docs.astral.sh/uv/getting-started/installation/)
if needed. Dependency installation is networked and downloads packages from PyPI;
uv may also download Python if 3.12 is unavailable locally.

```bash
uv sync --locked
```

This creates `.venv` and installs the project and development tools from `uv.lock`.
Subsequent `uv run` commands use that environment automatically. The current checks
require no model credentials, database, or cloud services.

## Run the local API

After the locked install above:

```bash
uv run uvicorn support_desk.composition.api:build_app --factory --host 127.0.0.1 --port 8000 --workers 1 --limit-concurrency 8 --no-access-log
```

For opt-in traces from this host process,
[start the standalone Phoenix collector](#local-phoenix-tracing).

Open `http://127.0.0.1:8000/docs` for the contract. In the default configuration,
liveness succeeds and readiness/question generation return 503. Readiness checks
generation and authentication configuration only; it does not contact OpenAI,
Cognito, or verify external access.

In another terminal, start the operator interface:

```bash
uv run streamlit run src/support_desk/composition/ui.py --server.address 127.0.0.1 --server.port 8501
```

Open `http://127.0.0.1:8501`. The default API remains inference-disabled, so a
submitted question shows the safe configuration failure until inference is
explicitly enabled.

## Configuration

The local API and Streamlit commands load an optional `.env` from the working
directory. Run them from the repository root and use [the example](.env.example)
as a template for local settings. Exported variables take precedence, including
explicitly empty values. An unset, empty, or `0` inference flag disables
generation. The example uses `0` and contains no credentials.

| Environment variable | Behavior |
| --- | --- |
| `SUPPORT_DESK_AUTH_MODE` | `local` for loopback development or `cognito` for deployed token verification; defaults to `local` |
| `SUPPORT_DESK_COGNITO_ISSUER` | Exact HTTPS Cognito user-pool issuer; required in `cognito` mode |
| `SUPPORT_DESK_COGNITO_CLIENT_ID` | Cognito app client accepted by the API; required in `cognito` mode |
| `SUPPORT_DESK_UI_AUTH_MODE` | `local` for the loopback UI or `cognito` for Streamlit OIDC login; defaults to `local` |
| `SUPPORT_DESK_COGNITO_CLIENT_SECRET` | Confidential Cognito client secret supplied to the deployed UI from Secrets Manager |
| `SUPPORT_DESK_SESSION_COOKIE_SECRET` | Streamlit identity-cookie signing secret supplied from Secrets Manager |
| `SUPPORT_DESK_PUBLIC_URL` | Public deployed UI root used to construct the exact `/oauth2callback` URI |
| `SUPPORT_DESK_OPERATOR_GROUP` | Cognito group authorized for operator use cases; defaults to `operators` |
| `SUPPORT_DESK_ENABLE_INFERENCE` | Set exactly `1` to permit paid generation |
| `SUPPORT_DESK_PHOENIX` | `off` by default, `host` for a host API, or `compose` for a Compose API; requires local authentication when enabled |
| `SUPPORT_DESK_METRICS` | `off` by default or `compose` to enable the unpublished scrape listener with local authentication |
| `SUPPORT_DESK_MODEL` | Explicit OpenAI Responses model ID; no default |
| `OPENAI_API_KEY` | Provider credential, required when enabling inference |
| `DATABASE_URL` | SQLAlchemy PostgreSQL URL for saved drafts; required for inference |
| `SUPPORT_DESK_API_URL` | Streamlit API root; defaults to `http://127.0.0.1:8000` |

`local` authentication creates a synthetic operator and is allowed only for the
documented loopback and local Compose paths. A shared deployment must use `cognito`;
the API then verifies the RS256 signature, expiry, issuer, app client, access-token
use, and group claims before the application authorizes the `operators` group.
Health endpoints remain public. Reviewable Terraform and a protected manual delivery
workflow define the Cognito and application infrastructure, immutable image delivery,
rollback, stop, and teardown. The temporary Slice 1.3 platform completed its live
Google-federated operator journey, rollback demonstration, and confirmed teardown.
The application resources and release images are no longer deployed; encrypted remote
state and restricted GitHub OIDC bootstrap roles remain for later slices. Streamlit
clears its application session on sign-out, but provider-level Cognito/Google single
sign-out remains a documented interoperability limitation.

Do not enable inference until a model and run budget are agreed. Export credentials
through your shell's secret mechanism; keep them out of source and command history.
After approval, set the variables and restart the same API command. Invalid enablement
values and enabled inference without both other settings fail during process startup.
A local-mode request is:

```bash
curl --fail-with-body http://127.0.0.1:8000/questions -H 'Content-Type: application/json' -d '{"question":"How many boards can a Free workspace have?"}'
```

**Networked, billable, data-sharing:** each accepted request when enabled may make
up to three model calls. Limits are source constants: 2,048 question characters,
16 KiB HTTP body, one active generation per process, 45-second overall deadline,
40-second provider timeout, two lookup calls (up to four sources each), and 1,024
output tokens per model turn (up to 3,072 total). Provider retries are disabled;
failures require explicit retry. These bound a request, not cumulative spending.
Cancellation cannot guarantee that remote inference stops or incurs no charge.
API failures contain stable `code` and safe `message` fields. HTTP 401 means the
access token is invalid, 403 means the actor lacks operator access, 413 means the
request is too large, 429 means busy, 502 means generation failed, 503 means a
dependency is unavailable, and 504 means the deadline was exceeded.

### Paid model smoke

**Networked, billable, data-sharing:** the Slice 1.1 smoke sends two authored
questions and selected Boardlight evidence to OpenAI. It uses the pinned
`gpt-5.4-mini-2026-03-17` snapshot, disables SDK tracing and provider storage,
permits at most six model calls and 6,144 output tokens, and has no automatic
retries. The completed follow-up experiment budget was USD 0.10.

Create the ignored, mode-`600` `.env.smoke` file outside Codex output with the
three provider settings above. Load it explicitly when running the fixed experiment:

```bash
uv run --env-file .env.smoke python -m support_desk.composition.model_smoke
```

The command emits sanitized JSON Lines containing each completed case before its
postconditions, followed by the aggregate report. Records include drafts,
tool/source behavior, response IDs, token usage, latency, and estimated standard
token cost. It never emits the credential. Each execution is a new paid experiment
and requires an agreed budget.

The recorded follow-up used four model calls, 3,959 input tokens, and 243 output
tokens, with estimated standard token cost USD 0.00406275. Board capacity passed
the authored evidence expectation. Refund policy safely returned insufficient
evidence but cited the plan and upgrade sources it inspected; those citations do
not prove that no separate refund policy exists. This limitation is retained for
the evaluation baseline.

Use one worker and localhost: the admission slot is process-local. The local
authentication adapter is not a shared-hosting access control; deployed Cognito
configuration and login arrive with the Slice 1.3 infrastructure.

## Local Compose

Run these Compose commands from the repository root. The root project directory
keeps the existing project name and named volumes.

**Networked build:** downloads base images and locked dependencies.

```bash
SUPPORT_DESK_ENABLE_INFERENCE=0 SUPPORT_DESK_MODEL= OPENAI_API_KEY= docker compose --project-directory . -f ops/compose/compose.yaml --env-file /dev/null up --build
```

Compose starts PostgreSQL, applies the reviewed Alembic migration, starts the
non-root API on `127.0.0.1:8000`, waits for its liveness check, and then starts
Streamlit on `127.0.0.1:8501`. The database is not exposed to the host. Its named
volume persists across normal restarts. This command explicitly disables inference
and ignores local dotenv files. Previously saved drafts can still be reopened.
Compose resolves its settings through interpolation and passes each service its
configured environment variables.
Stop the services with:

```bash
docker compose --project-directory . -f ops/compose/compose.yaml --env-file /dev/null down
```

**Destructive:** adding `--volumes` to the stop command deletes the project's
named volumes.

**Networked, billable, data-sharing:** after agreeing a new run budget, the same
stack can load the ignored mode-`600` smoke settings explicitly:

```bash
docker compose --project-directory . -f ops/compose/compose.yaml --env-file .env.smoke up --build
```

Each new submission can incur model charges under the limits described above.
Successful drafts are saved automatically and can be reopened in **Saved drafts**.

### Local Phoenix tracing

**Optional, networked build:** start the same stack with the tracing profile.
This command leaves paid inference disabled.

```bash
SUPPORT_DESK_PHOENIX=compose SUPPORT_DESK_ENABLE_INFERENCE=0 SUPPORT_DESK_MODEL= OPENAI_API_KEY= docker compose --project-directory . -f ops/compose/compose.yaml --env-file /dev/null --profile tracing up --build
```

The Compose API sends OTLP over HTTP to `phoenix:6006/v1/traces`.

For an API running directly on the host, start just the Phoenix server. Docker
downloads the pinned image if needed:

```bash
docker compose --project-directory . -f ops/compose/compose.yaml --env-file /dev/null --profile tracing up -d phoenix
```

In the API terminal, set `SUPPORT_DESK_PHOENIX=host` when running the
[local API command](#run-the-local-api). The API sends traces to
`http://127.0.0.1:6006/v1/traces`. The Phoenix container provides the collector
and viewer.

Open Phoenix at `http://127.0.0.1:6006` and select **support-desk** after the
first question request. With inference disabled, a question records the API
outcome only. The deterministic agent tests exercise the full trace with
synthetic model responses.
A real agent run requires the separately budgeted inference settings above.

The trace records the question endpoint, the agent run, and the reference tool
call with timings, HTTP status, and bounded failure categories. Question and
draft text, tool arguments and results, operator and submission IDs, headers,
and raw exceptions are excluded. Export runs in the background with a bounded
queue. Collector downtime can drop spans while generation and saving continue.

Phoenix's local UI and collector rely on loopback access from the host and the
trusted Compose network. SQLite traces use the separate
`support-desk-phoenix` named volume with seven-day retention. Phoenix external
resources are disabled. Stop the stack and preserve both named volumes with:

```bash
docker compose --project-directory . -f ops/compose/compose.yaml --env-file /dev/null --profile tracing down
```

### Local operational metrics

**Optional, networked build:** start the Compose stack with the metrics profile.
This command explicitly disables paid inference. Compose reuses the cached
Prometheus and Grafana hardened images when their pinned digests are present.
Grafana 13.2 supplies the Prometheus data source through its default plugin
installation. A fresh data volume can require a download from Grafana's catalog.
[Grafana Prometheus data source](https://grafana.com/docs/grafana/latest/datasources/prometheus/#plugin-updates)

```bash
SUPPORT_DESK_METRICS=compose SUPPORT_DESK_ENABLE_INFERENCE=0 SUPPORT_DESK_MODEL= OPENAI_API_KEY= docker compose --project-directory . -f ops/compose/compose.yaml --env-file /dev/null --profile metrics up --build
```

Open [Support Desk Operations](http://127.0.0.1:3000/d/support-desk-operations) in
Grafana. It uses anonymous viewer access on loopback. Prometheus scrapes the API
on the trusted Compose network every five seconds. The scrape listener and
Prometheus have no published host ports. If the stack was already running,
Compose recreates the API with the metrics setting.

```bash
curl -sS http://127.0.0.1:8000/interactions
curl -sS http://127.0.0.1:8000/questions -H 'Content-Type: application/json' -d '{"question":"How many boards can a Free workspace have?"}'
```

With inference disabled, saved history returns HTTP 200 and generation returns
503. Allow two scrapes and repeat requests to see the latency panel. Counters
are per API process and reset on process replacement. Health probes are collected
and excluded from the dashboard's request panels. Metrics include route templates
and fixed outcomes. They exclude support content, raw paths, identifiers, headers,
and raw exceptions. Requests rejected before the app server dispatches to FastAPI
are outside these measurements.

The model panels count usage from validated runs that have usage for every
provider response. Failed, timed-out, and incomplete runs increment the unknown
counter. Saved draft reads and idempotent replays add no model usage. The cost
panel estimates observed token charges for `gpt-5.4-mini-2026-03-17` at the
published GPT-5.4 mini model-page rates used on 2026-12-03. Rates per million
tokens in USD are 0.75 uncached input, 0.075 cached input, and 4.50 output,
including reasoning tokens. Other configured models can report tokens and calls,
with no cost series. Use the provider's actual billing records for spending.
[OpenAI model pricing basis](https://developers.openai.com/api/docs/models/gpt-5.4-mini)

Prometheus stores history in the separate `support-desk-prometheus` named volume
with a seven-day retention target and a 256 MiB block retention limit, whichever
triggers first. Grafana stores its SQLite database and installed data source files
in the `support-desk-grafana` named volume. A scrape outage can leave gaps even
when the API keeps serving and recording counters. Stop the stack and preserve
the named volumes with:

```bash
docker compose --project-directory . -f ops/compose/compose.yaml --env-file /dev/null --profile metrics down
```

## Database management

Set `DATABASE_URL` to an explicitly chosen PostgreSQL database, then apply the
reviewed schema history:

```bash
uv run alembic upgrade head
```

If `DATABASE_URL` is set in the repository-root `.env`, load it explicitly with
`uv run --env-file .env alembic upgrade head`.

The application does not create tables at startup. Alembic migration `20261116_01`
creates interactions, generation attempts, and normalized evidence references.
Repository operations use separate transactions before and after model inference.

**Destructive:** `uv run alembic downgrade base` removes all application tables and
their data. Use it only against a disposable database. The integration suite requires
an explicit disposable `TEST_DATABASE_URL`; without it, those tests skip:

```bash
TEST_DATABASE_URL=postgresql+psycopg://... uv run pytest -v tests/integration
```

## Development checks

Run each check independently from the repository root:

```bash
timeout 30s uv run black --check src tests
uv run isort --check-only src tests
uv run ruff check src tests
uv run --group eval mypy src tests
uv run pytest -v
```

`timeout` requires GNU coreutils. If Black times out, record it as incomplete,
continue the other checks, and do not retry it. CI runs checks as separate jobs
with fail-fast disabled. Build the source distribution and wheel with `uv build`;
generated files go into the ignored `dist/` directory.

The mypy check installs the optional `eval` group to check the RAGAS adapter's
types. For editor hover and completion, run `uv sync --locked --group eval` and
select that project's Python interpreter.

Replay the versioned Boardlight evaluation fixtures locally with
`uv run --locked python -m support_desk.composition.evaluate`. The output includes
schema, citation, and reference-tool checks, plus a known grounding failure for
human review. See the [evaluation runbook](docs/learning/slice-1.8.md) for the
separately enabled, networked and billable RAGAS evaluation.

See the [Stage 1 plan](docs/plans/stage-01.md) for verification evidence and pending
checks.

## Documentation map

- [AGENTS.md](AGENTS.md): repository conventions and quality requirements.
- [DESIGN.md](DESIGN.md): intended behavior and architecture.
- [PLAN.md](PLAN.md): delivery stages and completion criteria.
- [Stage 1](docs/plans/stage-01.md): walking-skeleton slices.
- [Application platform](terraform/platform/README.md): review and safety boundary for
  the stopped Slice 1.3 AWS stack and delivery operations.
- [Boardlight](docs/product/boardlight/README.md): product evidence and example questions.
- [Decisions](docs/decisions/README.md): concise architectural decisions.
- [Learning record](docs/learning/README.md): measured experiments and lessons.

## License

Licensed under the [MIT License](LICENSE).
