# ADR-031: Alembic as the only source of the schema (D1)

## Status
**Accepted** (2026-11-24, roadmap milestone D1, before P1)

## Context
- **The schema came from `create_all`.** On every start `main.startup_db` created the `vector` extension and called `Base.metadata.create_all`. Alembic was configured, but with no revision, and it was not even among the dependencies.
- **`create_all` only creates the tables that are missing: it does not change those that exist.**
  - So every new field ended up in a separate table: `audit_chain`, `memory_chunks`, `monthly_spend`, `app_settings`, `imported_skills`.
  - The alternative was deleting memory, runs and audit.
- **The data volume survives rebuilds:** `./data/postgres` in Docker, the data folder in the desktop app. With the desktop app the user updates without knowing what is inside, so the schema update must be automatic and must not lose rows.

## Decision
1. **Alembic is the only source of the schema.** Every change to a model is a new revision in `backend/alembic/versions/`, generated with `alembic revision --autogenerate` and then reread by hand. No more separate tables to work around `create_all`.
2. **Revision `0001_baseline`:** today's 17 tables, generated with `--autogenerate` on an empty database. It also holds what `autogenerate` does not see:
   - the `vector` extension;
   - the GIN index `ix_memory_chunks_fts` on `to_tsvector('simple', content)`. In the models it is created by a DDL event, because the evals on SQLite have no `to_tsvector`. `env.py` leaves it out of the comparison (`MANAGED_BY_HAND` in `app/core/migrations.py`).
3. **On start, `alembic upgrade head`** (`app/core/migrations.upgrade_database`), on the API's connection. Docker, `make demo` and the desktop sidecar all go through `main.startup_db`; the desktop bundle now includes `alembic/` and `alembic.ini`.
4. **Databases created with `create_all`** (tables present, `alembic_version` missing):
   - they are recognised on start and a warning is logged;
   - the baseline creates **only the missing tables** and stamps the database, then the later revisions run.

   **Difference from the roadmap:** the roadmap proposed an `alembic stamp` of the baseline. A stamp alone would leave a database of an older version without tables: for example one from before F5, without `imported_skills`. So the baseline is idempotent: each table is created only if missing, and the index and the extension use `IF NOT EXISTS`. The result is a stamp plus the missing tables.

   This works because, up to D1, no column was ever added to an existing table: the tables of an old database already have the baseline's shape.
5. **The evals** (`app/evaluation/engine.py`, in-memory SQLite) keep `create_all`: theirs is a throwaway database.
6. **Commands.** `env.py` reads `POSTGRES_URL` like the API. From `backend/`:
   - `alembic upgrade head`;
   - `alembic revision --autogenerate -m "..."`;
   - `alembic check`.

## Consequences
- **Tests in CI** (`tests/database/test_migrations.py`), on a temporary database next to `AEHUB_TEST_POSTGRES_URL`. In CI an unreachable Postgres fails the tests instead of skipping them. The tests check that:
  - the schema created from scratch matches the models, that is `autogenerate` finds no differences;
  - a second start changes nothing;
  - a `create_all` database without `imported_skills` and with some rows is stamped and upgraded, losing no rows and with a working GIN index;
  - the revisions form a single line;
  - no backend file uses `create_all` except the evals.
- **A model changed without a revision fails CI.** Verified by adding a column as a test: the test reports `add_column`.
- **New dependency:** `alembic>=1.20.1`, in `requirements.txt` and `requirements-desktop.txt`.
- **Optional, not done in D1:** merging the tables born to work around `create_all`, for example `audit_chain` into `audit_logs`. It would need a revision that moves the rows and rebuilds the hash chain. The gain is small and the risk to the audit is not, so it stays an idea for later, to be decided with the user.
- **The baseline's downgrade** drops everything. It is only for tests and for a deliberate reset.
