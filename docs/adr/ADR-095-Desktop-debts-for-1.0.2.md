# ADR-095: The desktop's remaining debts, for 1.0.2

## Status
**Accepted** (2026-12-13). Requested by the owner: block A of the Phase 2 roadmap, the debts left after 1.0.1, as a patch release. Closes ADR-020 point 9. One decision stays the owner's: which Windows signing method (point 4).

## Context
After 1.0.1 the desktop app still differed from the Docker setup in ways a person notices, and some checks had never run outside CI:

| Debt | What the code showed |
|---|---|
| Memory on the desktop is weaker | `desktop.py` set `AEHUB_EMBEDDER=hash` "until the embedder is decided" (ADR-020 point 9). Since O1 (ADR-039) the desktop already ships ONNX Runtime and the tokenizer: only the default was left. Changing it alone would hide every memory written by 1.0.1 from vector search (search compares vectors of one embedder only) until the owner pressed *Recompute* |
| Python needs Docker | ADR-094 withdrew the tools without Docker, and kept the rule: code never runs on the host. Most PCs have no Docker, so most owners had no Python at all |
| No package for Ubuntu/Debian | Only the NSIS installer and a Fedora RPM. The RPM's engine runs on the system's Python 3.12 and PostgreSQL 16 |
| Unsigned installers | Windows SmartScreen warns on every install. The pipeline signs with a `.pfx` when the secret exists, but no certificate was bought; a cheaper subscription (Azure Artifact Signing) was not possible. The Linux checksums are not signed |
| Real accounts | ChatGPT (ADR-092), Google (ADR-046), MCP OAuth (ADR-086) and a clean install were tested only against fakes |

## Decision

### 1. Memory: the same model as Docker (`desktop.py`, `memory/embeddings.py`, `memory/catch_up.py`)
1. The desktop engine starts with `AEHUB_EMBEDDER=sentence-transformers` (all-MiniLM-L6-v2 on ONNX Runtime, pinned and checked, ADR-039). The owner's environment and the MEMORY page still win.
2. The model is kept in the data folder (`HF_HOME=<data>/models`), next to the voice models, not in a cache the owner may clear.
3. **First start without network.** A memory is still written (without a vector) and found by full text. A failed load answers at once for `LOAD_RETRY_SECONDS` (5 min) instead of waiting for the same download to fail on every write and search.
4. **Catch-up.** A background task, a minute after the start and then every 10 minutes while needed, embeds again every vector made by another embedder (or none), in batches of 100, each in a thread, in every scope (documents included). It does nothing while the memory is off, waits for the next round when the model cannot load, and at shutdown waits for the batch in its thread rather than leaving it writing to a closing database. On the Docker setup it does what the *Recompute* button did, by itself.
5. **Not changed:** an owner who saved `hash` on the MEMORY page keeps it. The page shows the embedder and the vectors to remake.

