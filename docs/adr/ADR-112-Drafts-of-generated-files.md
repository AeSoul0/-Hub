# ADR-112: The files a model makes are drafts of their chat

## Status
**Accepted** (2026-12-16). Roadmap point 12: a file the model generates is kept in a sandbox of its chat, shown as a draft with a preview, and reaches the computer only when the owner presses **Save to computer** (or asks for it clearly).

## Context
- Until now a model that "made a file" used `write_file`, which writes into the working folder at once. `app_access` already keeps `write_file` and `make_folder` out of a run unless the command clearly asks to create a file, but when it does the file lands on the computer before the owner has seen it.
- The sandboxed Python (WASI, ADR-095) runs in a scratch folder that is deleted after the run: whatever it produced was lost.
- The Nucleo had no place to show the files of a chat.

## Decision
### A drafts folder per chat (`app/files/drafts.py`)
- One folder per conversation, named by the first 32 hex characters of the SHA-256 of its session, under `<data>/drafts` (`AEHUB_DATA_DIR`, else `~/.cache/aehub`). The data folder is already outside the reach of the files tools, so a model cannot read another chat's drafts through `read_file`.
- **Names** are one file name: the last part of the path; `\ / : * ? " < > |` and control characters become `_`; leading and trailing spaces and dots are stripped; Windows' reserved device names (`CON`, `NUL`, `COM1`...) get a `_` in front; at most 120 characters, extension kept.
- **Limits**: 10 MB a draft, 100 drafts and 200 MB a chat. A draft with the same name is replaced (the model improving its own file), written atomically.
- Only regular files count: links, folders, FIFOs and devices are ignored, never followed.
- **Saving never replaces a file on the computer**: the copy is opened with `O_EXCL`, and a taken name becomes `name (1).ext`, `name (2).ext`...

### The tools (`files_skill`)
- `create_draft(name, content)`: LOW risk, no file system access; writes a text draft into the chat's folder. The run's session reaches the tool through a context variable set by `runtime_tools._execute_registered_tool` for each call.
- `save_draft(name, folder)`: MEDIUM risk, `modifies_files`; copies a draft to the Downloads folder (or the home folder when there is none), or to a folder the Boundaries allow (`_checked`). Like `write_file`, `app_access` grants it only when the command clearly asks to create or save a file.
- `write_file` is unchanged: it still writes where the owner asked, on a clear request.

### The sandbox
- The WASI Python gets `/tmp/out`; after the run, the regular files in it (at most 20, sub-folders flattened with `_`) become drafts of the chat, and the tool's output says which. Docker and the remote sandbox service are **not** collected: a host bind mount has no disk cap, so a run could fill the disk before the size checks.

### Why no OS sandbox (AppContainer, bubblewrap) per system
The roadmap left open whether the desktop app without Docker needs an OS isolation mechanism for each system. It does not, for what makes drafts:
- `create_draft` runs no code: the engine writes the text the model gave into the chat's folder, under a name that cannot leave it.
- The only code that makes files is the sandboxed Python, and the WASI runtime is already an isolation of its own on every system (ADR-095): the standard library only, no network, no host file but its scratch folder, the same output cap and timeout as Docker. Its `/tmp/out` is read by the engine afterwards, as regular files only.
- So the drafts folder is a store, not an execution sandbox, and the same code serves Windows, macOS and Linux. A per-OS mechanism is needed only if a future tool runs native programs, which this ADR does not add.

### The API (`app/api/drafts.py`)
- `GET /api/conversations/{id}/drafts`: the drafts, the Downloads folder and the allowed folders.
- `GET /api/conversations/{id}/drafts/{name}`: the file, never as a page: text as `text/plain`, images with their type, anything else as an `application/octet-stream` attachment; always `X-Content-Type-Options: nosniff`, `Content-Security-Policy: sandbox; default-src 'none'` and `Cache-Control: no-store`.
- `POST .../{name}/save` (the folder must pass `validate_path`) and `DELETE .../{name}`.
- The conversation is checked like every conversation route (`conversation_session`); `_` is the principal's own session.

### The UI
- A third tab of the Nucleo's left pane, **FILE** / **FILES**, with the count. Each draft shows its size and time, a preview (text as text, Markdown formatted, images as images, nothing else opened), **Save to computer** with a "Save in" choice when folders are allowed, and **Delete** behind a confirmation in the app's own dialog.
- In a browser that is not on the desktop the save is a download of the file instead.

## Consequences
- No model writes a file the owner has not seen, unless the owner clearly asked for it.
- Drafts stay until the owner deletes them: ÆHub has no way to delete a conversation yet; when it does, it should delete its drafts folder too.
- Python in Docker cannot make drafts yet (see above).
- **Tests**: `tests/agent_engine/test_drafts.py` (names, limits, isolation, links, the sandbox collection, saving without replacing, the tools with and without a session, the gateway, the clear-request grant, the routes and their headers); `frontend/tests/drafts.test.tsx`; `tests/desktop/test_desktop_drafts.py` (a non-ASCII draft name and a non-ASCII home with a Downloads folder: preview, two saves, delete, no native dialog, in Italian at 360 px and English at 1280 px).
