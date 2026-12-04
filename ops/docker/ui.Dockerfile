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

FROM python:3.12-slim AS runtime

WORKDIR /app
RUN useradd --uid 10001 --create-home app
COPY --from=builder /app/.venv ./.venv
COPY LICENSE ./
COPY src/support_desk/composition/ui.py ./src/support_desk/composition/ui.py

USER app

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=3s --retries=3 --start-period=10s \
    CMD ["/app/.venv/bin/python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8501/_stcore/health', timeout=2)"]

CMD ["/app/.venv/bin/streamlit", "run", "/app/src/support_desk/composition/ui.py", \
     "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]
