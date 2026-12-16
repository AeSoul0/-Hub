# Configuration

Every variable the backend reads, with its default. The table below says
where each kind lives (keyring, Settings, environment); the index of
`docs/coverage/frontend-coverage.md` says which page of the interface shows or
changes each one, and `tests/security/test_frontend_coverage.py` fails when
the backend reads a variable that the index does not name.

```mermaid
flowchart LR
    Q[A value is read<br/>config_value] --> D{Saved from the Control Plane?<br/>database}
    D -- yes --> V[That value]
    D -- no --> E{Set in the environment?}
    E -- yes --> V
    E -- no --> F[The default]
    K[(Keyring / encrypted vault)] -. "secrets only, injected at start-up" .-> E
```

| Kind | Where it lives | Changes |
|---|---|---|
| Secrets (keys, tokens, passwords) | The system keyring (desktop app, launcher) or the encrypted vault (Docker, ADR-059); never a file | From the Control Plane or `scripts/aehub.py setup`; never read back |
| Settings | The database, over the environment | From the Control Plane, with no restart; audited as `settings.update` |
| Start-up parameters | The environment | Only with a restart; SYSTEM shows them read-only |

## Secrets

Kept in the OS keyring by the launcher (`scripts/aehub.py`) or by the desktop
app, never in a file. The backend reads them from its environment.

