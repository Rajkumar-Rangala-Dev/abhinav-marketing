#!/usr/bin/env bash
#
# Nightly Postgres backup for Abhinav Marketing.
#
# Writes a compressed custom-format dump, prunes old ones, and verifies the
# result is actually restorable rather than assuming a zero exit code means
# success. A backup that has never been checked is not a backup.
#
# Install (as the user that owns the deployment):
#
#   chmod +x ops/backup.sh
#   crontab -e
#   # 02:30 IST daily. Cron runs with a bare PATH, so use absolute paths.
#   30 2 * * * /home/ubuntu/abhinav-marketing/ops/backup.sh >> /home/ubuntu/backups/backup.log 2>&1
#
# Restoring is ops/restore.sh. Please run it at least once, against a throwaway
# database, before you need it for real.

set -euo pipefail

# Resolve paths relative to the repository, not to wherever cron happened to be.
readonly REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
readonly COMPOSE_FILE="${REPO_DIR}/docker-compose.prod.yml"
readonly ENV_FILE="${REPO_DIR}/.env"

# Override with BACKUP_DIR=... to put backups on an attached disk or a mount.
BACKUP_DIR="${BACKUP_DIR:-${HOME}/backups}"

# Two weeks of dailies. On a store this size each dump is a few megabytes, so
# the limit is tidiness rather than disk.
RETENTION_DAYS="${RETENTION_DAYS:-14}"

log() {
  printf '%s  %s\n' "$(date '+%Y-%m-%d %H:%M:%S %z')" "$*"
}

die() {
  log "ERROR: $*"
  exit 1
}

[[ -f "${ENV_FILE}" ]] || die "no .env at ${ENV_FILE}"

# Read one value out of .env.
#
# Deliberately not `source .env`. That file is docker compose's format, not
# shell: `STORE_NAME=Abhinav Marketing` is perfectly valid there and sourcing it
# makes bash try to run `Marketing` as a command. Worse, sourcing executes
# whatever it finds, so a password containing $( ) or a backtick would run as
# code.
#
# Last assignment wins, which is how compose reads it too. Surrounding quotes
# and a trailing CR from a Windows edit are both stripped.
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

mkdir -p "${BACKUP_DIR}"

readonly STAMP="$(date '+%Y%m%d-%H%M%S')"
readonly TARGET="${BACKUP_DIR}/abhinav-${STAMP}.dump"

log "backing up ${POSTGRES_DB} to ${TARGET}"

# --format=custom is compressed and is what pg_restore wants. -T on exec
# because cron has no TTY and docker would otherwise refuse.
#
# Write to a .partial name first: a dump interrupted halfway through must not
# be left looking like a finished one, or retention will eventually delete the
# good dumps and keep the truncated one.
if ! docker compose -f "${COMPOSE_FILE}" --env-file "${ENV_FILE}" exec -T db \
  pg_dump -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" --format=custom \
  > "${TARGET}.partial"; then
  rm -f "${TARGET}.partial"
  die "pg_dump failed"
fi

# An empty or truncated dump exits zero often enough to be worth checking.
# `pg_restore --list` parses the archive header and table of contents without
# touching a database, which is the cheapest real proof the file is intact.
#
# The dump is written to a real file inside the container first. Custom-format
# archives are read by seeking, and feeding one to pg_restore on a pipe fails
# for reasons that have nothing to do with the dump being bad — which would
# make this check throw away good backups.
if ! docker compose -f "${COMPOSE_FILE}" --env-file "${ENV_FILE}" exec -T db \
  sh -c 'cat > /tmp/verify.dump && pg_restore --list /tmp/verify.dump > /dev/null; status=$?; rm -f /tmp/verify.dump; exit $status' \
  < "${TARGET}.partial"; then
  rm -f "${TARGET}.partial"
  die "dump failed verification; not keeping it"
fi

mv "${TARGET}.partial" "${TARGET}"

readonly SIZE="$(du -h "${TARGET}" | cut -f1)"
log "wrote ${TARGET} (${SIZE}), verified"

# Prune. -mtime +N is "older than N days".
readonly PRUNED="$(find "${BACKUP_DIR}" -maxdepth 1 -name 'abhinav-*.dump' \
  -type f -mtime "+${RETENTION_DAYS}" -print -delete | wc -l | tr -d ' ')"
if [[ "${PRUNED}" != "0" ]]; then
  log "pruned ${PRUNED} dump(s) older than ${RETENTION_DAYS} days"
fi

# Clean up any partials left by a previous crash.
find "${BACKUP_DIR}" -maxdepth 1 -name 'abhinav-*.dump.partial' -type f \
  -mtime +1 -delete 2>/dev/null || true

readonly KEPT="$(find "${BACKUP_DIR}" -maxdepth 1 -name 'abhinav-*.dump' -type f | wc -l | tr -d ' ')"
log "done; ${KEPT} dump(s) on disk"

# These dumps are on the same machine as the database. A backup that shares a
# disk with the thing it is backing up survives an accidental DROP TABLE but
# not a lost instance. Copy them off the box as well:
#
#   aws s3 sync "${BACKUP_DIR}" s3://your-bucket/abhinav/ --storage-class STANDARD_IA
#
# See docs/DEPLOY-LIGHTSAIL.md.
