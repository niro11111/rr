#!/usr/bin/env bash
# Restore a backup made by backup.sh. Stop the api and worker first.
#   DATABASE_URL=postgresql://user:pass@host:5432/nexus scripts/restore.sh backups/nexus-20261206T020000Z.dump [backups/storage-….tar.gz]
set -euo pipefail
dump="${1:?usage: restore.sh <nexus-*.dump> [storage-*.tar.gz]}"
url="${DATABASE_URL:-${NEXUS_DATABASE_URL:-}}"
[ -n "$url" ] || { echo "DATABASE_URL is required" >&2; exit 2; }
url="${url/postgresql+psycopg:/postgresql:}"
pg_restore --list "$dump" >/dev/null
if [ "${RESTORE_CONFIRM:-}" != "yes" ]; then
  read -r -p "This REPLACES all data in the target database. Type 'yes' to continue: " ans
  [ "$ans" = "yes" ] || { echo "aborted"; exit 1; }
fi
pg_restore --clean --if-exists --no-owner --no-privileges --single-transaction --dbname="$url" "$dump"
echo "database restored from $dump"
if [ -n "${2:-}" ]; then
  [ -n "${STORAGE_DIR:-}" ] || { echo "set STORAGE_DIR to restore files" >&2; exit 2; }
  mkdir -p "$STORAGE_DIR" && tar -xzf "$2" -C "$STORAGE_DIR"
  echo "files restored into $STORAGE_DIR"
fi
