# Slice 1.8 pre-smoke refactor

Move Compose first, split the local images second, add build caching third, then
wire in `.env` loading. This gives each change its own verification point and
lets us measure cache reuse before the settings dependency changes `uv.lock`.

## Implementation order

1. **Move Compose and preserve local data.** Move the service definitions to
   `ops/compose/compose.yaml`. Use
   `docker compose --project-directory . -f ops/compose/compose.yaml` as the
   documented invocation from the repository root. Preserve the existing Compose
   project identity, named volumes, metrics mounts, profiles, and loopback
   bindings. Keep the root `.dockerignore` because the repository root is the
   build context.
2. **Separate the local image definitions.** Create `ops/docker/api.Dockerfile`
   and `ops/docker/ui.Dockerfile`. Compose uses the API image for both FastAPI and
   the Alembic job. The UI image owns the Streamlit command and health check.
   Point the AWS workflow at the API Dockerfile and preserve the executable paths
   and runtime files ECS uses for all three containers, including the Alembic
   migrations, Cognito launcher, and RDS CA bundle. Keep the current Python
   dependency set shared for this slice.
3. **Cache dependency installation.** Give both Dockerfiles a builder stage and a
   slim, non-root runtime stage. Install locked third-party dependencies from
   `pyproject.toml` and `uv.lock` with
   `uv sync --locked --no-dev --no-install-project`, then copy the sources and
   install the project non-editably. Use the same BuildKit `uv` cache mount and
   `UV_LINK_MODE=copy` in both builds. A source-only rebuild on the same warm
   builder should reuse the dependency layer. A changed lockfile should rerun
   installation and reuse available downloads.
   [uv Docker guide](https://docs.astral.sh/uv/guides/integration/docker/) ·
   [Docker cache guide](https://docs.docker.com/build/cache/optimize/)
4. **Load `.env` at API and UI startup.** Add `pydantic-settings` as a direct runtime
   dependency with `uv add` and commit the regenerated lockfile. Configure
   `SettingsConfigDict(env_file=".env")` for the documented repo-root Python
   launches. The relative path resolves from the working directory, and exported
   terminal variables take precedence. Keep existing variable names, defaults,
   validation, and intentional empty overrides. Add a credential-free
   `.env.example` with inference disabled. Compose uses its own interpolation
   and passes each service the settings it needs. Host Alembic commands can opt
   in with `uv run --env-file .env`. Paid smoke and evaluation continue to load
   `.env.smoke` explicitly.
   [Pydantic Settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/#dotenv-env-support) ·
   [Compose interpolation](https://docs.docker.com/compose/how-tos/environment-variables/variable-interpolation/)

## AWS release contract

The AWS workflow build path is the only expected cloud delivery change. ECS
continues to run API, UI, and migrations from one immutable digest, using the
existing commands, runtime secrets, and health checks. The workflow continues to
roll back by digest. The dedicated UI image serves local Compose. This plan
requires zero Terraform changes.

## Verification and release gate

- Validate Compose with both optional profiles. Use a disposable project to
  verify PostgreSQL migration, API and UI health, and the inference-disabled
  response. Confirm the standard project still resolves to its existing named
  volumes.
- Check BuildKit output for a warm rebuild and a source-only rebuild. Verify the
  dependency step reports `CACHED`, both images run as non-root, and the AWS
  `linux/amd64` image contains all three ECS entry points.
- Use synthetic settings fixtures to verify startup without a file, `.env`
  loading, shell precedence including empty overrides, and inference enablement
  validation. Run the existing checks with the 30-second Black cap,
  disposable PostgreSQL integration tests, and relative-link checks for updated
  docs.
- Record verification in the [Stage 1 plan](stage-01.md). Then agree on a fresh
  USD ceiling and follow the existing opt-in procedure. Slice 1.8 remains open
  until the paid baseline and human review evidence are recorded.
  [Slice 1.8 evaluation runbook](../learning/slice-1.8.md)
