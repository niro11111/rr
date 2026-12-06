#!/usr/bin/env bash
# Back up the INSTINCT NEXUS database (and uploaded files) with rotation.
#   DATABASE_URL=postgresql://user:pass@host:5432/nexus  BACKUP_DIR=/backups  scripts/backup.sh
# Optional: STORAGE_DIR (uploaded files to archive), BACKUP_KEEP_DAYS (default 14),
#           BACKUP_S3_URI=s3://bucket/path (copies off-site with the aws CLI when present).
set -euo pipefail

url="${DATABASE_URL:-${NEXUS_DATABASE_URL:-}}"
[ -n "$url" ] || { echo "DATABASE_URL is required" >&2; exit 2; }
url="${url/postgresql+psycopg:/postgresql:}"   # accept the app's SQLAlchemy URL as-is
dir="${BACKUP_DIR:-./backups}"
keep="${BACKUP_KEEP_DAYS:-14}"
ts="$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$dir"

tmp="$dir/.nexus-$ts.dump.partial"
pg_dump --format=custom --no-owner --no-privileges --dbname="$url" --file="$tmp"
pg_restore --list "$tmp" >/dev/null            # refuse to keep an unreadable dump
mv "$tmp" "$dir/nexus-$ts.dump"
echo "database → $dir/nexus-$ts.dump ($(du -h "$dir/nexus-$ts.dump" | cut -f1))"

if [ -n "${STORAGE_DIR:-}" ] && [ -d "$STORAGE_DIR" ]; then
  tar -czf "$dir/storage-$ts.tar.gz" -C "$STORAGE_DIR" .
  echo "files    → $dir/storage-$ts.tar.gz"
fi

find "$dir" -maxdepth 1 -type f \( -name 'nexus-*.dump' -o -name 'storage-*.tar.gz' \) -mtime +"$keep" -print -delete | sed 's/^/expired  ✕ /'

if [ -n "${BACKUP_S3_URI:-}" ]; then
  if command -v aws >/dev/null; then
    aws s3 cp "$dir/nexus-$ts.dump" "${BACKUP_S3_URI%/}/"
    [ -f "$dir/storage-$ts.tar.gz" ] && aws s3 cp "$dir/storage-$ts.tar.gz" "${BACKUP_S3_URI%/}/"
  else
    echo "BACKUP_S3_URI set but the aws CLI is not installed — off-site copy skipped" >&2
    exit 3
  fi
fi
