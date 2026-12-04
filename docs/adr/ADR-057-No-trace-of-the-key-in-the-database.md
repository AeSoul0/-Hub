# ADR-057: No trace of the key in the database (Z5)

## Status
**Accepted** (2026-12-02; Roadmap 3, item Z5, entry «Independent review: a full security review of the code…»; first finding of the review).

## Context
- On the first login `open_admin_session` created the `admin` user with `hashed_password` equal to the SHA-256 of `AEHUB_SECRET_KEY`, unsalted.
- No part of the code read it back: the login compares the key itself, in constant time.
- So a copy of the database (a dump, a backup, a Z5 entry) was enough to try keys offline, without the limit on wrong keys (ADR-055).
- Also, after a rotation, the old key's hash stayed in the database.
- The key has no minimum length. A key chosen by hand can be short and the rotation from SYSTEM exists only in desktop mode.

## Decision
1. **No hash of the key in the database:** the new user has `hashed_password = "!"`, which no key matches. The column stays because it is required.
2. **Migration `0003` deletes the hashes already stored,** writing `"!"` in every row of `users`.
3. **A warning on start** if the key is shorter than 16 characters. A short key is not refused, so no installation stops on update; meanwhile the wrong-key limit applies. A rotated key has 43 characters.

## Consequences
- `tests/agent_engine/test_key_storage.py` checks that after the login the database holds no hash of the key, and the short-key rule.
- `tests/database/test_migrations.py` (in CI, with Postgres) brings the database up to revision `0003`.
