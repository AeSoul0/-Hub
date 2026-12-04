# ADR-063: Docker Compose with separate networks, Redis with a password, non-root backend (Z5)

## Status
**Accepted** (2026-12-02; Roadmap 3, item Z5, entry «Independent review»). These are the external audit's P2 items, checked against the code: there was a single network for every service, Redis had no password and the backend ran as root.

## Decision
1. **Three networks:**
   - `aehub-network`: frontend and backend, with the way out to the Internet the backend needs for the providers;
   - `aehub-data`, `internal: true`: backend, Postgres and Redis, with no way out. The frontend reaches neither the database nor Redis;
   - `aehub-sandbox` (ADR-062): backend and the sandbox service.
   Postgres and Redis publish no ports on the host.
2. **Redis with a password:**
   - `redis-server --requirepass` with `REDIS_PASSWORD`;
   - the backend sends it in the URL (`redis://:<password>@redis:6379/0`);
   - the launcher creates the password in `.env` (`setup`, `up`, `make demo`; existing installations get it at their next `up`);
   - without a password Compose stops with a clear message, as already happens for Postgres.
3. **A non-root backend:**
   - the API runs as `aehub` (uid 1000);
   - the code stays root's and read-only for it;
   - it writes only to the working folder, the voice models, `/app/state` (the flight recorder, `AEHUB_FLIGHT_RECORDER_PATH`) and its home (model caches).

## Consequences
- `tests/security/test_compose_hardening.py` checks the networks, the Redis password in the command and in the URL, and the image's user. `tests/unit/test_launcher.py` checks that the password is created.
- In CI the `docker-images` job runs the backend image as `aehub`: migrations, loading the skills and Chromium.
- **Linux:** if the working folder was created by an earlier version, which ran as root, it may belong to root. In that case give it back to the user with `sudo chown -R 1000:1000 workspace data/voice`. With Docker Desktop (Windows, macOS) it is not needed.
- In the container the flight recorder lives in `/app/state` instead of `/app`. As before, it does not survive a recreated container.