### 2. Python without Docker (`workers/wasi_python.py`, `workers/wasi_runner.py`)
1. **WebAssembly, not the host.** When Docker cannot run code (not installed, or installed and stopped) and wasmtime is installed (the desktop app ships it), `execute_python_code` runs CPython built for WASI on wasmtime. The rule of ADR-094 holds: the host's own interpreter never runs the model's code.
2. **What the code reaches:** the standard library, read-only (`/lib`); one empty scratch folder (`/tmp`), made per call and removed after; nothing else. No network (WASI preview 1 has no sockets), no processes, no environment of the backend (no keys), 512 MB of memory, the call's timeout (wasmtime's epoch interruption, exit 124).
3. **A child process**, `python -I wasi_runner.py`, with the code on stdin (a Windows command line holds 32 767 characters). The parent reuses the container path: output capped while it runs (exit 137), killed after the timeout plus 15 s for loading, cancellation included. The runner imports nothing of ÆHub.
4. **The runtime:** the official CPython WASI build (`brettcannon/cpython-wasi-build`, the one CPython's docs point to), Python 3.14.9 with WASI SDK 24, one archive pinned by SHA-256. It is downloaded on the first call into `<data>/python-wasi/`, streamed with a size limit, checked, unpacked without absolute paths, `..`, drive letters or links, and only then moved into place; a failed or tampered download leaves nothing. The compiled module is kept next to it (`python-<wasmtime>.cwasm`), so a call after the first starts in well under a second.
5. **The shell stays Docker-only**: WASI has no shell. Without Docker the model is offered `execute_python_code` alone, described as "standard library only: no pip packages, no network, no files of the computer"; an import that fails says so.
6. `AEHUB_PYTHON_WASI=0` turns it off. The Tools page shows *Python without Docker: on / on (downloaded at first use) / off*, and its note says what the code cannot do (`SandboxStatus.python_without_docker`).

### 3. A `.deb` for Ubuntu 24.04 LTS (`tauri.conf.json`, `desktop-linux.yml`, `main.rs`)
1. One Linux build makes both the RPM and the `.deb`, from the same resources. The `.deb` depends on `python3.12`, `postgresql-16` and `postgresql-16-pgvector` (Ubuntu 24.04 and its family: Mint 22, Pop!_OS 24.04…), WebKitGTK 4.1, GNOME Keyring and pkexec.
2. The app finds Debian's PostgreSQL in `/usr/lib/postgresql/16/bin` (initdb and pg_ctl are not on PATH there), and installs an update through `pkexec apt-get install`, as the RPM does through DNF. `latest.json` routes `linux-x86_64-deb`; Tauri checks the update's signature first.
3. CI installs it through apt on Ubuntu 24.04 (fresh, or as an upgrade from the newest older release that has one), launches it in a desktop session with the Fedora smoke script, closes it and removes it. The release publishes it as "ÆHub for Ubuntu and Debian".
4. **Not covered:** Debian 13 and Ubuntu 26.04 have another Python and PostgreSQL; the package does not install there. Making the Linux engine self-contained, as on Windows, is a separate decision.

### 4. Signatures
1. **Windows**, whichever the owner chooses (open decision): a certificate file (`WINDOWS_CERTIFICATE`, as before), or **Azure Artifact Signing** (`AZURE_SIGNING_ENDPOINT`, `_ACCOUNT`, `_PROFILE` and an app registration's `AZURE_CLIENT_ID`, `_SECRET`, `TENANT_ID`), whose signtool plug-in is downloaded at one version and checked by SHA-256. After the build, Windows must read the app's and the installer's signature as *Valid*; `sign.ps1` also checks each file it signs (`signtool verify /pa /tw`). Without either, the build is unsigned as today.
2. **Linux:** `SHA256SUMS-linux.txt` gets a detached OpenPGP signature (`.asc`) when `LINUX_GPG_PRIVATE_KEY` (and its passphrase) is set, verified right after. The updater's minisign signature of each package is unchanged.
3. A pull request never gets any of these secrets (`test_a_pull_request_never_gets_the_signing_secrets`).

### 5. Real accounts (`scripts/live_accounts.py`, `docs/developers/release-acceptance.md`)
1. A script, run by the owner against the installed app with a device key from the environment, checks what the app itself reports: the version, the ChatGPT plan signed in and within its limits, Google connected without a problem, every MCP server connected with its tools, the memory on MiniLM with no vector to remake, a way to run Python. PASS, FAIL with what to do, or SKIP; `--require` turns a SKIP into a FAIL. It writes nothing and sends nothing to a model; the key is never printed, addresses are masked.
2. The steps only a person can do (a run with each account, a clean install on each system) are a section of the installer acceptance.

## Consequences
- The desktop's memory recall matches Docker's: a memory is found by its meaning ("my pet's name" finds "my dog is called Fido"), which `hash` missed. First start downloads ~90 MB once; offline, recall works on full text until the model arrives.
- Python works on a PC without Docker, within the standard library; ~14 MB downloaded on the first call, ~40 MB on disk. wasmtime adds ~20 MB to the installer.
- Ubuntu 24.04 owners have a package that updates itself.
- Nothing changes for signing until the owner adds the secrets of one method.
- **Tests** (`tests/desktop/`, on the system CI runs them on, Windows included):
  - `test_desktop_python_without_docker.py`: the tools offered, the real runtime (output, exit codes, Unicode on the console, code longer than a Windows command line, the scratch folder removed, the compiled module kept), what the code cannot do (a file of the computer, the standard library, the network, the backend's keys, an endless loop, too much memory, endless output), a data folder with spaces and accents, two runs at once, the download (offline, tampered, unsafe archives, an archive without the interpreter);
  - `test_desktop_memory_model.py`: the engine's environment, a failed download not retried on every call, a memory written and found offline, the catch-up (every scope, batches, a model that cannot load, the memory off, retry when the network is back, a stop during a batch), and the real model finding memories by meaning where `hash` does not;
  - `test_live_accounts.py`: the harness against a fake app;
  - `test_desktop_ci.py`, `test_release_manifest.py`: the `.deb` build, its apt install and removal, its dependencies, the update manifest, both Windows signing methods and the checksum signature;
  - `frontend/tests/tools.test.tsx`: the Tools page with Python without Docker on and off.
- **Residual:** a guest can still use its whole timeout and memory (as in a container); the WASI build's own bugs are a risk we take, pinned and updated by hand. The `.cwasm` cache is native code loaded from the data folder: anyone who can write there can already change the app's own files.
- Threat model: T26 (sandbox), T30 (downloads).
