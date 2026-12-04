# ADR-061: Sandbox and browser requests after the external audit (Z5)

## Status
**Accepted** (2026-12-02; Roadmap 3, item Z5, entry «Independent review»). The findings come from a static audit made by another LLM, checked against the code before fixing.

## Context
- **Sandbox (`app/workers/sandbox.py`):** `communicate()` kept in memory everything the code printed, and the limit came only afterwards. The `-m` limit applies to the container's memory, not to how much the container prints: a `print` loop could fill the backend's memory for the whole 30 seconds.
- At the timeout only the `docker run` client was killed, while the container stayed on.
- The code ran as root inside the container (the python image has no other default user).
- **Browser (`app/skills/browser_skill.py`):** the SSRF check resolved the name and checked the address, then the connection resolved it again. A name could answer «public» to the check and «private» to the connection (DNS rebinding).

## Decision
1. **A limit while it runs:** stdout and stderr are read in 64 KB blocks, up to 1 MB per stream (`MAX_OUTPUT_BYTES`). Past the limit the run stops at once. The result keeps the first MB and says so («Output stopped: it went over 1024 KB.»), with exit code 137.
2. **No orphan containers:** each container has its own name (`aehub-sandbox-<random>`). After a timeout, an exceeded limit, an error or the run's stop, the container is removed with `docker rm -f`. A run that ends by itself is removed by `--rm`.
3. **Not root:** `--user 65534:65534` (nobody). cap-drop ALL, read-only root, no-new-privileges, AppArmor, no network, memory, CPU and process limits stay.
4. **DNS pinning for the browser** (`app/core/pinned_proxy.py`): at every navigation a throwaway proxy opens on 127.0.0.1, and Chromium sends all connections there, those to loopback included (`<-loopback>`). The proxy resolves the name once, checks every address with `SSRFProtector` and connects to exactly the checked address.
   - HTTPS goes through CONNECT, so TLS stays end to end with the site's name (SNI and certificate unchanged).
   - HTTP goes through with the Host header unchanged, one request per connection.
   - A non-public address gets 403.
   - The route check stays as it was, as the first layer.

## Consequences
- `tests/security/test_sandbox_limits.py` runs `_run_process` with a local Python process, without Docker, so the tests run everywhere. It checks:
  - that an endless stream stops at the limit and before the timeout, on stdout and on stderr;
  - that the timeout removes the container;
  - that a normal run keeps its output and exit code;
  - the command's flags (`--user`, `--name`, no network).
- With Docker available, `test_sandbox_runs_as_nobody` checks that `id -u` is 65534.
- `tests/security/test_browser_ssrf.py`:
  - `test_the_connection_uses_only_the_checked_address`: every check before the connection answers «public», as a name that changes its answer would, and the private server stays unreachable anyway. Mutation test: without the proxy the test fails («private secret» arrives).
  - Another test talks to the proxy directly.
- **Visible effect:** as nobody, only `/tmp` is writable, as it already was in practice (read-only root). Writing in `/usr` now gives «Permission denied» instead of «Read-only file system».
- **Left open** (see the audit's fact check):
  - separate Docker networks and a Redis password (done in ADR-063);
  - a non-root backend in its container (done in ADR-063);
  - the sandbox when ÆHub runs in Docker (done in ADR-062).
