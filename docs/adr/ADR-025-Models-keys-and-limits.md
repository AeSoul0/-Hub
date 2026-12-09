# ADR-025: Models per role, keys and limits from the Control Plane (F4)

## Status
**Accepted** (2026-10-26, fourth milestone of the frontend roadmap, F4)

## Context
Since M5 the engine has five roles: Architect, Research, Critic (the supervisor that checks every result), Fast Worker and Triage. Each role has a chain of models with failover. A task's role is chosen by rules, without calling a model. Until F4, though:

- **Role chains:** could only be written as JSON (`AEHUB_MODEL_ROLES`), on the old Settings page in English.
- **Parameters only from the environment, with a restart:**
  - the forced role;
  - the local server;
  - how long approvals last;
  - the circuit breaker;
  - the context budget.
- **Prices:** were copied by hand from the price list.

The user asked to choose each role's LLM from the interface, the "supervisor" included.

## Decision
1. **Editor of the models per role.**
   - **Five tabs, one per role,** each with its job described.
   - **Default role:** shows the model it would use (`OPENAI_MODEL`, or the default Critic) and can be customised.
   - **Custom role:** an ordered chain of *provider · model* rows. The first model is tried first, the others are fallbacks; rows move up and down and can be removed.
   - **Saving:** writes `AEHUB_MODEL_ROLES` with only the custom roles. "Back to default" removes the role from the JSON.
2. **The Critic stays independent, in the interface too.**
   - The editor marks in red a model the Critic shares with another role, and likewise a role with no model; in those cases it does not save.
   - The backend refuses the same case anyway, as in M5 (fail-closed).
   - A notice appears next to a chain that uses a provider with no key.
3. **Model catalogue: `GET /api/settings/provider-models/{provider}`.** It gives suggestions; a name can always be typed by hand.
   - **OpenRouter:** the public list, only the models that can call tools (the agent needs them), with prices converted to USD per 1M tokens.
   - **OpenAI:** the account's list, with its key, only the chat models.
   - **Local:** `<local server>/models` (Ollama, LM Studio, vLLM).
   - **Cache and keys:** answers stay cached for 10 minutes; each key goes only to its provider and never comes back.
   - **Use:** the price table can fill missing prices with OpenRouter's.
4. **New settings editable without a restart,** with the same mechanism as M12:
   - `AEHUB_FORCE_ROLE`: only the roles that execute, never the Critic; empty means "by rules";
   - `AEHUB_LOCAL_BASE_URL`: only `http(s)://host[:port]/path`;
   - `AEHUB_APPROVAL_TTL_SECONDS`: from 30 seconds to 24 hours, read when each approval is created and when it is granted;
   - `AEHUB_BREAKER_THRESHOLD` and `AEHUB_BREAKER_COOLDOWN_SECONDS`;
   - `AEHUB_CONTEXT_BUDGET` (at least 2,000 tokens) and `AEHUB_SNAPSHOT_EVERY` (from 10 to 20).

   The ranges are checked on the server with the new `minimum` and `maximum` fields of the settings.
5. **The local server's key.** `AEHUB_LOCAL_API_KEY` joins the keychain keys: the desktop app stores it like the others. The desktop app now shows a field for every key the backend knows.
6. **Settings and First run in the Nucleo's style.** The sections are:
   - configuration check;
   - keys;
   - models per role;
   - default models and local server;
   - prices;
   - budget and limits;
   - engine;
   - working folder.

   The JSON of roles and prices stays editable under "Advanced", so no control is lost. First run offers the role editor as an optional step.

## Consequences
- The new API is read-only and touches no tools: `tests/security/test_api_surface.py` lists it.
- Catalogue calls to OpenRouter and OpenAI start only when the page is opened, and never with another provider's keys.
- A change of breaker, context or local server applies from the next run: saving rebuilds the engine and resets the breakers. A run already going keeps what it started with.
- Interface coverage (`docs/coverage/frontend-coverage.md`) goes from 51% to 62.5%.
