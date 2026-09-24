#!/usr/bin/env bash
#
# Restore an Abhinav Marketing database dump.
#
#   ops/restore.sh ~/backups/abhinav-20260101-023000.dump
#
# This overwrites the current database. It asks first, and it stops the API and
# web containers before touching anything: restoring underneath a running app
# leaves it holding rows that no longer exist.
#
# Practise this on a copy before you need it. A restore procedure that has only
# ever been read is an untested one:
#
#   ops/restore.sh --dry-run <dump>     # verify the archive, change nothing
#
# To rehearse for real, point a throwaway stack at a different database name by
# copying .env, changing POSTGRES_DB, and bringing that up separately.

set -euo pipefail

readonly REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
readonly COMPOSE_FILE="${REPO_DIR}/docker-compose.prod.yml"
readonly ENV_FILE="${REPO_DIR}/.env"

DRY_RUN=false
DUMP=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) DRY_RUN=true; shift ;;
    -h|--help) sed -n '2,20p' "${BASH_SOURCE[0]}"; exit 0 ;;
    -*) echo "unknown option: $1" >&2; exit 2 ;;
    *) DUMP="$1"; shift ;;
  esac
done

log() { printf '%s  %s\n' "$(date '+%H:%M:%S')" "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

compose() {
  docker compose -f "${COMPOSE_FILE}" --env-file "${ENV_FILE}" "$@"
}

[[ -n "${DUMP}" ]] || die "usage: $0 [--dry-run] <dump-file>"
[[ -f "${DUMP}" ]] || die "no such file: ${DUMP}"
[[ -f "${ENV_FILE}" ]] || die "no .env at ${ENV_FILE}"

# Read one value out of .env. Not `source`: that file is docker compose's
# format, not shell — `STORE_NAME=Abhinav Marketing` is valid there and would
# make bash try to run `Marketing`. Sourcing also executes any $( ) or backtick
# that happens to be inside a password.
env_value() {
  local key="$1"
  sed -n "s/^[[:space:]]*${key}=//p" "${ENV_FILE}" \
    | tail -n 1 \
    | tr -d '\r' \
    | sed -e 's/[[:space:]]*$//' -e 's/^"\(.*\)"$/\1/' -e "s/^'\(.*\)'\$/\1/"
}

POSTGRES_USER="$(env_value POSTGRES_USER)"
POSTGRES_DB="$(env_value POSTGRES_DB)"

[[ -n "${POSTGRES_USER}" ]] || die "POSTGRES_USER missing from ${ENV_FILE}"
[[ -n "${POSTGRES_DB}" ]] || die "POSTGRES_DB missing from ${ENV_FILE}"

log "checking the archive is intact"
compose exec -T db \
  sh -c 'cat > /tmp/restore.dump && pg_restore --list /tmp/restore.dump > /dev/null' \
  < "${DUMP}" \
  || die "archive is unreadable; do not trust this file"

# Every `exec -T` from here on gets </dev/null.
#
# `docker compose exec -T` attaches this script's stdin to the container. An exec
# that does not consume a file will therefore eat whatever is queued on stdin —
# including the confirmation typed below, which made the restore cancel itself
# without explanation when input arrived on a pipe.
readonly TABLES="$(compose exec -T db \
  sh -c 'pg_restore --list /tmp/restore.dump | grep -c "TABLE DATA" || true' \
  < /dev/null | tr -d '\r')"
log "archive is valid; contains ${TABLES} table(s) of data"

if [[ "${DRY_RUN}" == "true" ]]; then
  compose exec -T db rm -f /tmp/restore.dump < /dev/null
  log "dry run: nothing was changed"
  exit 0
fi

cat <<WARNING

  About to replace the contents of database "${POSTGRES_DB}".

  Every order, customer and product currently in it will be gone, replaced by
  whatever is in:

    ${DUMP}

WARNING

read -r -p 'Type RESTORE to continue: ' reply
[[ "${reply}" == "RESTORE" ]] || { log "cancelled"; exit 1; }

# Stop the writers. The database stays up: it is the thing being restored into.
log "stopping api and web"
compose stop api web

# --clean drops objects before recreating them; --if-exists stops it erroring on
# a database that is already empty. Both are needed for this to work on a fresh
# instance and on an existing one.
log "restoring"
if compose exec -T db pg_restore \
  --username "${POSTGRES_USER}" \
  --dbname "${POSTGRES_DB}" \
  --clean --if-exists --no-owner --no-privileges \
  /tmp/restore.dump < /dev/null; then
  log "restore finished"
else
  # pg_restore exits non-zero for harmless noise too, such as dropping an object
  # that was never there. Say so rather than implying total failure.
  log "pg_restore reported errors. Some are routine (dropping objects that did"
  log "not exist). Check the output above, then verify the data below."
fi

compose exec -T db rm -f /tmp/restore.dump < /dev/null

# Schema may predate the current code. Migrations are idempotent, so this is
# safe whether the dump was current or a month old.
log "applying any migrations the dump predates"
compose run --rm migrate

# `up -d` rather than `start`: start fails outright if a container does not
# exist yet, which is exactly the situation when restoring onto a fresh box.
log "starting api and web"
compose up -d api web

cat <<'NEXT'

Restore complete. Confirm before telling anyone it worked:

  1. Sign in to /admin and check the order list looks right.
  2. Open the most recent order and check its totals.
  3. Place a test order end to end, then delete it.

NEXT
