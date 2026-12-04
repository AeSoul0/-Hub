# ADR-060: Encrypted database backup and restore (Z5)

## Status
**Accepted** (2026-12-02; Roadmap 3, item Z5, entry «Encrypted database backup and restore, with a restore test in CI»; the user: «as intuitive as possible, but very secure»).

## Context
- Everything ÆHub knows (memory, conversations, runs, settings, indexed documents, audit) is in the database. There was no way to save it or bring it back from the interface.

## Decision
1. **From the interface, in SYSTEM → BACKUP:**
   - «Download the backup» asks for a passphrase, twice, of at least 12 characters. The browser downloads `aehub-backup-YYYY-MM-DD.aehub`;
   - «Restore a backup» asks for the file, the passphrase and the box «I understand: the current data is replaced».
   No commands, Docker or folders to choose are needed.
2. **The file** (`app/system/backup.py`) is made like this:
   - a magic line, then a clear-text JSON header (date, schema revision, rows per table, scrypt parameters, nonce), then the encrypted content;
   - the key comes from the passphrase with **scrypt** (N=2^17, r=8, p=1, random 16-byte salt): each attempt costs about 128 MB and a third of a second, so guessing passphrases is very slow;
   - **AES-256-GCM** with a random nonce; the magic line and the header are associated data. A byte changed anywhere, header included, or a wrong passphrase, and the whole file is refused: never a half restore;
   - inside, the rows of every table except the sessions, as compressed JSON. The vault's keys (ADR-059) stay encrypted with `AEHUB_VAULT_KEY` there too.
3. **The restore:**
   - only from a backup of the **same schema revision**, otherwise it is refused before touching anything;
   - replaces every table in **one transaction**: if something goes wrong, nothing changes;
   - closes every session, your own included: you sign in again with the access key;
   - writes to the audit who made the backup and who the restore.
4. The passphrase travels only in the request body, on the local network (loopback), and is never stored or logged. Only the owner can back up and restore.

## Consequences
- **Restore test in CI** (`tests/database/test_backup_restore.py`, on PostgreSQL with pgvector): a database filled with rows of every column type (text, dates, enums, binary, embeddings) is saved and restored into a new database. Every row comes back equal and the sessions do not.
- `tests/agent_engine/test_backup.py` checks:
  - that without the passphrase the file shows nothing;
  - that a tampered file or a wrong passphrase is refused;
  - that a different revision and a wrong passphrase change nothing;
  - the full round trip and the routes (owner only, the confirmation, the cookie removed).
- `frontend/tests/backup.test.tsx` checks the form: a long, repeated passphrase, the confirmation, errors told to the user.
- The fixture of throwaway PostgreSQL databases moves to `tests/database/conftest.py`, for the migration tests and for this one.
- **Limit:** a backup restored on another PC brings the vault's keys, but encrypted with the `AEHUB_VAULT_KEY` of the original PC. There they cannot be read, the backend says so in the log and starts with the launcher's keys: they are entered again from the Control Plane.
