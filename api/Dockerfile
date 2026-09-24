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

# chmod while still root. The mode is already 755 in git, but a build context
# from a filesystem that does not carry the bit (a Windows checkout, a zip)
# would otherwise produce an image that fails with "permission denied" only at
# run time.
COPY --chown=appuser:appuser start.sh ./
RUN chmod +x /app/start.sh

USER appuser

EXPOSE 8000

# /health does not touch the database, so it reports process liveness. Use
# /ready in your platform's readiness probe to include the database.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl --fail --silent http://127.0.0.1:8000/health || exit 1

# Migrations do NOT run by default: on a platform that scales past one instance,
# every replica would race to migrate the same database. Run `alembic upgrade
# head` as a release or pre-deploy step instead — see docs/DEPLOYMENT.md.
#
# Where no such step exists and only one instance runs, set
# RUN_MIGRATIONS_ON_START=true and SEED_ON_START=true instead of overriding this
# command. start.sh documents both.
#
# $PORT is honoured because Render, Railway and Fly all inject it.
CMD ["/app/start.sh"]
