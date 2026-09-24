#!/bin/sh
#
# Container entrypoint.
#
# Exists because startup needs more than one step on hosts that offer no shell
# and no pre-deploy hook, and passing a multi-command string through a platform's
# "docker command" field is a quoting minefield: the shell metacharacters have to
# survive YAML, then the platform's own parsing, then /bin/sh. Render, for one,
# forwards the surrounding quotes verbatim, so `sh -c "a && b"` arrives as a
# single word and fails with `not found` and status 127.
#
# A script in the image has none of those problems. The platform runs one plain
# command with no quoting, and what actually happens at startup is version
# controlled and reviewable instead of buried in a web form.
#
# Both steps are opt-in:
#
#   RUN_MIGRATIONS_ON_START=true   apply migrations before serving
#   SEED_ON_START=true             seed the catalogue, but only if it is empty
#
# Leave both unset when the platform can run a release step. Migrating from the
# start command is only safe while a single instance exists: with more than one,
# every replica races to migrate the same database. Use a pre-deploy or release
# command there instead.

set -e

if [ "${RUN_MIGRATIONS_ON_START}" = "true" ]; then
  echo "[start] applying database migrations"
  # Deliberately not guarded: the wrong schema means a broken app, and serving
  # anyway risks writing data that does not fit it. `set -e` ends startup here.
  alembic upgrade head
fi

if [ "${SEED_ON_START}" = "true" ]; then
  echo "[start] seeding catalogue if empty"
  # Guarded, unlike migrations. The usual failure is the seed refusing a weak
  # SEED_ADMIN_PASSWORD, and on a host with no shell an API that is up with an
  # empty catalogue can still be inspected over HTTP, while one that will not
  # boot can only be guessed at. The refusal message is already in this log.
  #
  # --only-if-empty matters: a plain seed re-applies every price and description
  # from app/seed.py, so on a host that restarts often it would quietly revert
  # the shop owner's edits and re-activate products they had hidden.
  python -m app.seed --only-if-empty || \
    echo "[start] seed did not run; see the message above. Continuing."
fi

# exec so uvicorn becomes PID 1 and receives SIGTERM directly. Without it the
# shell holds PID 1, swallows the signal, and the platform waits out its grace
# period before killing the container on every single deploy.
echo "[start] starting uvicorn on port ${PORT:-8000}"
exec uvicorn app.main:app \
  --host 0.0.0.0 \
  --port "${PORT:-8000}" \
  --workers "${WEB_CONCURRENCY:-2}" \
  --proxy-headers \
  --forwarded-allow-ips='*'
