#!/usr/bin/env bash
set -euo pipefail

BACKUP_FILE="${1:-}"
TEST_DB_URL="${TEST_RESTORE_DATABASE_URL:-}"

if [ -z "$BACKUP_FILE" ] || [ -z "$TEST_DB_URL" ]; then
  echo "Usage: TEST_RESTORE_DATABASE_URL=postgresql://... $0 <backup.sql.gz>"
  exit 1
fi

sha256sum -c "${BACKUP_FILE}.sha256"
gunzip -c "$BACKUP_FILE" | psql "$TEST_DB_URL" -v ON_ERROR_STOP=1 >/dev/null
psql "$TEST_DB_URL" -c "SELECT COUNT(*) AS businesses FROM businesses; SELECT COUNT(*) AS journal_entries FROM journal_entries;"
echo "Backup restore verification PASSED."
