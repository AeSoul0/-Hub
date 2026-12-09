# Installation: the other ways, and configuration

The README covers Codespaces and Docker Compose. This page covers local development, the desktop app, configuration and security. Every backend variable is in [configuration.md](configuration.md).

| Way | For | Where |
|---|---|---|
| Codespace | Trying ÆHub in the browser, nothing installed | README |
| Docker Compose (Windows launcher `AEHub.cmd`) | Everyday use on your PC | README |
| Local backend and frontend | Development | Option B below |
| Desktop app (Tauri) | Windows and Fedora, without Docker | Option C below |

### Open your Docker installation from another computer with Tailcat

Start ÆHub on the host with `python scripts/aehub.py up`. Install [Tailcat](https://github.com/tailscale/tailcat/blob/main/INSTALL.md) on the host and the computer that will open ÆHub.

On the client, create a Tailcat client key if you do not already have one. Copy the `nodekey:…` public key it prints.

```bash
tailcat genkey --client --key=client-default
```

On the host, replace `CLIENT_PUBLIC_KEY` with that public key. Serve only the frontend and API on their existing loopback ports.

```bash
tailcat serve --key=new --allow=CLIENT_PUBLIC_KEY 3000:127.0.0.1:3000 3002:127.0.0.1:3002
```

Send the printed Tailcat address privately to the client. On the client, replace `SERVER_ADDRESS` with that address and run:

```bash
tailcat forward --bind=127.0.0.1 SERVER_ADDRESS 3000 3002
```

Keep both commands running. On the client, open [http://localhost:3000](http://localhost:3000) and sign in with the ÆHub access key. Use `localhost` so the browser uses the configured frontend origin and the API's session cookie. Both client ports must be free because the Docker frontend uses `localhost:3002` for API calls.

Tailcat grants the listed client access to the forwarded HTTP ports, including API diagnostics. The ÆHub login still protects the Control Plane. Stop the host command with Ctrl+C to close the tunnel. Restarting it with `--key=new` generates a new address.

### Open your desktop installation from another computer with Tailcat

Close ÆHub if it is open. Start the desktop app on the host with a fixed port. On Fedora run `AEHUB_DESKTOP_PORT=3002 aehub-desktop`. The app opens its own window, and the engine listens on `127.0.0.1:3002` while the app stays open.

Use the allowed client key from the Tailcat setup above. Run this command on the host.

```bash
tailcat serve --key=new --allow=CLIENT_PUBLIC_KEY 3002:127.0.0.1:3002
```

Run this command on the client with the address printed by the host command.

```bash
tailcat forward --bind=127.0.0.1 SERVER_ADDRESS 3002
```

On the client open `http://127.0.0.1:3002` in a browser and sign in with a device key enrolled from the host's **System** page. Keep both Tailcat listeners on loopback. Closing the desktop app stops the engine.

### Option B — Local backend development

Install backend dependencies:

```bash
cd backend
python -m venv .venv
```

Activate the environment.

Linux/macOS:

```bash
source .venv/bin/activate
```

Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

Install packages (`requirements-dev.txt` adds pytest and Ruff, for the tests):

```bash
pip install -r requirements.txt -r requirements-browser.txt -r requirements-dev.txt
```

Start the API:

```bash
uvicorn main:app --host 0.0.0.0 --port 3002
```

### Local frontend development

```bash
cd frontend
npm install
npm run dev
```

The frontend development server runs on:

```text
http://localhost:2003
```

### Option C — Desktop app (Windows and Fedora)

![The first run of a new installation: the language and the model providers' keys](images/first-run.jpg)

The Tauri app opens ÆHub in its own window. It launches a per-user PostgreSQL cluster with pgvector and the local API, serves the packaged frontend, and stops its services when the window closes. The desktop app uses in-process events and needs neither Redis nor Docker.

- **Windows.** Run `AEHub_*-setup.exe`. It installs for the current user and bundles Python and PostgreSQL. Windows may show a SmartScreen prompt for builds without an Authenticode signature.
- **Fedora 43 and later, x86-64.** Run `sudo dnf install ./AEHub-*.rpm` from the directory containing the downloaded package. DNF installs the required packages, including Python 3.12 and PostgreSQL 16 with pgvector. Open **AEHub** from the apps menu. The install uses your desktop's Secret Service keyring and keeps app data under `$XDG_DATA_HOME/aehub-desktop` or `~/.local/share/aehub-desktop`.
- **Updates.** The app checks GitHub Releases on startup. It asks for confirmation, verifies the downloaded installer against the pinned updater key, then installs and restarts. On Fedora, authorize the DNF upgrade in the system dialog. If installation fails, the app displays the package manager's error. You can also close the app and install the new RPM from GitHub Releases with `sudo dnf install ./AEHub-*.rpm`. CI builds and signs the installers and verifies the update manifest on each stable tag. GitHub publishes the release after both installers and the manifest are uploaded.
- **First start.** The app opens the Control Plane already signed in through a one-time token. Add provider keys and choose the models and voice in Settings. On Windows the database is stored in `%LOCALAPPDATA%\AEHub`.
- **Memory.** The desktop app uses the `hash` embedder (ADR-020).

Building the Windows installer locally needs Rust, Node.js, Python 3.12, Visual Studio Build Tools and a PostgreSQL install with pgvector.

```bash
cd frontend && AEHUB_STATIC_EXPORT=1 npm run build && cd ..
python desktop/scripts/bundle.py --pg-root "C:/Program Files/PostgreSQL/17"
python desktop/scripts/smoke_sidecar.py
cd desktop && npm ci && npx tauri build
```

## Configuration

Configuration has three homes:

* **Secrets** (provider API keys, the login key) — the OS keyring, through the launcher (see *First run*) or the desktop app. The backend reads them from its environment.
* **Settings** — model roles, prices, budget and run limits, voice, the tool settings (disabled tools, skill index, MCP servers), memory (on/off, similarity, embedder), the document size limit and the home MQTT broker. Edited in the Control Plane (**Settings**, `GET`/`PUT /api/settings`), stored in the `app_settings` table, applied from the next run without a restart. A setting never edited falls back to the environment variable of the same name, then to its default, so `backend/.env`, CI and tests keep working. Every change is validated as a whole (a Critic equal to a Worker is refused before it is saved) and recorded in the audit log as `settings.update`.
* **Infrastructure** — database, Redis, CORS, paths: environment only (`backend/.env`, root `.env` for Compose).

At startup the backend logs one line per configuration problem (`[CONFIG ERROR]`, `[CONFIG WARNING]`, …): Critic equal to a Worker, a provider without its key, models without a price, a run limit above the monthly budget, a missing working folder. The Settings page shows the same list. The API starts anyway, so the page can fix what it can; runs are refused while an error remains.

**Every variable, with its default, is in [`docs/configuration.md`](configuration.md).**

### Backend `.env` (local development)

Example for running the backend outside Docker:

```env
POSTGRES_URL=postgresql://aehub_user:replace_password@localhost:5432/aehub_db
REDIS_URL=redis://localhost:6379/0
```

Outside Docker, put the keys in your shell environment (for example `AEHUB_SECRET_KEY`, `OPENAI_API_KEY`) rather than in this file. Voice needs no key: it runs on this machine (see Voice).

### Frontend `.env.local`

```env
NEXT_PUBLIC_API_URL=http://localhost:3002
```

Do not expose private backend secrets through `NEXT_PUBLIC_*` variables.

### Security notes

The backend refuses to start without `AEHUB_SECRET_KEY` (or with the old placeholder value). The launcher creates a random one in the keyring.

The PostgreSQL password is the one secret kept in a file (the root `.env`, ignored by Git), because the database container reads it too. All ports are bound to `127.0.0.1`.

The API answers only to loopback host names (DNS rebinding) and refuses state-changing requests from pages of other origins. For cookies every `localhost` port is the same site, so a page on another local port would otherwise send requests with the owner's session.

The default Compose stack mounts no Docker socket. For sandbox code execution, set `AEHUB_DOCKER_SOCKET` in the root `.env` to a dedicated daemon's socket and start through the launcher. Only the optional sandbox service mounts it. Keep the daemon separate from your application containers and host data. Direct Compose users also set `COMPOSE_PROFILES=sandbox` and `AEHUB_SANDBOX_URL=http://sandbox:8090`.

The launcher passes the owner key from the OS keyring to Compose, which mounts it only for the backend. The backend reads the key into application settings during startup. Provider keys still use the keyring and the existing process bootstrap.

**Pages open without login.** Every `/api/` route except `/api/auth/` needs the session cookie. The API's own pages do not: `/docs`, `/redoc` and `/openapi.json` (the description of the routes, no data), the Prometheus `/metrics` (the default counters of the Python process: memory, CPU, garbage collector) and the `/health` probe. This is deliberate for a single-user app on loopback: they answer only on `127.0.0.1` and loopback host names, and the SYSTEM page links them. If you ever publish the API under another name (`AEHUB_ALLOWED_HOSTS`), put a proxy with authentication in front of them.

In the desktop app the database password is generated on first start and kept in the OS keyring, and Postgres listens only on `127.0.0.1` without a Unix socket.

---
