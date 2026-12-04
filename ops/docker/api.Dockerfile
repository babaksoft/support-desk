# syntax=docker/dockerfile:1
FROM python:3.12-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.12.7 /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=0

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,id=support-desk-uv,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-project

COPY README.md LICENSE ./
COPY src ./src
RUN --mount=type=cache,id=support-desk-uv,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-editable

# ECS uses this image for the API, Alembic, and the Cognito UI launcher.
FROM python:3.12-slim AS runtime

WORKDIR /app
RUN useradd --uid 10001 --create-home app
COPY --from=builder /app/.venv ./.venv
COPY LICENSE alembic.ini ./
COPY alembic ./alembic
COPY terraform/platform/rds-us-east-1.pem ./rds-us-east-1.pem
COPY src/support_desk/composition/ui.py ./src/support_desk/composition/ui.py

USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s CMD ["/app/.venv/bin/python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/health/live', timeout=2)"]

CMD ["/app/.venv/bin/uvicorn", "support_desk.composition.api:build_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--limit-concurrency", "8", "--timeout-keep-alive", "5", "--no-access-log"]
