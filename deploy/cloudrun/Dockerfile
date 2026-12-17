# syntax=docker/dockerfile:1.7
# Multi-stage image for the read-only Attest evidence pack demo.
# No secrets are baked in: configuration comes from Cloud Run env vars and Secret Manager.

FROM ghcr.io/astral-sh/uv:0.13.5 AS uv

FROM python:3.12-slim-bookworm AS builder
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /app
COPY --from=uv /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
COPY rules ./rules
COPY scenarios/demo-bank-cv-screening ./scenarios/demo-bank-cv-screening
RUN uv sync --frozen --no-dev --no-editable \
    && ./.venv/bin/attest evaluate \
        --scenario scenarios/demo-bank-cv-screening \
        --rules rules \
        --out /app/data/demo \
    && ./.venv/bin/attest verify-ledger --ledger /app/data/ledger.jsonl

FROM python:3.12-slim-bookworm AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:${PATH}" \
    PORT=8080 \
    ATTEST_SCENARIO=/app/scenarios/demo-bank-cv-screening \
    ATTEST_RULES=/app/rules \
    ATTEST_LEDGER=/app/data/ledger.jsonl
RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --home-dir /app --shell /usr/sbin/nologin app
WORKDIR /app
COPY --from=builder --chown=root:root /app/.venv /app/.venv
COPY --from=builder --chown=root:root /app/data /app/data
COPY --from=builder --chown=root:root /app/scenarios /app/scenarios
COPY --from=builder --chown=root:root /app/rules /app/rules
USER 10001:10001
EXPOSE 8080
CMD ["sh", "-c", "exec uvicorn attest.web:app --host 0.0.0.0 --port ${PORT:-8080}"]
