# ADR-082: Resource limits of the containers

## Status
**Accepted** (2026-12-03). Asked by the user with the log «Closing the 4 optimisation gaps», checked against the code before starting. It completes ADR-039 (N8, image weight).

## Context
- **No service of `docker-compose.yaml` had a memory limit.** A growing process, for example a loaded model or a leak, could take all the RAM of a 7.7 GB PC.
- **PostgreSQL ran with the default configuration:** 128 MB of buffers and 64 MB of Docker shared memory.
- **Python could not save bytecode.** The backend runs as `aehub`, on read-only code, with `PYTHONDONTWRITEBYTECODE=1`, and so recompiled every module on every start.
- **Two corrections to the log:**
  - the agent's code does not run in the `sandbox` service, but in throwaway containers the service launches, each with its own limits (ADR-062). So the service needs little;
  - with `AEHUB_BROWSER=1` the backend also holds Chromium, so 768 MB was too little as a default.
- **The VOICE page** already showed the download size and RAM of each Whisper model.

## Decision
1. **A memory cap for every service,** with no swap beyond the cap (`memswap_limit` equal to `mem_limit`):

   | Service | Cap | Variable | Why |
   | --- | --- | --- | --- |
   | backend | 1 GB | `AEHUB_BACKEND_MEM` | Whisper `base`, Piper, Chromium if present. `oom_score_adj` 500, `pids_limit` 512 |
   | postgres | 1 GB | `AEHUB_POSTGRES_MEM` | 256 MB of buffers plus sorting. `oom_score_adj` 250: under pressure the backend gives way first, and the data stays up |
   | frontend | 256 MB | `AEHUB_FRONTEND_MEM` | the Next.js server |
   | redis | 128 MB | — | the event bus, rate limits, login counters. `--maxmemory 96mb`, `allkeys-lru`, added to the existing `--requirepass` |
   | sandbox | 256 MB | — | launches containers, runs no code |

   The total is about 2.6 GB, on a 7.7 GB PC.
2. **PostgreSQL** runs with:
   - `shared_buffers=256MB`, `work_mem=16MB`, `maintenance_work_mem=128MB`;
   - `effective_cache_size=768MB`, `max_wal_size=512MB`;
   - `shm_size: 256mb`, for parallel queries.
3. **Bytecode is compiled into the image** (`python -m compileall`):
   - the app's code must all compile;
   - the packages are tolerated: a file a package ships as data may not compile, and stays as it is.
4. **VOICE** now says that on an 8 GB PC `tiny` or `base` are enough, and that `medium` and the `large` ones need `AEHUB_BACKEND_MEM` raised.
5. **The frontend stays on `node:26-alpine`.** The wake word's ONNX runtime is WebAssembly and runs in the browser, not in Node; the Next.js image uses no native modules. Alpine weighs less than bookworm-slim. Two different bases are a deliberate choice, not an oversight.

## Consequences
- **Verified here:**
  - `docker compose config` is valid, and shows the caps in bytes;
  - `tests/security/test_compose_hardening.py` checks:
    - that every service has its cap, with no swap;
    - that under pressure the backend gives way before PostgreSQL;
    - that Redis has LRU and a password;
    - that PostgreSQL has the 256 MB buffers.
- **Only in CI and on the PC:**
  - building the images (job `docker-images`) and compiling the bytecode;
  - real consumption (`docker stats`) and the test of a memory leak stopped in its container. This development environment has no Docker daemon.
- **Whisper `medium` with the default cap** does not load: the backend stops for memory and Docker restarts it. The VOICE page and `docs/user/configuration.md` say to raise `AEHUB_BACKEND_MEM`.
- **Redis evicts a little-used key only beyond 96 MB.** That is where the event bus, the rate limits and the wrong-login counters (`login_guard`) live. They are a few bytes each, with an expiry: it would take millions of keys to reach the cap.
