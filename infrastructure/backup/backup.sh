#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-./backups}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$BACKUP_DIR"

if [ -z "${DATABASE_URL:-}" ]; then
  echo "DATABASE_URL is required (e.g. postgresql://user:pass@host:5432/dukapilot)"
  exit 1
fi

OUT_FILE="${BACKUP_DIR}/dukapilot_${TIMESTAMP}.sql.gz"
pg_dump "$DATABASE_URL" | gzip -9 > "$OUT_FILE"
sha256sum "$OUT_FILE" > "${OUT_FILE}.sha256"
echo "Backup created and checksummed: ${OUT_FILE}"
