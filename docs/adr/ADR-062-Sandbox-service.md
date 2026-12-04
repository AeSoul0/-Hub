# ADR-062: The sandbox as a separate service when ÆHub runs in Docker (Z5)

## Status
**Accepted** (2026-12-02; Roadmap 3, item Z5, entry «Independent review»; the user: «yes, make a separate one if Docker is used»).

## Context
- The sandbox (ADR-061) runs `docker run`.
- With the desktop app the backend runs on the PC and finds Docker Desktop.
- With Docker Compose the backend's container has neither the Docker client nor the socket, so `python_execute` and `shell_command` failed.
- Giving the socket to the backend would mean giving control of the PC's Docker to the whole backend: models, tools, network, keys.

## Decision
1. **A `sandbox` service in Compose** (`backend/sandbox.dockerfile`, `app/workers/sandbox_service.py`):
   - it is the only container with the Docker socket;
   - the image holds only the Docker client, pydantic and the sandbox's two files: no keys, no database, nothing else of the backend.
2. **A network of its own:**
   - `aehub-sandbox` is `internal: true`, with no way out, and only backend and sandbox share it;
   - the service publishes no ports.
3. **The request chooses only code, kind (python or shell) and timeout** (1–120 s).
   - The service builds the `docker run` command, with the same limits as ADR-061: no network, nobody, read-only root, memory, CPU and processes.
   - A compromised backend can only run code in the sandbox, as the agent already can with an approval.
   - Any other field is refused (422).
   - At most 4 runs at once (then 429), body up to 256 KB.
4. **The `AEHUB_SANDBOX_TOKEN` token:**
   - the launcher creates it in `.env`, like the Postgres password, because two containers read it (`setup`, `up`, `make demo`; existing installations too, on their next start);
   - it is compared in constant time;
   - without a token the service refuses everything.
5. **The backend** uses the service when `AEHUB_SANDBOX_URL` is set, which Compose does. Otherwise (desktop app) it calls Docker directly, as before. A service that does not answer becomes a tool error, not a crash.
6. **On start the service pulls the sandbox image**, so the first run does not time out on the download.

## Consequences
- `tests/security/test_sandbox_service.py`:
  - token required (missing, wrong or empty on the service side);
  - requests with an image, flags or a timeout out of bounds refused;
  - a body too large;
  - the backend's client going through the service without ever calling Docker;
  - the Compose file: only the sandbox has the socket, its network is internal and only the backend shares it.
- `tests/unit/test_launcher.py`: the token is created once only, by `up` too for old installations. The tests no longer touch the checkout's `.env`.
- **In CI** (job `docker-images`) the real image runs with the runner's socket:
  - without a token: 401;
  - with the token, `id -u` gives 65534 and the domain name does not resolve (no network);
  - an endless print stops at the limit (137);
  - at the end no sandbox container is left on.
- **Accepted risk:** whoever controls the sandbox service controls Docker on the PC. That is why the service does one thing, has no secrets and cannot be reached from outside. The service's container runs as root, because Docker Desktop's socket needs it.
- `AEHUB_DOCKER_SOCKET` changes the socket's path if needed. The default `/var/run/docker.sock` works for Docker Desktop on Windows and macOS and for Linux.
- On the Tools page, «Docker available» is true when the service is there too.
