# ADR-115: The documentation in the app, and for the models

## Status
**Accepted** (2026-12-16). Roadmap point 15: the `.md` documentation readable inside ÆHub, with contents and search, served only on 127.0.0.1; and a tool for the models to read the API documentation.

## Context
- `docs/` holds about 120 Markdown pages: the user guide, the developers' pages, the generated HTTP API reference (`docs/developers/api.md`, 74 KB), the ADRs. In the app, only the SYSTEM page linked FastAPI's own `/docs` and `/redoc`; the owner had to open the repository to read the guide.
- The desktop installer did not carry `docs/` (`desktop/scripts/bundle.py` copied `backend/` and `frontend/out` only).
- A model asked "which endpoint lists the runs?" had nothing to read but its own memory.
- T3 Code (MIT) renders Markdown with its links classified before they are rendered (`markdownUrlTransform` in `apps/web/src/components/ChatMarkdown.tsx`): a relative link is resolved against a base folder, an unsafe scheme is dropped. The GUIDE's link handling follows that idea; no code was copied.

## Decision
### The library (`app/manual/library.py`)
- The folder is `AEHUB_DOCS_DIR`, else `docs/` beside `backend/`: the same relative place in the repository and in the installed app.
- Every `.md` under it, read as UTF-8, at most 1 MB a page and 400 pages; links (symlinks) are never followed, nothing outside the folder is read, `..` and absolute paths are refused. Pictures: png, jpg, gif, webp only (never svg, which can carry scripts), at most 5 MB.
- Headings outside code blocks, with GitHub's anchors (`GET /api/runs` → `get-apiruns`, accented letters kept, repeats numbered `-1`, `-2`), so a link written for GitHub works in the app too.
- Search: the words of the question, accents and case ignored, in each section (a heading and its text); the whole question as a heading wins ("GET /api/runs" finds that endpoint first). Each hit names the page, the heading, its anchor and a passage shown as text (no Markdown marks).
- A model reads **one section** at a time (at most 6000 characters, cut with a note), not a whole page: the API reference alone is 74 KB.
- Pages are read again when their modification time or size changes.

### The routes (`/api/manual`, `app/api/manual.py`)
- `GET /api/manual` (pages by group, headings to level 3), `GET /api/manual/page`, `GET /api/manual/search`, `GET /api/manual/image`.
- **Only to this computer**: the request's address must be loopback (127.0.0.1, ::1, ::ffff:127.0.0.1), and no `X-Forwarded-For`, `X-Real-IP` or `Forwarded` header may name another address (a local reverse proxy forwarding a remote visitor is refused). Otherwise 403, "The documentation opens only on the computer ÆHub runs on (127.0.0.1)". The session is still required (the `/api/` middleware).
- A missing folder answers `available: false` (and 503 for a page or a search): the app says "not available", never a guess.
- A picture is sent with its type and `X-Content-Type-Options: nosniff`.

### The GUIDE page (`/control-plane/guide`)
- In the Control Plane's SYSTEM group, after SYSTEM: the search field and the pages by group (For you, General, Developers and API, Architecture, Security, Releases, Decisions, Coverage), the page, and "On this page" (its level 2 and 3 headings) on a wide window; one column on a phone.
- The page is rendered from its Markdown with the existing renderer's styles; raw HTML is never rendered (`skipHtml`). A link to another page of the guide opens it in place, at its anchor; a web link opens in a new tab; a link to a file outside the guide (source code) stays text; a `javascript:` or `file:` link is not a link.
- Pictures are read through `fetchApi` (the session cookie, also when the API is on another origin in development) and shown from a blob URL.
- The address keeps the page and the heading (`?page=developers%2Fapi.md#get-apiruns`): a link, a reload and the back button lead to the same place.
- The Markdown renderer loads with the first page (lazy), so the page's first load stays within the 240 KB budget (Z9): 190 KB.

### The model's tools (`app/skills/manual_skill.py`)
- `search_docs(query, api_only)`: the sections found, each with page, heading, anchor and passage; `api_only` keeps to `docs/developers` (the API reference and the client API's guide).
- `read_docs(page, heading)`: one section, by heading text or anchor; without a heading, the page's start.
- Both LOW risk, read-only, idempotent, no network, no file of the user's: they read only what the repository ships. Their requests are in the tool choice benchmark (Italian and English).

### The installer
- `bundle.py` copies the pages and pictures of `docs/` (no JSON, no svg) to `resources/docs`, beside `resources/backend`: `library.root()` finds them there with no setting.

## Consequences
- The owner reads the guide and the API reference inside the app, on the computer ÆHub runs on, with search and contents.
- On another device (a phone through the remote access, ADR-089) the GUIDE page says why it does not open. With Docker, the browser reaches the API through Docker's network, so the request does not come from 127.0.0.1 and the guide is refused there too; the repository's `docs/` remains the way to read it.
- A model can answer questions about ÆHub's own API from its documentation instead of from memory.
- The installer grows by about 1.8 MB.

## Tests
- `tests/agent_engine/test_manual.py`: library (groups, headings outside code, anchors, search, sections and their cut, paths outside the folder, links, large pages, svg refused, a page changed on disk, no folder), routes (loopback addresses allowed, others and forwarded requests refused, session required, missing folder), tools.
- `frontend/tests/guide.test.tsx`: anchors as the backend writes them, links resolved inside the folder only, the page with its contents, links and pictures, no HTML, search and a hit, a missing page, a missing picture, the refusal, no documentation.
- `tests/desktop/test_desktop_guide.py`: the installer carries every page and picture; the installed engine (`python -I`, an install folder with spaces and non-ASCII letters) finds them; no path too long for Windows; in a real Chromium on the static export, Italian at 360 px and English at 1280 px: the GUIDE page, search, a hit opened at its heading, back, a page from the address, a page refused.
