# ADR-034: Interface language, voice language and the app's context

## Status
**Accepted** (2026-11-25). The user's request: the frontend in English with a choice between English and Italian; the voices' language follows the chosen voice; a notice when the voice and the interface have different languages, with "don't show again", turned back on from Settings or by asking Aurora; Aurora can also change the language and knows the app.

## Context
- **The frontend was all in Italian,** written straight into the pages' code.
- **The voice already has its language.** A Piper voice carries it in its name (`it_IT-paola-medium`). An ElevenLabs voice can declare it among its labels.
- **Aurora knew nothing about the app.** The worker's prompt was a fixed contract, with no page language, voice or pages. So she could not answer "how do I change the language?", and could not change it.

## Decision

### 1. Two backend settings, not browser ones
So Settings and Aurora change the same thing:

| Setting | Values |
|---|---|
| `AEHUB_UI_LANGUAGE` | `en` (default) or `it` |
| `AEHUB_VOICE_LANGUAGE_WARNING` | `on` (default) or `off` |

They are saved with `PUT /api/settings` and land in the audit chain like every setting.

### 2. `GET /api/interface`
Returns the language, whether the notice is on, and the voice: on or off, engine, name and language.

The **voice's language follows the chosen voice**:
- for Piper, the name's prefix (`it_IT-…` → `it`);
- for ElevenLabs, the `language` label of the last list of voices;
- otherwise it is unknown, and the notice does not show.

### 3. Every page changes at once

```mermaid
flowchart LR
    S[Settings page] -- "PUT /api/settings" --> B[Backend]
    A[Aurora: set_interface_language] -- "Tool Gateway + audit" --> B
    B -- "interface.changed" --> P[InterfaceProvider]
    P -- "GET /api/interface" --> B
    P --> UI[Every page re-renders in the new language]
```

`InterfaceProvider` (in the root layout) reads `/api/interface` at start-up, after sign-in, when the window comes back to the front, and on the `interface.changed` event, which the backend sends when the language, the voice or the notice changes, from Settings or from Aurora. The browser keeps a copy of the language (`aehub.language`) only to paint the first screen in the right language.

### 4. The texts live beside the code, in catalogues
`catalog({ en: {...}, it: {...} })` (`lib/i18n.tsx`):
- TypeScript requires the Italian to have the same shape as the English, so a missing translation is a compile error.
- Pure functions (dates, sizes, run states) take the language as an argument.
- One more language means one more block per catalogue and one more entry in `LANGS`.
- **Backend texts** stay in English, like the logs. In Italian the pages translate them where there were already tables: configuration issues (now with their values in `params`), import errors, memory, documents and home.

### 5. The voice-language notice
Shows when the notice is on, the voice is on, the voice's language is known, and it differs from the interface's.

| Button | Effect |
|---|---|
| **OK** | Closes it for this browser session, for that pair of languages |
| **Don't show again** | Saves `AEHUB_VOICE_LANGUAGE_WARNING=off`; Settings → Language or Aurora turn it back on |

### 6. The voice stays the voice's
- Answers read aloud are in the chosen voice's language.
- The test sentence on the Voice page is in the voice's language, not the interface's.
- Speech recognition stays a separate setting (`AEHUB_STT_LANGUAGE`).

### 7. Aurora knows the app and changes it
- **Context.** After her contract, the worker gets a short context on every turn (`core/interface.app_context`): what the app is, its pages, the interface language, the voice language, the notice's state, and the tools to change them. Settings only, never user text. It is kept short because it is paid on every turn: the evals' mean cost rises about 5%, inside the gate.
- **Tools.** The `interface` skill has `set_interface_language(language)` and `set_voice_language_warning(enabled)`. They are low risk (nothing leaves the computer, and they are undone the same way), go through the Tool Gateway, save through `settings_service` with audit in the name of the run's principal, and send `interface.changed`.

## Consequences
- **A new install** has the interface in English and the default voice stays `it_IT-paola-medium`. So the notice shows until an English voice is chosen, the interface is switched to Italian, or "don't show again" is chosen.
- **Frontend tests.** The existing tests run in Italian (`chooseLanguage("it")`). `tests/interface.test.tsx` covers the English default, the change from Settings, the language from the backend, Aurora's event, the notice and the voice's language.
- **Backend tests.** `tests/agent_engine/test_interface.py` does a real run in which Aurora changes the language and the notice, with audit and event.
- The browser smoke test follows the English interface.
- The context budget test (`test_context_rag`) goes from 12,000 to 12,500 tokens: L0 now holds the app's context too.

## Alternatives considered

| Alternative | Why not |
|---|---|
| Language in the browser only (localStorage) | Simpler, but Aurora could neither change it nor know it |
| An i18n library with keys (next-intl, i18next) | Keys far from the code, and no completeness check without more tools. Typed catalogues are enough for two languages and hold a third |
| The answers' language tied to the interface | The user asked for the voice to follow the chosen voice. Aurora answers in the language she is written to |
