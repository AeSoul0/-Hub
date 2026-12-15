#!/usr/bin/env bash
# @file scripts/restore-check.sh
# @description A backup is not a backup until it has been restored: this
# script rebuilds a dump into a temporary database, checks that ÆHub's
# tables came back with rows in them, and drops the database again. It never
# touches the database ÆHub uses.
#
#   bash scripts/restore-check.sh                     # the newest dump of ~/aehub-backups
#   bash scripts/restore-check.sh aehub-db-20260601-040000.sql.gz
#   bash scripts/restore-check.sh /path/to/dump.sql.gz
#
# Run it at least every six months (a cron can remind you):
#   0 9 1 */6 *  /usr/bin/env bash /path/to/aehub/scripts/restore-check.sh
#
# Configuration, from the environment:
#   POSTGRES_URL            the server to rebuild into (default: the local one)
#   AEHUB_BACKUP_DIR        where the dumps stay (default ~/aehub-backups)
#
# The check says "OK" when: the dump unzips, psql restores it without an
# error, and the tables that must never be empty (the ones ÆHub needs to
# sign in and to route) hold rows. What it prints is the report to keep.
set -euo pipefail

BACKUP_DIR="${AEHUB_BACKUP_DIR:-$HOME/aehub-backups}"
POSTGRES_URL="${POSTGRES_URL:-postgresql://aehub_user:aehub_password@localhost:5432/aehub_db}"

# The newest dump, or the one named on the command line.
if [[ $# -ge 1 ]]; then
    FILE="$1"
else
    FILE="$(ls -1t "$BACKUP_DIR"/aehub-db-*.sql.gz 2>/dev/null | head -n 1 || true)"
fi
if [[ -z "${FILE:-}" || ! -f "$FILE" ]]; then
    echo "FAIL: no dump found in $BACKUP_DIR (pass one as the argument)." >&2
    exit 1
fi
echo "[$(date -Is)] checking $FILE"

# A database of the check, alone: it starts from the dump, and it is dropped
# at the end, whatever the check says.
CHECK_DB="aehub_restore_check_$(date +%Y%m%d%H%M%S)"
ADMIN_URL="${POSTGRES_URL%/*}"
psql "$ADMIN_URL/postgres" -v ON_ERROR_STOP=1 -q -c "CREATE DATABASE \"$CHECK_DB\";"
trap 'psql "$ADMIN_URL/postgres" -q -c "DROP DATABASE IF EXISTS \"$CHECK_DB\";"' EXIT

echo "[$(date -Is)] restoring into the temporary database $CHECK_DB"
gunzip -c "$FILE" | psql "$ADMIN_URL/$CHECK_DB" -v ON_ERROR_STOP=1 -q

# The tables that must never come back empty: without them ÆHub cannot sign
# its owner in or remember its settings (users, sessions, app_settings).
echo "[$(date -Is)] counting the rows of the tables that must not be empty"
FAILED=0
for TABLE in users sessions app_settings; do
    COUNT="$(psql "$ADMIN_URL/$CHECK_DB" -tA -c "SELECT count(*) FROM $TABLE;" 2>/dev/null || echo missing)"
    if [[ "$COUNT" == "missing" ]]; then
        echo "  $TABLE: MISSING TABLE"
        FAILED=1
    elif [[ "$COUNT" -eq 0 ]]; then
        echo "  $TABLE: EMPTY ($COUNT rows)"
        FAILED=1
    else
        echo "  $TABLE: OK ($COUNT rows)"
    fi
done

TABLES="$(psql "$ADMIN_URL/$CHECK_DB" -tA -c \
    "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public';")"
echo "[$(date -Is)] the dump rebuilt $TABLES tables"

if [[ "$FAILED" -ne 0 ]]; then
    echo "FAIL: the restore came back, but something it needs is missing. Keep this report." >&2
    exit 1
fi
echo "OK: $FILE restores (see docs/backup.md to keep the report)."
