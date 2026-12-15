# Backup and restore

ÆHub keeps its data in PostgreSQL (documents included, through pgvector).
Two layers protect it:

1. **The encrypted backup from SISTEMA** (Z5, ADR-060): `POST
   /api/system/backup` produces one encrypted file with every table, which
   `POST /api/system/backup/restore` puts back. The passphrase travels in
   the request only and is never stored: keep yours safe, a backup without
   its passphrase is a lock without a key.
2. **The automated backup on the host** (this page): a dump a day, copied
   off the machine, verified by a restore twice a year.

## The automated backup: `scripts/backup.sh`

One `pg_dump` gzipped a day, then two copies off the machine:

- **Google Drive**, through rclone's **crypt** (the dump is encrypted on the
  way up: Google stores ciphertext only);
- **the owner's PC**, over **Tailscale** (`rsync` to the PC's Tailscale
  address), so a copy exists on hardware you hold.

```bash
# once: rclone with a crypt remote over Google Drive
rclone config            # 1) gdrive:  a Google Drive remote
                         # 2) gdrive-crypt:  crypt over gdrive, folder aehub
export AEHUB_RCLONE_REMOTE="gdrive-crypt:aehub"
export AEHUB_BACKUP_PC_TARGET="user@100.x.y.z:/home/user/aehub-backups"

# one backup, now
bash scripts/backup.sh

# every night at 04:00 (crontab -e)
0 4 * * *  /usr/bin/env bash /path/to/aehub/scripts/backup.sh >> ~/.aehub/backup.log 2>&1
```

The configuration lives in the environment (the crontab, or an
`EnvironmentFile=` of a systemd timer), never in the repository. The local
dumps stay in `~/aehub-backups`, pruned to the last 30
(`AEHUB_BACKUP_KEEP`).

| Variable | Meaning | Default |
| --- | --- | --- |
| `POSTGRES_URL` | the database to dump | the containers' database |
| `AEHUB_BACKUP_DIR` | where the dumps stay locally | `~/aehub-backups` |
| `AEHUB_RCLONE_REMOTE` | the rclone crypt remote (empty: skip) | empty |
| `AEHUB_BACKUP_PC_TARGET` | `rsync` target over Tailscale (empty: skip) | empty |
| `AEHUB_BACKUP_KEEP` | how many dumps to keep | 30 |

## A backup is not a backup until it has been restored

Twice a year, run:

```bash
bash scripts/restore-check.sh
```

It takes the newest dump, rebuilds it into a **temporary** database (it
never touches the one ÆHub uses), counts the rows of the tables ÆHub needs
to sign in and to remember its settings, and drops the database again. It
prints `OK` or the table that came back wrong: keep the output of each run
(a line in a note is enough), because it is the proof the backups worked.

A cron can remind you instead of trusting memory:

```
0 9 1 */6 *  /usr/bin/env bash /path/to/aehub/scripts/restore-check.sh
```

## Restoring for real

1. Stop the backend (the containers: `docker compose stop backend`), leave
   PostgreSQL running.
2. Rebuild: `gunzip -c ~/aehub-backups/<dump>.sql.gz | psql "$POSTGRES_URL"`.
3. Start the backend again. The owner signs in with the access key; the
   sessions of before are dead, everything else comes back with the dump.
4. The encrypted SISTEMA backups are restored from SISTEMA itself (they
   replace every table after asking for the passphrase).
