# ADR-039: Lighter, with less RAM (O1)

## Status
**Accepted** (2026-11-26; roadmap O1, measured on 2026-11-25. The user's PC has 7.7 GB of RAM.)
Completed by ADR-082: a memory ceiling for every container.

## Context
Measured on 2026-11-25:

| Component | RAM |
|---|---|
| Backend at rest | 120–130 MB |
| PostgreSQL | about 130 MB |
| Frontend server | about 100 MB, plus about 90 MB for the `npm` process |

- **The memory embedder** used `sentence-transformers`. Importing it added about 750 MB (torch and transformers), plus the model. torch also weighed on the Docker image, with a step of its own for the CPU build.
- **The frontend in Docker** started with `npm start`, which kept `npm`, a shell and the server in memory, and copied all of `node_modules` into the image.
- **The voice models** leave RAM after `AEHUB_VOICE_IDLE_MINUTES` unused (F9). The embedding model, instead, stayed loaded until a restart.

## Decision

### 1. Embeddings on ONNX Runtime
- The same model, `all-MiniLM-L6-v2`, from its fp32 ONNX export (`onnx/model.onnx`), with its `tokenizer.json`.
- **Pinned download.** The export comes from `Xenova/all-MiniLM-L6-v2` at commit `751bff37…`, and every file is checked against its SHA-256 before use.
  - Another model in `AEHUB_EMBEDDING_MODEL` is named with its commit, `owner/name@<commit>`. Never "whatever is on main today".
  - bandit asks for it too (B615) in CI.
  - A CI script (`scripts/check_embedding_pin.py`) checks on the hub that the commit and the hashes exist.
- The vector is computed as sentence-transformers does: the mean of the token vectors without the padding, normalised to length 1, with texts cut at 256 tokens.
- The name stays `st:<model>`: same model, same vectors, so the ones already stored stay valid.
- Packages: `onnxruntime`, `tokenizers`, `huggingface-hub` and `numpy`, already there for Whisper and Piper. `torch` and `sentence-transformers` leave, the Dockerfile included.
- A CI check fails if torch comes back into the image.
- A model with no ONNX export says so, and suggests `AEHUB_EMBEDDER=hash`.

### 2. One setting for the local models
- `AEHUB_VOICE_IDLE_MINUTES` (VOICE) also applies to the embedding model: after that long unused it leaves RAM, and reloads at the next search (about 0.4 s).
- SYSTEM lists it among the models in memory.

### 3. The frontend in Docker with Next's standalone server
- With `AEHUB_STANDALONE=1`, only in the image build, Next produces `server.js` with only the modules it needs.
- The image copies that and the static files, runs as the `node` user and starts with `node server.js`.
- A new CI step starts the image and checks that the Nucleo answers.

## Consequences
Measured on Linux, 2026-11-26:

| What | Before | After |
|---|---|---|
| Embedder, RAM | about 750 MB on import alone, plus the model | +153 MB with the model loaded; 85 MB after freeing it |
| Embedder, times | not measured | 0.43 s to load, 2.6 ms per sentence |
| Frontend server, RAM | 142 MB in three processes (npm 55, shell 2, server 85) | 84 MB in one process |
| Frontend server, files | 551 MB of `node_modules` | 42 MB |

- **Similarities as with sentence-transformers.** On the three sentences of sentence-transformers' README, the embedder gives 0.666 / 0.1046 / 0.1411, the values published for `all-MiniLM-L6-v2`.
  - For the check, the model files came from an npm package that republishes them from `Xenova/all-MiniLM-L6-v2`, because Hugging Face was unreachable from here.
  - In normal use the backend downloads the same files, from the same commit, and checks their hash.
- **Tests:** `tests/agent_engine/test_embedder_onnx.py` (pooling, the 256-token cut, the name, a model with no ONNX, the release after idling); `frontend/tests/system.test.tsx` (the names of the models in memory).
- **Desktop app (suspended):** still starts with the `hash` embedder. It can move to the ONNX one with no extra package when it is picked up again.
- **Done in N8 (below):** a smaller backend image, and the image and stack measured on Docker.

## Alternatives considered

| Alternative | Why not |
|---|---|
| `fastembed` | Does the same, but is one more dependency, with its own model catalogue and cache. The libraries already installed are enough |
| The int8 quantised model | Lighter, but the vectors change a little and the stored ones would no longer match. It can be offered later, under another name |
| Serving the static export from the backend in Docker too, as the desktop app does | One container fewer, but it changes ports, origins and how the stack starts. The standalone server is a change inside the image |

## N8: a lighter backend image (2026-11-27)

### Decision
1. **A Python 3.12 slim base** (`python:3.12-slim-bookworm`) instead of Microsoft's Playwright image, which carries Chromium, Firefox, WebKit and their system libraries.
2. **The browser only when wanted:**
   - built with `AEHUB_BROWSER=1`, from the main `.env` (`docker compose build backend`);
   - then the image installs the Playwright package (`requirements-browser.txt`, taken out of `requirements.txt`), Chromium's headless shell alone with its libraries, and `libatomic1` for Playwright's Node;
   - without it (the default) the browser skill offers no tool (`browser_available()`), so the model never proposes a browser that is not there. Web search stays.
   - Outside Docker (Codespace, desktop app, development), Playwright installs as before, with `requirements-browser.txt`.
3. **A health check in Python** (`urllib`), because the slim image has no curl: in the Dockerfile and in `docker-compose.yaml`.
4. **CI** builds the image without the browser (the skill offers no tool) and the one with it. In the one with the browser, Chromium must start and read a page, and the skill must offer its tool. It prints both sizes.

### Measured (Docker 29 on Linux, 2026-11-27)

| What | Before (Playwright image) | After (slim, no browser) |
|---|---|---|
| Backend image | 4.87 GB | 1.20 GB (2.3 GB with the browser) |
| Python environment (`/opt/venv`) | — | 740 MB (907 MB with Playwright) |
| Backend after import and skills | 100 MB | 100 MB |

The stack started (slim backend, PostgreSQL with pgvector, Redis), at rest after start-up:

| Container | RAM |
|---|---|
| Backend | 95 MB |
| PostgreSQL | 38 MB |
| Redis | 4 MB |

```mermaid
pie title Stack RAM at rest (MB)
    "Backend" : 95
    "Frontend server" : 84
    "PostgreSQL" : 38
    "Redis" : 4
```

- **RAM does not change:** Chromium takes memory only while the skill uses it. The gain is disk and download (3.7 GB less) and a faster build.
- **The frontend** stays as in O1: 42 MB of files, about 84 MB of RAM. With the backend and the services, the stack stays under 250 MB at rest, on the user's 7.7 GB PC.
- **The largest parts** are now the voice and local-model libraries: faster-whisper's PyAV (130 MB), CTranslate2 (85 MB), ONNX Runtime (80 MB), Piper (47 MB). The local voice needs them, and they stay.
- **The image with the browser** (`AEHUB_BROWSER=1`): 2.3 GB, measured by CI (#167), where Chromium starts and reads a page. More than the +400 MB estimate: with the headless shell, `--with-deps` installs the graphics libraries and fonts. Still under half of the 4.87 GB of before. It was not built from this session, which cannot reach the Debian mirrors.
