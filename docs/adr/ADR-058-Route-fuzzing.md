# ADR-058: Route fuzzing from the OpenAPI schema (Z5)

## Status
**Accepted** (2026-12-02; Roadmap 3, item Z5, entry «Route fuzzing from the OpenAPI schema in CI»; `schemathesis` chosen by the user).

## Context
- The routes had hand-written tests, but none tried odd input: wrong types, missing fields, Unicode text, huge numbers.
- The OpenAPI schema (which the frontend's types also come from) describes every route, so requests can be generated from it.

## Decision
1. **`tests/security/test_api_fuzz.py`** uses `schemathesis` (a development dependency, tests only) and sends the generated requests through the whole app, middleware included, with a real session and an in-memory SQLite database:
   - the GET routes with valid and invalid input;
   - the routes that write **only with invalid input**: with valid input they would really act (stopping runs, rotating the key…), while invalid input must be refused.
2. **The check:** no response is a 500 (nor 501, 502 or 504), and no 5xx response shows the backend's internals: tracebacks, database drivers, file paths. 503 stays allowed: it is how a route says a service is not configured.
3. **Excluded** are the routes that, even with a refused request, could leave the process: the system keyring, the network (providers, MQTT, MCP, updates, voices, skill import), the full evals and the event stream. The engine behind `/ask` and `/listen` is replaced by a fake one: the routes are tested here, not the model.
4. 8 examples per route and per mode, with a fixed seed (`derandomize`): about 12 seconds, always the same cases, so no test that fails at random in CI.

## Finding and fix
- `POST /api/orchestrator/ask`, `/listen` and `POST /api/voice/speak` caught every exception and answered with its text. A database error showed the client the Postgres host and port, and a library's error could show whatever it contained.
- Now `app/core/public_errors.py` decides what goes out:
  - the engine's errors (`AgentEngineError`) and the model configuration's stay, because they are written for the user;
  - every other exception goes to the backend log, and the client reads «…: an internal error; the details are in the backend log.».
- `test_backend_messages.py` reads `failure_detail(prefix, exc)` as the message «prefix: …», so these messages have their translation checked too.

## Consequences
- Two tests check the fix: an exception with a connection string does not reach the client but goes to the log, and an engine error still reaches the user.
- A new route enters fuzzing by itself, as soon as it is in the schema. If it acts outside the process it must be added to `EXCLUDED`, with the reason.
