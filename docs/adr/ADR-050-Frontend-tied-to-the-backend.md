# ADR-050: A frontend tied to the whole backend (Z3)

## Status
**Accepted** (2026-12-02; Roadmap 3, item Z3). First part: the `/ws/orchestrator` WebSocket (item 1). Second part: the inventory both ways, the events shown, settings with the error next to the field and the hidden fallbacks (items 2, 4, 5 and 6). Third part: the types generated from the OpenAPI schema (item 3). Z3 is complete.

## Context
- Z3 asks that the frontend use the whole backend where it is needed, and that the backend have no parts nobody calls.
- The `/ws/orchestrator` WebSocket was the third way to give a command, after `POST /api/orchestrator/ask` (text) and `/listen` (voice). It was left over from F1 for «other clients»: channels C1 (T3 Code) and C2 (Telegram).
- Nobody used it: not the Nucleo, nor the Control Plane, nor the launcher, nor the desktop app.
- It lagged behind `/ask`:
  - the answer arrived only at the end, with no live draft;
  - one command at a time;
  - no request class nor time estimate (ADR-048);
  - no spoken version (ADR-049).
- It was still a surface to defend: Origin, session cookie, base64 audio.

## Decision
1. **The WebSocket is removed**, with what only it needed: decoding base64 audio and its tests.
2. **Commands come in only through `/ask` and `/listen`.** Their progress and answers come back as events on `GET /api/events` (SSE), as the Nucleo already does.
3. **Channels C1 and C2**, when they come, will use the same two routes, or a server-side adapter with its own ADR. No third path that lags behind is reopened.
4. `tests/security/test_api_surface.py` checks that no `/ws/` route comes back without review.
5. **Inventory both ways** (`tests/security/test_frontend_api_routes.py`): every address the frontend calls is a route (R1), and every route, with each of its methods, has a caller in the frontend or a reason written in `NOT_FROM_THE_FRONTEND` (the return from Google, the desktop app launch, `/health` and the API documentation). A new route with no interface fails CI.
6. **Every event has its rendering** (`tests/unit/test_event_renderings.py`): the test reads from the backend the event types published (bus, dispatcher, the engine's `_notify`, `LIVE_EVENT_TYPE`) and from the frontend those handled. An event with no rendering fails, and so does a handler for an event that no longer exists. Today the exception list (`NOT_SHOWN`) is empty.
7. **Every setting is changed from its page, with the error next to the field** (`tests/unit/test_settings_pages.py`). The test reads the backend's `SPECS` and the frontend's pages. A setting is fine if SettingsForm draws it on the SETTINGS page (a whole group or a list with `pick`), or if a page names it and shows its error with `FieldError`. On DOCUMENTS, MEMORY and TOOLS the error ended up in a note at the top or bottom: now it sits next to the field, as on VOICE and HOME. The same holds for the language, the voice notice and the voice engine. `FieldError` is a single component in `components/control-plane/FieldError.tsx`.
8. **No fake data.** If the backend does not answer the interface says so, with the reason and «Retry». The check of the frontend's `catch` blocks found a single hidden fallback: the VOICE page, without `/api/voice`, hid the state and said no models were downloaded. Now it shows the error and writes that the models are unknown. These stay best-effort, by choice: the approval count (the Nucleo already shows «offline»), reading `sessionStorage` and the sentences read aloud, whose text stays on screen anyway.
9. **The frontend's types come from the backend's OpenAPI schema.**
   - Every JSON response declares its body with `Shape` models (`backend/app/api/shapes.py`, `extra="forbid"`). A field sent and not declared fails the response, so the schema does not fall behind: the tests that call the route find it.
   - `scripts/export_openapi.py` writes the schema to `frontend/openapi.json`. `npm run api:types` generates `frontend/src/lib/api/gen/schema.ts` from it (openapi-typescript). Pages name a body as `Schemas["VoiceStatus"]` (`lib/api/types.ts`), never by hand.
   - In CI: if the schema or the generated types differ from those in the repository, the «API Schema and Generated Types» step fails. If the frontend uses a field the backend no longer sends, the type check fails.
   - `tests/security/test_api_types.py`: every JSON route declares its body. The only exceptions are the routes that answer something else (a stream, a file, a page), listed in `NOT_JSON` with what they answer. In the frontend no call has its body written inline (`getJson<{ ... }>`), and no hand-written type takes the name of a schema body.
   - `fastapi` and `pydantic` are pinned, because the schema depends on them: updating them means regenerating the schema.
   - First part: voice, interface, desktop app, Google, conversations, audit and `/health`. Generating the types already found test fixtures that did not match the backend (missing fields on VOICE and in the interface).
   - Second part: runs (live state, history, stats, detail, timeline), approvals, memory, documents and settings. Where the engine keeps free-form data (the task, the result, raw usage, an event's details) the field stays an object. An unknown plan step state becomes `pending`. Here too the fixtures did not match: limits without `max_subagents`, configuration issues without `params` (so the tests read the English message instead of the localised text the user sees), missing providers, a `null` memory score the backend never sends.
   - Third part: home, access, a command's answer, tools, recycle bin, skills and SYSTEM. Now every JSON route of the backend is typed. A command's answer has a single body, with the fields present when they say something (`response_model_exclude_none`). The flight recorder search reads each line as the engine writes it: a line from an old version gets the fields it lacks, and a line that is not an event is not shown. On HOME a device always has `command` and `reading`, which are `null` until there is something.

## Consequences
- A single path for commands: every improvement to `/ask` (streaming, waits, spoken answer) applies to all.
- One surface fewer: one audio input and one Origin check fewer to maintain.
- Interface coverage goes from 66 to 65 rows, still 100% (`docs/coverage/frontend-coverage.md`).
- Three more tests in CI keep frontend and backend aligned: routes, events and settings can no longer be left without an interface.
- ADR-019 and ADR-021 still name the WebSocket: they are history, and stay as they are.
