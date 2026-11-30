# Backend image: API, ingestion worker, migrations and demo seeding (one image, four commands).
# Python dependencies come from uv.lock (CPU-only PyTorch for the claim-label verifier). Model
# weights and the demo corpus are downloaded at run time into volumes, never baked into git.
FROM ghcr.io/astral-sh/uv:0.11.29@sha256:eb2843a1e56fd9e30c7276ce1a52cba86e64c7b385f5e3279a0e08e02dd058fc AS uv

FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_HTTP_TIMEOUT=180 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    GROUNDCHECK_MODELS_DIR=/models \
    GROUNDCHECK_DEMO_DIR=/demo
WORKDIR /app
COPY pyproject.toml uv.lock ./
# The cache mount keeps downloaded wheels between builds, so a failed download is cheap to retry.
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project --extra verifiers \
    && rm /usr/local/bin/uv
COPY alembic.ini ./
COPY alembic ./alembic
COPY src ./src
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin groundcheck \
    && mkdir -p /models /demo && chown groundcheck /models /demo
USER 10001
EXPOSE 8000
CMD ["uvicorn", "groundcheck.api.app:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
