# ---------------------------------------------------------------------------
# Abhinav Marketing API - production image
#
# Two stages so the wheel-building toolchain never ships to production. The
# runtime stage carries only the interpreter, the installed packages and the
# application, and runs as a non-root user.
# ---------------------------------------------------------------------------

# --- Stage 1: build the dependency set -------------------------------------
FROM python:3.12-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

# psycopg is installed as the binary wheel, so no libpq build step is needed.
# Copy only the metadata first: this layer is then cached until dependencies
# actually change, rather than on every source edit.
COPY pyproject.toml ./
COPY app/__init__.py app/__init__.py

RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade pip setuptools wheel \
    && /opt/venv/bin/pip install .

# --- Stage 2: the runtime image --------------------------------------------
FROM python:3.12-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH"

# curl is used by the container healthcheck below.
RUN apt-get update \
    && apt-get install --no-install-recommends -y curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 appuser

COPY --from=builder /opt/venv /opt/venv

WORKDIR /app
COPY --chown=appuser:appuser alembic.ini ./
COPY --chown=appuser:appuser alembic ./alembic
COPY --chown=appuser:appuser app ./app

USER appuser

EXPOSE 8000

# /health does not touch the database, so it reports process liveness. Use
# /ready in your platform's readiness probe to include the database.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl --fail --silent http://127.0.0.1:8000/health || exit 1

# Migrations are deliberately NOT run here: on a platform that scales to more
# than one instance, every replica would race to migrate. Run
# `alembic upgrade head` as a release/pre-deploy step instead. See
# docs/DEPLOYMENT.md.
#
# $PORT is honoured because Render, Railway and Fly all inject it.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers ${WEB_CONCURRENCY:-2} --proxy-headers --forwarded-allow-ips='*'"]