| Variable | Purpose |
| --- | --- |
| `AEHUB_SECRET_KEY` | Control Plane login key; required, the API exits without it |
| `OPENAI_API_KEY`, `OPENROUTER_API_KEY`, `GROQ_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `MISTRAL_API_KEY` | Model providers |
| `AEHUB_LOCAL_API_KEY` | Local OpenAI-compatible server, when it asks for a key |
| `ELEVENLABS_API_KEY` | Optional cloud voice (ADR-024) |
| `XAI_API_KEY` | Optional SpaceXAI (xAI) cloud voice (ADR-038) |
| `AEHUB_MQTT_PASSWORD` | Home MQTT broker, when it needs one |
| `AEHUB_CHATGPT_PLAN` | The ChatGPT plan's issued client id and tokens, written by SETTINGS → ChatGPT plan → Continue with ChatGPT; never set by hand (ADR-092) |
| `AEHUB_CHATGPT_HOST_ID` | This installation's opaque id for OpenAI, made on the first ChatGPT sign-in (ADR-092) |
| `AEHUB_MCP_TOKENS` | Bearer tokens of MCP servers that need a login, as `host=token,host=token` (host with its port, if any), or as a JSON object `{"host": "token"}` for a token that holds a comma; each is sent only to its host (ADR-033, ADR-085) |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | The owner's own Google OAuth client ("Web application"), for Calendar and Gmail (ADR-046) |
| `GOOGLE_REFRESH_TOKEN` | The connected Google account. TOOLS → Google writes it to the keyring in the desktop app; elsewhere it shows it once, to save here (a codespace secret, or `scripts/aehub.py setup`) |
| `AEHUB_VAULT_KEY` | Encrypts the keys changed from the Control Plane (Docker, ADR-059) and signs the audit chain's checkpoints (ADR-064); created by `scripts/aehub.py setup` and `up` |
| `AEHUB_AUDIT_KEY` | Signs the audit chain's checkpoints in the desktop app, where there is no vault key; created in the keyring on first use (ADR-064) |
| `AEHUB_DESKTOP_DB_PASSWORD` | Password of the desktop app's embedded PostgreSQL; created in the keyring on first start |
| `AEHUB_MCP_OAUTH_<id>` | One per MCP server signed in with OAuth: its tokens, client registration and return address; written by TOOLS → MCP sign-in, removed on sign-out (ADR-086); also written by TOOLS → Connections, with the time of the sign-in and when the access token ends (ADR-097) |
| `AEHUB_MCP_GOOGLE_CLIENT` | The owner's Google OAuth client (id and secret) for the Google MCP services, pasted once in TOOLS → Connections → Google; without it, `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` serve (ADR-097) |
| `AEHUB_SANDBOX_TOKEN` | Shared by the backend and the sandbox service; the launcher writes it to the root `.env`, and the service refuses every run without it (ADR-062) |

## Infrastructure

Environment only (`backend/.env`, the root `.env` for Compose).

| Variable | Purpose | Default |
| --- | --- | --- |
| `POSTGRES_URL` | PostgreSQL with pgvector | none (Compose builds it from `POSTGRES_PASSWORD`) |
| `REDIS_URL` | Event bus and cache; `memory://` keeps them in the process | `redis://localhost:6379/0` |
| `NEXT_PUBLIC_API_URL` | Address of the API for the frontend (build time) | `http://127.0.0.1:3002` |
| `AEHUB_BROWSER` | Build time, root `.env`: `1` adds Chromium (headless shell) to the backend image for the browser skill; `0` leaves it out and the skill offers no tool (ADR-039) | `0` |
| `AEHUB_BACKEND_MEM` | Root `.env`: memory ceiling of the backend container (ADR-082). It holds Whisper, Piper and, with `AEHUB_BROWSER=1`, Chromium; raise it for Whisper `medium` (about +1 GB) or the large models | `1g` |
| `AEHUB_POSTGRES_MEM` | Root `.env`: memory ceiling of PostgreSQL, sized for its 256 MB of shared buffers (ADR-082) | `1g` |
| `AEHUB_FRONTEND_MEM` | Root `.env`: memory ceiling of the frontend container (ADR-082) | `256m` |
| `AEHUB_SANDBOX_URL` | The sandbox service's address, set by Compose with the `sandbox` profile (`http://sandbox:8090`, ADR-062); without it the sandbox calls Docker directly (desktop app) | none |
| `ENVIRONMENT` | `production` marks the session cookie `Secure` (HTTPS only) | `development` |
| `AEHUB_TELEMETRY_CONSOLE` | `0` stops printing OpenTelemetry spans to the backend log | `1` |
| `AEHUB_FLIGHT_RECORDER_PATH` | The flight recorder's JSONL file, the engine events of every run | `flight_recorder.jsonl` in the working folder; in the desktop app, next to the database |
| `AEHUB_PYTHON_WASI` | `0` turns off Python without Docker (ADR-095). When Docker cannot run code, the desktop app runs Python in WebAssembly: standard library only, no network, no file of the computer, 512 MB; the runtime (CPython for WASI, pinned and checked) is downloaded on the first call. The shell still needs Docker | `1` |
| `AEHUB_IN_CONTAINER` | Set to `1` by the backend's Docker image: the PC's apps and folders do not open from there (ADR-035); not to set by hand | none |
| `AEHUB_APP_VERSION` | Passed by the desktop app: its version, shown in STATE and used for the update check; not to set by hand | none |
| `AEHUB_LAUNCHER` | The desktop app's own path to the launcher script, tried before the bundled ones; not to set by hand | none |

## Engine, tools, memory, voice and home

The model, price and limit variables (`OPENAI_MODEL`, `AEHUB_CHECKER_MODEL`, `AEHUB_MODEL_ROLES`, `AEHUB_MODEL_PRICES`, `AEHUB_DEFAULT_MODEL_PRICE`, `AEHUB_PRICE_UPDATES`, `AEHUB_RUN_*`, `AEHUB_MONTHLY_BUDGET`, `AEHUB_BUDGET_WARNING_RATIO`) and the others marked "also in Settings" or with a page are editable without a restart; a value set there wins over the environment.


