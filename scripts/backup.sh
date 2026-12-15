#!/usr/bin/env bash
# @file scripts/backup.sh
# @description The host-level backup of ÆHub's database (ADR-060's Z5 is the
# encrypted backup from SISTEMA; this script automates it on the machine that
# runs the containers): one pg_dump gzipped a day, copied to Google Drive
# through rclone's crypt, and a copy sent to the owner's PC over Tailscale.
#
#   bash scripts/backup.sh              # one backup, now
#   AEHUB_BACKUP_KEEP=30 bash scripts/backup.sh
#
# Configuration, from the environment (never from a file in the repository):
#   POSTGRES_URL            the database to dump (default: the containers')
#   AEHUB_BACKUP_DIR        where the dumps stay locally (default ~/aehub-backups)
#   AEHUB_RCLONE_REMOTE     the rclone crypt remote, e.g. gdrive-crypt:aehub
#                           (empty: the Drive copy is skipped)
#   AEHUB_BACKUP_PC_TARGET  the copy to the PC, e.g.
#                           user@100.x.y.z:/home/user/aehub-backups over
#                           Tailscale (empty: the PC copy is skipped)
#   AEHUB_BACKUP_KEEP       how many dumps to keep (default 30)
#
# Cron, every night at 04:00:
#   0 4 * * *  /usr/bin/env bash /path/to/aehub/scripts/backup.sh >> ~/.aehub/backup.log 2>&1
#
# A backup is not a backup until it has been restored: run
# scripts/restore-check.sh at least every six months (docs/backup.md).
set -euo pipefail

STAMP="$(date +%Y%m%d-%H%M%S)"
BACKUP_DIR="${AEHUB_BACKUP_DIR:-$HOME/aehub-backups}"
KEEP="${AEHUB_BACKUP_KEEP:-30}"
REMOTE="${AEHUB_RCLONE_REMOTE:-}"
PC_TARGET="${AEHUB_BACKUP_PC_TARGET:-}"
POSTGRES_URL="${POSTGRES_URL:-postgresql://aehub_user:aehub_password@localhost:5432/aehub_db}"

mkdir -p "$BACKUP_DIR"
FILE="$BACKUP_DIR/aehub-db-$STAMP.sql.gz"

echo "[$(date -Is)] dumping the database"
# A plain dump of the data: the restore check (and a real restore) rebuilds
# it into an empty database, so nothing here depends on ÆHub running.
pg_dump --no-owner --no-privileges "$POSTGRES_URL" | gzip -9 > "$FILE"
echo "[$(date -Is)] wrote $FILE ($(du -h "$FILE" | cut -f1))"

if [[ -n "$REMOTE" ]]; then
    echo "[$(date -Is)] copying to $REMOTE (rclone crypt)"
    rclone copy "$FILE" "$REMOTE/" --transfers 1
else
    echo "[$(date -Is)] no AEHUB_RCLONE_REMOTE: the Drive copy is skipped"
fi

if [[ -n "$PC_TARGET" ]]; then
    echo "[$(date -Is)] copying to $PC_TARGET (Tailscale)"
    rsync -a --partial "$FILE" "$PC_TARGET/"
else
    echo "[$(date -Is)] no AEHUB_BACKUP_PC_TARGET: the PC copy is skipped"
fi

echo "[$(date -Is)] pruning to the last $KEEP dumps"
ls -1t "$BACKUP_DIR"/aehub-db-*.sql.gz 2>/dev/null | tail -n +"$((KEEP + 1))" | while IFS= read -r old; do
    rm -f "$old"
    echo "[$(date -Is)] removed $old"
done

echo "[$(date -Is)] done. Next: run scripts/restore-check.sh every six months."
