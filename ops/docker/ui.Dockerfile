FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.12.7 /uv /usr/local/bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src ./src

RUN uv sync --locked --no-dev && useradd --uid 10001 --create-home app
USER app

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=3s --retries=3 --start-period=10s \
    CMD ["/app/.venv/bin/python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8501/_stcore/health', timeout=2)"]

CMD ["/app/.venv/bin/streamlit", "run", "/app/src/support_desk/composition/ui.py", \
     "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]
