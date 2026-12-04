# ADR-019: The V1 surface — what stays and what leaves the frozen areas

## Status
**Accepted** (2026-10-23, the user's decision on a proposal of M10)

## Context
Since 2026-10-12 voice, vision, academic, audio/media, Celery and workflows had been in *feature freeze*: only bug fixes and security, until the agent engine was solid. With M0–M9 it is: every capability goes through the Tool Gateway (policy, approvals, provenance, audit, budget). The frozen areas, instead, were mostly outside this path, broken or never connected:

| Area | State found in M10 |
|---|---|
| Voice | Three entry points: `/api/orchestrator/listen` and `/ws/orchestrator` (used by the UI, STT on Groq in the cloud) and `/api/voice/stream` (local faster-whisper, **never used by the frontend**, the login token in the query string, no `Origin` check). |
| Vision — computer control (`vision_skill`) | Screenshots, OCR and clicks/keyboard with pyautogui. The text read from the screen was *trusted*. `import pyautogui` needs a display: in the backend container, loading the skills at startup could fail. |
| Vision — photographic memory (`visual_memory_skill`, `vision_indexer`) | CLIP + chromadb + easyocr. Indexing went through Celery and looked up the session by an id that since M3 is stored as a hash. The only user of chromadb, which had 4 advisories without a fix. |
| Academic | A scraper of the Sapienza portal with Playwright. Celery received `principal.id` instead of the session (it always failed); the 2FA login opens a visible window, impossible in the container; outside the Gateway. |
| Media | `/api/media/download` (YouTube → mp3 with yt-dlp): a direct endpoint, outside the agent and the Gateway; not in the specification. |
| Celery | Two different `celery_app`; users: academic and vision (broken), a fake `execute_durable_task` and a chat summary through litellm started after every message even with no worker running. |
| Workflows | `workflows/engine.py` called only by its test; an empty `register_workflows()`; a scheduler started with no jobs; the "morning briefing" would always have reused the same `run_id`. |
| MCP | Allowlist and output always *untrusted* (M3), but the connection to the server is a stub and no skill registers it. |

## Decision
- **Voice: stays.** `/api/voice/stream` leaves at once (dead code with two security weaknesses). In M15 voice becomes a single local-first path (local STT and TTS) that goes through the Gateway like any other input.
- **MCP: stays.** The real client is built after V1, with the §2.1 Life modules (Notion, Calendar through MCP servers).
- **Leaving:** vision (computer control and photographic memory), academic, media, Celery (with the `celery-worker` container and the GPU override), workflows and the scheduler.
- Dependencies removed: chromadb, easyocr, open_clip_torch, pyautogui, celery, kombu, yt-dlp, litellm, faster-whisper, silero-vad, webrtcvad, opentelemetry-instrumentation-celery; ffmpeg leaves the image. `torch` stays, because sentence-transformers needs it (the memory's embedder).
- A test (`tests/security/test_api_surface.py`) fixes the exact list of routes: a new route must be reviewed and added on purpose.

## How they can come back
- **Computer control** (§2.2): after V1, as a Gateway tool with a risk per action, an approval for clicks and keyboard, and the screen's output always *untrusted*; in a process with access to the display, not in the container.
- **Photographic memory**: on `memory_chunks`/pgvector instead of chromadb, if needed.
- **Academic**: after V1, if the user wants it, as a connector of the Life module: a Gateway tool, *untrusted* output, an interactive login outside the container.
- **Proactive routines** (briefings, reminders): with the Life module, on the agent engine, with a real Principal and a new `run_id` for each execution.
- **Work queues**: only if a real load needs them. Today the durable state of the runs is on PostgreSQL and the engine runs in the backend process.

## Trade-offs
- **Pro**: less code to protect (about 2,000 lines of backend, 4 frontend files), one container less, no exception in `pip-audit`, no endpoint acting outside the Gateway.
- **Con**: the YouTube → mp3 and university portal features disappear; whoever used them will have to wait for the Life module or do without. The data already saved in the `academic` and `workflows` tables stays in the database but is no longer read.
- The skills' loading time does not change measurably (≈5 s before and after on Windows): the heavy imports were already lazy.