| Variable | Purpose | Default |
| --- | --- | --- |
| `AEHUB_MODEL_ROLES` | Models per role (spec 4.1) as JSON: `{"architect": ["openrouter:<model>", "openai:<model>"], "critic": ["local:<model>"], ...}`. Roles: `architect`, `research`, `critic`, `fast_worker`, `triage`. The first entry is the primary model, the others are fallbacks. Providers: `openai`, `openrouter`, `local`, `groq`, `anthropic`, `google` (ADR-032), `mistral` (ADR-100), `chatgpt`, the owner's ChatGPT plan, connected from SETTINGS instead of a key (ADR-092), and `claude_code`, the owner's Claude plan through the Claude Code program they installed and signed in (ADR-100), with the models `haiku`, `sonnet`, `opus`; `vibe`, the owner's Mistral plan through the Vibe program (ADR-101), and `gemini_plan`, the owner's Gemini plan through Google's Antigravity CLI (ADR-102), each with the model `default`. | every role uses `OPENAI_MODEL` on `openai` |
| `AEHUB_CHECKER_MODEL` | Critic model when `AEHUB_MODEL_ROLES` does not set `critic`. The Critic must differ from every Implementer model, otherwise agent runs are refused. | none |
| `AEHUB_MODEL_EFFORT` | How hard the models think: `auto` (the lowest that does each step well, per role, higher when a step comes back), `low`, `medium`, `high`, `xhigh`, `max`; empty keeps each model's own default. Quick calls always use `low` (ADR-079, ADR-087; also in Settings) | empty |
| `AEHUB_CRITIC_SIMPLE` | `skip`: a simple request (triage or fast-worker role) answered with no tool call, or only read-only ones (`search_documents`), on trusted context, is not sent to the Critic (the timeline shows `checker.skipped`). `check`: the Critic checks these too | `skip` |
| `AEHUB_GOOGLE_REDIRECT_URI` | Where Google sends the browser back after Connect, when it is not this API's own `…/api/google/callback` (behind a proxy); register the same address at Google (ADR-046) | the API's own address |
| `AEHUB_MCP_CLIENT_METADATA_URL` | The https address where ÆHub's OAuth Client ID Metadata Document is published (`python scripts/mcp_client_metadata.py <url>` prints it): the registration the MCP specification of July 2026 prefers, used with the authorization servers that support it; the others keep dynamic registration (ADR-097) | none (dynamic registration) |
| `AEHUB_MCP_REDIRECT_URI` | Where an MCP server's OAuth sign-in page sends the browser back, when it is not this API's own `…/api/tools/mcp/oauth/callback` (behind a proxy) (ADR-086) | the API's own address |
| `AEHUB_TRASH_DAYS` | Days ÆHub's trash keeps what `delete_path` removed; it is restorable from TOOLS meanwhile (ADR-044) | `30` |
| `AEHUB_CONFIRM_DELETIONS` | `on`: by voice or typed, deleting or overwriting needs "sì, elimina" / "sì, sovrascrivi", a plain yes is asked again; `off`: a plain yes is enough (ADR-044) | `on` |
| `OPENAI_API_KEY` / `OPENROUTER_API_KEY` / `GROQ_API_KEY` / `ANTHROPIC_API_KEY` / `GEMINI_API_KEY` / `MISTRAL_API_KEY` | Keys of the providers (keyring); a provider shows up in the role editor once it has its key | none |
| `OPENAI_BASE_URL` / `OPENROUTER_BASE_URL` / `MISTRAL_BASE_URL` | Another address for the OpenAI, OpenRouter or Mistral API | the provider's own |
| `AEHUB_CLAUDE_CODE_PATH` | The Claude Code program for the `claude_code` provider (your Claude plan, ADR-100), when it is neither on PATH nor in its installer's folder (`~/.local/bin`, `%USERPROFILE%\.local\bin`, npm's folder). Read from the environment only, never from SETTINGS | found by itself |
| `AEHUB_VIBE_PATH` | The Vibe program for the `vibe` provider (your Mistral plan, ADR-101), when it is neither on PATH nor in its installer's folder. Read from the environment only, never from SETTINGS | found by itself |
| `AEHUB_GEMINI_PLAN_PATH` | The Antigravity CLI (`agy`) for the `gemini_plan` provider (your Gemini plan, ADR-102), when it is neither on PATH nor in its installer's folder (`~/.local/bin`, `%LOCALAPPDATA%\agy\bin`). Read from the environment only, never from SETTINGS | found by itself |
| `AEHUB_LOCAL_BASE_URL` | OpenAI-compatible local server for the `local` provider (Ollama, LM Studio); also in Settings, key `AEHUB_LOCAL_API_KEY` in the keyring | `http://localhost:11434/v1` |
| `AEHUB_LOCAL_TIMEOUT_SECONDS` | How long one answer of the `local` provider may take; a model on a CPU (Ollama in a codespace, set to 600 there) needs minutes | `60` |
| `AEHUB_FORCE_ROLE` | Skip triage and run every task with this role (also in Settings) | none |
| `AEHUB_BREAKER_THRESHOLD` / `AEHUB_BREAKER_COOLDOWN_SECONDS` | Consecutive failures before a provider is skipped, and how long it stays skipped (also in Settings) | `3` / `60` |
| `AEHUB_MODEL_PRICES` | Prices as JSON, USD per 1M tokens: `{"<model>": {"input": 1.0, "output": 4.0}}`. Unpriced models use a deliberately high fallback price and are flagged as estimated. | none |
| `AEHUB_DEFAULT_MODEL_PRICE` | Fallback price `input,output` | `15,60` |
| `AEHUB_PRICE_UPDATES` | `on`: once a day ÆHub reads the providers' published prices from [LiteLLM's public table](https://github.com/BerriAI/litellm/blob/main/model_prices_and_context_window.json) and uses them for models without a price in `AEHUB_MODEL_PRICES` (ADR-107). `off`: no download. Also in Settings | `on` |
| `AEHUB_PRICE_CATALOG_URL` | Another address for that table, for a mirror | LiteLLM's repository |
| `AEHUB_RUN_MAX_COST` / `AEHUB_MONTHLY_BUDGET` | Per-run hard stop and monthly cap, in USD (warning at `AEHUB_BUDGET_WARNING_RATIO`). `AEHUB_RUN_MAX_COST=0` removes the per-run cap; the monthly budget still applies | `2` / `30` (`0.8`) |
| `AEHUB_BUSY_MESSAGES` | What a message written while Aurora works does: `queue` waits in an editable queue and goes when the answer ends, `steer` reaches the answer being written, `parallel` starts its own answer. Editable in Settings → Messages written while Aurora works. | `queue` |
| `AEHUB_ATTACHMENTS_MAX_FILES` / `AEHUB_ATTACHMENTS_MAX_FILE_MB` / `AEHUB_ATTACHMENTS_MAX_TOTAL_MB` | Number of attachments per message, maximum size of one attachment in MB, and combined maximum size in MB. Editable in Settings → Message attachments. | `4` / `5` / `10` |
| `AEHUB_RUN_TIMEOUT_SECONDS` | Limit on a run's active execution time; waiting for an approval does not count. `0` disables it | `900` |
| `AEHUB_ANSWER_TIMEOUT_SECONDS` | How long the request of a Nucleo command waits for its answer. The run is not stopped then: it goes on up to `AEHUB_RUN_TIMEOUT_SECONDS`, and the answer arrives as an event (900 in a codespace with Ollama) | `45` |
| `AEHUB_RUN_MAX_FAILED_TOOL_CALLS` | Failed tool calls after which a run stops (`LIMIT_EXCEEDED`), e.g. a loop on a failing tool or test. `0` disables it | `10` |
| `AEHUB_RUN_MAX_SUBAGENTS` | Subagents one run may start with `delegate_task`; their cost counts toward the run. `0` turns delegation off (also in Settings) | `3` |
| `AEHUB_RUN_MAX_FILES_MODIFIED` | Distinct files a run may change through tools flagged `modifies_files`; a call on one more file is refused. `0` disables it | `20` |
| `AEHUB_PLAN_CONFIRM_COST` / `AEHUB_PLAN_CONFIRM_MINUTES` | A long task whose plan is estimated over either limit asks before starting; `0` turns that limit off (ADR-054; also in Settings) | `0.5` / `10` |
| `AEHUB_APPROVAL_TTL_SECONDS` | An approval left undecided this long is denied (30 s – 24 h; also in Settings) | `300` |
| `AEHUB_CONTEXT_BUDGET` | Token budget of one model request, split across the Context Manager levels L0–L5 (spec 4.2; also in Settings) | `88000` |
| `AEHUB_CONTEXT_COMPACT_AT` | Share of the model's context window (0.30–0.95): a run whose fullest request passed it compacts its conversation as soon as it ends: every run but the last three becomes one summary, with no model call (ADR-087; also in Settings) | `0.6` |
| `AEHUB_MODEL_CONTEXT` | Context windows as JSON, model name or name prefix → tokens (`{"qwen3:8b": 32768}`, each at least 1000), over the known ones. For a local server, its own setting (Ollama: `OLLAMA_CONTEXT_LENGTH`). The context budget never exceeds 85% of the smallest window of the run chains; a model whose window is a guess is named by the configuration check, `window_unknown` (ADR-087; also in Settings) | none |
| `AEHUB_PROMPT_CACHE` | `on`: every request asks the provider to cache the tools, the instructions and the conversation so far, read back at about 0.1× the input price; `off` turns it off (ADR-087; also in Settings) | `on` |
| `AEHUB_TERSE_STYLE` | `on`: Aurora answers first, without filler, keeps code, numbers and errors exactly, and writes warnings, irreversible actions and questions in full sentences; `off` leaves the model's own way of writing (ADR-087; also in Settings) | `on` |
| `AEHUB_SNAPSHOT_EVERY` | Tool calls between State Snapshots; older calls leave the recent window and are summarized (clamped to 10–20) | `15` |
| `AEHUB_MEMORY_ENABLED` | Cross-session long-term memory: recall at run start, indexing of accepted runs (`on`/`off`; also on the MEMORY page) | `on` |
| `AEHUB_EMBEDDER` / `AEHUB_EMBEDDING_MODEL` | Memory embedder: `sentence-transformers` (a local MiniLM model on ONNX Runtime, no torch, ADR-039; `all-MiniLM-L6-v2` (English) and `paraphrase-multilingual-MiniLM-L12-v2` (50+ languages, int8, better for Italian, ADR-042) are pinned and checked, another model is named with its commit, `owner/name@<commit>`, and must publish an ONNX export) or `hash` (no download, weaker recall); also on the MEMORY page | `sentence-transformers` / `all-MiniLM-L6-v2` (the desktop app too since 1.0.2, ADR-095; vectors of another embedder are made again in the background) |
| `AEHUB_MEMORY_MIN_SIMILARITY` | Minimum cosine similarity for a vector match in hybrid retrieval; also on the MEMORY page | `0.25` |
| `AEHUB_ALLOWED_DIRS` | The working folders (`os.pathsep`-separated), set at start; the first one is the folder searched by `search_documents` | `./workspace` |
| `AEHUB_AGENT_FOLDERS` | JSON list of folders the agents' file tools may use besides the working folders, e.g. `["C:\\Users\\me\\Documents"]`; each must exist. ÆHub's own code and data, the home device file, hidden files and folders, and AppData stay out of reach (ADR-036). Set from the TOOLS page | none |
| `AEHUB_DOCUMENTS_MAX_FILE_MB` | Files larger than this are listed in the document index with an error and are not searched (0.1–200; also on the DOCUMENTS page) | `5` |
| `AEHUB_DOCUMENTS_OCR` | OCR of scanned PDFs (Z7, ADR-071): `on` reads with Tesseract the PDF pages that are only pictures (Italian and English). Tesseract is in the Docker image; on Windows install it and put it on the PATH. Slower and more CPU while indexing. Also on the DOCUMENTS page | `off` |
| `AEHUB_MCP_ALLOWED_SERVERS` | Comma-separated MCP server URLs (Streamable HTTP) the client connects to: https, or http only to this computer; also editable on the TOOLS page | none (no MCP server) |
| `AEHUB_MCP_TOOL_RISK` | Comma-separated `tool=low\|medium\|high` for MCP tools. A tool not listed is high and asks for approval on every call (ADR-033); a tool goes below high only if the server declares it read-only and its name is a plain read (ADR-091); set from the TOOLS page | none (every MCP tool high) |
| `AEHUB_UI_LANGUAGE` | Language of the pages: `en` or `it`; set on the Settings page or by Aurora (ADR-034). The voice keeps the language of the chosen voice | `en` |
| `AEHUB_VOICE_LANGUAGE_WARNING` | `on` shows a notice when the chosen voice speaks another language than the interface; its "Don't show this again" sets `off`, Settings or Aurora set it back | `on` |
| `AEHUB_INSTANT_COMMANDS` | `on` runs simple commands (open an app or a folder, a light on or off, lock a door) at once, without the model; anything else goes to the engine (ADR-035). Also in Settings | `on` |
| `AEHUB_APPS` | JSON: the name you say -> the program, a path or a list of program and arguments, e.g. `{"spotify": "spotify", "code": ["code", "--new-window"]}`. Only these apps can be opened (`open_app`), and only when ÆHub runs on this computer, not in a container. Set from Settings → Apps | none |
| `AEHUB_DISABLED_TOOLS` | Comma-separated tools the agent can neither see nor call; set by the switches on the TOOLS page | none |
| `FRONTEND_URL` / `AEHUB_ALLOWED_ORIGINS` | Browser origins allowed by CORS and the WebSocket; any other origin cannot send POST, PUT, PATCH or DELETE | `http://localhost:3000` |
| `AEHUB_ALLOWED_HOSTS` | Extra host names the API answers to (comma-separated), besides `localhost`, `127.0.0.1` and `[::1]`; needed when the API is served under another name, e.g. on the LAN | none |
| `AEHUB_HOST` | Bind address of `python main.py` | `127.0.0.1` |
| `AEHUB_EVENT_BUS` | `memory` keeps live events and the cache inside the process, without Redis (the desktop app; also `REDIS_URL=memory://`) | Redis |
| `AEHUB_FRONTEND_DIR` | Static frontend export the API serves from its own origin (the desktop app) | none |
| `AEHUB_DATA_DIR` | Desktop database and logs | Windows `%LOCALAPPDATA%\AEHub`, Linux `$XDG_DATA_HOME/aehub-desktop` or `~/.local/share/aehub-desktop` |
| `AEHUB_PG_BIN` | Directory with `initdb` and `pg_ctl` for development runs | Bundled on Windows and `/usr/bin` on Fedora |
| `AEHUB_DESKTOP_PORT` | Fix the desktop engine's loopback port for Tailcat forwarding | `0` selects a free port |
| `XDG_DATA_HOME` | Linux desktop data directory root | `~/.local/share` |
| `AEHUB_URL` | Address of ÆHub for the editors' agent, `backend/acp.py` (ADR-098) | the desktop engine's `desktop-api.json`, otherwise `http://127.0.0.1:3002` |
| `AEHUB_ACP_KEY` | Device key of the editors' agent, when there is no system keyring for `acp.py --login` | the key saved by `--login` |
| `AEHUB_ACP_LANGUAGE` | Language of the agent's own messages and permission buttons in the editor: `it` or `en` | `it` |
| `AEHUB_VOICE` | `local` (faster-whisper + Piper on this machine) or `off`; also on the VOICE page, no restart | `local` |
| `AEHUB_VOICE_IDLE_MINUTES` | Whisper, Piper and the memory's embedding model leave memory after this long without use and load again when needed; `0` keeps them (also on the VOICE page) | `15` |
| `AEHUB_STT_MODEL` / `AEHUB_STT_LANGUAGE` / `AEHUB_TTS_VOICE` | Whisper model, spoken language (`auto` to detect), Piper voice; also editable on the VOICE page, where Piper voices lists, downloads and deletes the voices | `base` / `it` / `it_IT-paola-medium` |
| `AEHUB_TTS_ENGINE` | `piper` (on this machine), `elevenlabs` (the reply text goes to ElevenLabs, ADR-024) or `spacexai` (it goes to SpaceXAI, 15 $ per million characters, ADR-038); also editable on the VOICE page | `piper` |
| `AEHUB_ELEVENLABS_VOICE` / `AEHUB_ELEVENLABS_MODEL` | ElevenLabs voice ID and model | none / `eleven_flash_v2_5` |
| `AEHUB_SPACEXAI_VOICE` / `AEHUB_SPACEXAI_LANGUAGE` | SpaceXAI voice (`eve` or `altair`) and the language it reads in, always a code (`it`, `en`, `fr`; never `auto`) | `eve` / `it` |
| `AEHUB_WAKE_WORD` / `AEHUB_WAKE_SENSITIVITY` | Wake word the Nucleo listens for, recognized in the page with openWakeWord on onnxruntime-web, no audio leaves the page before it (ADR-041). Choose `off`, `hey_jarvis`, `alexa`, `hey_mycroft`, `aurora_gen2` (bundled Aurora Gen 2) or `aurora` (your own model in `<AEHUB_VOICE_MODELS_DIR>/wake/aurora.onnx`). Sensitivity can be `low`, `medium` or `high` (threshold 0.7, 0.5, 0.35). Also on the VOICE page | `off` / `medium` |
| `AEHUB_BARGE_IN` | Interrupt by speaking (Z6, ADR-066): while an answer is read aloud, speaking over it stops it and the Nucleo records the new command. The microphone is open only while the answer is read, with the browser's echo cancellation; only the level is read in the page. Also on the VOICE page | `on` |
| `AEHUB_VOICE_MODELS_DIR` | Where the speech models are downloaded on first use | `~/.cache/aehub/voice` |
| `AEHUB_PIPER_VOICES_URL` | Where the Piper voice catalogue and voices are read (VOICE → Piper voices): a mirror with the same layout as `rhasspy/piper-voices`. Each voice is checked against the catalogue's size and MD5 (ADR-111) | `https://huggingface.co/rhasspy/piper-voices/resolve/main` |
| `AEHUB_VOICE_VERSION_TIMEOUT_SECONDS` / `AEHUB_DONE_LINE_TIMEOUT_SECONDS` | The longest wait for the spoken version of a report that has none, and for the "Done: …" line of an instant voice command; after it, the first sentence or the command's fixed sentence is read (ADR-079) | `6` / `1.5` |
| `AEHUB_HOME_DEVICES` | JSON file of the home devices, outside the working folder (see Home devices); optional, devices can also be declared on the HOME page | none |
| `AEHUB_MQTT_URL` / `AEHUB_MQTT_USERNAME` | Home MQTT broker (`mqtt://host:1883`, `mqtts://host:8883`) and user; also editable on the HOME page, without a restart | none |
| `AEHUB_TOOL_SELECTION` / `AEHUB_TOOL_TOP_K` | Skill index: show each run only the tools its task names (`AEHUB_TOOL_TOP_K` 1–50); also editable on the TOOLS page | `on` / `6` |
| `AEHUB_SKILL_INDEX_PATH` | The skill index's own SQLite file | `~/.cache/aehub/skill_index.sqlite3` |
| `AEHUB_SKILL_SOURCES` | GitHub repositories (`owner/name`, comma-separated) offered in SKILLS → Browse skills and plugins, besides `anthropics/skills` and `anthropics/claude-plugins-official`; also added from that card (ADR-110) | empty |
| `AEHUB_SKILL_HUB_RAW` / `AEHUB_SKILL_HUB_API` | Where the skill browser reads GitHub's files and lists of files: a mirror or a test; environment only, and no redirect leaves these hosts | `https://raw.githubusercontent.com` / `https://api.github.com` |
