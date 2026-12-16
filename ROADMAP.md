# ÆHub roadmap: Aurora after 1.1.0

The plan for the fifteen improvements the owner asked for after 1.1.0, in the
order they are delivered. Each phase lists the points it covers, the files it
touches, what it depends on, its risks, when it counts as done and where it
stands. Every change arrives as its own pull request, with tests in
`tests/desktop/` for the edge cases on the system the app is installed on,
and is merged only with green CI and the owner's OK.

Reference: [T3 Code](https://github.com/pingdotgg/t3code) (MIT). Logic is
ported where it helps, never its brand or its dependencies; any code taken
from it keeps its MIT notice and is named in the pull request.

Status: ✅ done · 🔄 in review (PR open) · 🚧 in progress · ⏳ not started · ⛔ blocked

| Phase | Points | Status | Pull requests |
|---|---|---|---|
| 0. Roadmap | | ✅ | [#288](https://github.com/AeSoul0/AeHub/pull/288) |
| 1. The "checking the session" bug | 1 | ✅ | [#289](https://github.com/AeSoul0/AeHub/pull/289) |
| 2. Basic graphics | 2, 3, 4 | 🔄 | [#290](https://github.com/AeSoul0/AeHub/pull/290) (point 2, browser pop-ups), [#294](https://github.com/AeSoul0/AeHub/pull/294) (point 2, the shell's dialogs), [#291](https://github.com/AeSoul0/AeHub/pull/291) (point 3), [#292](https://github.com/AeSoul0/AeHub/pull/292) (point 4, attachments above the text), [#312](https://github.com/AeSoul0/AeHub/pull/312) (point 4b, a warning when the model cannot read a type, ADR-104) 🔄 |
| 3. Chat: queue and model switch | 5, 6 | 🔄 | [#310](https://github.com/AeSoul0/AeHub/pull/310) (point 5, queue and steer, ADR-103) 🔄, [#313](https://github.com/AeSoul0/AeHub/pull/313) (point 6, switching model mid-chat with a handoff, ADR-105; on top of #310) 🔄 |
| 4. Providers: limits and prices | 7, 8 | 🔄 | [#295](https://github.com/AeSoul0/AeHub/pull/295) (the Claude plan through Claude Code and Mistral, ADR-100); on main from the owner's own work: #298, #299; [#314](https://github.com/AeSoul0/AeHub/pull/314) (point 7, the Usage view, ADR-106) 🔄, [#315](https://github.com/AeSoul0/AeHub/pull/315) (point 8, daily LiteLLM prices, ADR-107) 🔄 |
| 5. Extensions: MCP, skills, plugins, Piper voices | 9, 10, 11 | 🔄 | [#316](https://github.com/AeSoul0/AeHub/pull/316) (point 9, MCP OAuth, ADR-108), [#317](https://github.com/AeSoul0/AeHub/pull/317) (point 10, the skill index without a cap, ADR-109), [#318](https://github.com/AeSoul0/AeHub/pull/318) (point 10, browse, install and remove skills and plugins, ADR-110), [#319](https://github.com/AeSoul0/AeHub/pull/319) (point 11, the Piper voices browser, ADR-111) 🔄 |
| 6. Sandbox and instant commands | 12, 13 | 🔄 | [#320](https://github.com/AeSoul0/AeHub/pull/320) (point 12, drafts of generated files, ADR-112), [#321](https://github.com/AeSoul0/AeHub/pull/321) (point 13, slash commands without a model, ADR-113) 🔄 |
| 7. Settings and documentation | 14, 15 | 🔄 | on main from the owner's own work: #303; [#322](https://github.com/AeSoul0/AeHub/pull/322) (point 14, settings in everyday words, ADR-114), [#323](https://github.com/AeSoul0/AeHub/pull/323) (point 15, the documentation in the app and the docs tools, ADR-115) 🔄 |

Also merged: [#293](https://github.com/AeSoul0/AeHub/pull/293) (asked for agents, Aurora uses them or says why not).

Merge order: #311 (this roadmap), #310, #312, #313, #314, #315, #316, #317,
#318, #319, #320, #321, #322, #323; the phases in the order above. A pull request that builds on one
not merged yet is opened on top of its branch and says so.

## Phase 1. The "checking the session" bug (point 1)

- **Files**: `frontend/src/components/control-plane/AuthGate.tsx`,
  `frontend/src/lib/session.ts` (new), `frontend/src/app/control-plane/layout.tsx`,
  `backend/app/agent_engine/adapters/pydantic_ai_adapter.py`,
  `tests/desktop/test_desktop_session_during_run.py` (new), frontend unit tests.
- **Cause found**: the first request of a provider built its model (the SDK
  import) on the engine's event loop, freezing every other request; and each
  page checked the session from scratch with no limit.
- **Depends on**: nothing.
- **Risks**: a session that expires while a page is open must still lead to
  the login form; the shared check must not let a logged-out tab through.
- **Done when**: the owner can go in and out of the Control Plane while Aurora
  is thinking, the answer goes on and is in the conversation on the way back;
  the session check has a timeout with a message and a **Retry** button; a
  desktop test covers it.

## Phase 2. Basic graphics (points 2, 3, 4)

Three pull requests: native pop-ups, header and hint, the "+" menu with attachments.

- **Point 2, native pop-ups**: every `alert`, `confirm`, `prompt` and
  `beforeunload` replaced by the app's `Dialog` (`frontend/src/components/ui/Dialog.tsx`:
  Esc closes, focus is trapped and given back) or removed when not needed.
  Known caller: `components/control-plane/tools/ToolCatalog.tsx`. Done when a
  check in CI finds no native call in `frontend/src` and `desktop/`.
- **Point 3, header**: "Engine Online" / "Engine Offline" from the real state of
  the engine's stream (`components/nucleo/NucleoTop.tsx`, `useNucleoStream.ts`);
  the hint "Space to speak, drag…" centred at every width
  (`components/nucleo/CommandDock.tsx`, `dock.module.css`). Done when a browser
  test checks the text, the state after the engine stops, and the centring at
  360, 800, 1280 and 1920 px.
- **Point 4, the "+" menu and attachments**: redesign of the popup
  (`AttachmentPicker.tsx`, `FolderBrowser.tsx`): icon and one-line description
  per item, keyboard navigation, light animation, narrow screens. Attachments by
  picker, drag and paste, image previews, chips for files, upload progress,
  removal, clear errors (too large, unsupported type), a warning before sending
  when the chosen model cannot read a type, long pasted text turned into a file.
  Ported from T3 Code: `useComposerAttachmentIntake.ts`, `ComposerAttachmentStrip.tsx`.
  Backend: `backend/app/agents/command/` attachment reading, model capabilities
  from `backend/app/llm_config/`.
- **Risks**: the attachment limits of the backend and of the browser must agree;
  the paste-to-file threshold must not catch ordinary messages.

## Phase 3. Chat: queue and model switch (points 5, 6)

- **Point 5, messages sent while the model works**: two modes, **Queue** and
  **Steer** (only where the provider allows it), default in Settings. Queued
  messages visible, editable, removable, reorderable, sendable at once, with
  their attachments; after a stop or a restart the queue is paused, not lost.
  Files: `useCommands.ts`, `lib/nucleo/keep.ts`, a new queue store in the
  backend (`backend/app/agents/command/`), settings. Ported from T3 Code:
  `QueuedRunsControl.tsx`, `QueuedRunOrder.ts`.
- **Point 6, model switch mid-chat**: the context handed over (first request,
  recent turns, important results), summarised or selected when the new
  window is smaller, never cutting the new message; a marker in the chat where
  the switch happened and a warning for what does not carry over (attachments).
  Files: `backend/app/agent_engine/` context building,
  `backend/app/llm_config/context_window.py`, `ChatStream.tsx`. Ported from
  T3 Code: `ContextHandoffService.ts`, `modelSwitch.ts`.
- **Depends on**: phase 2 (attachments).
- **Risks**: steering depends on each provider's API.
- **As delivered (#310)**: the queue lives in the browser (IndexedDB), so no
  table, no migration and no change to stored data; steering adds a note to
  the run's context, which `build_input` rebuilds every turn, so it works the
  same for every provider (ADR-103).

## Phase 4. Providers: limits and prices (points 7, 8)

- **Point 7, limits**: the "month 00 / 30" counter of the Nucleo replaced by the
  real limits of the model in use: for subscriptions the 5-hour and weekly
  windows, percentage used and time to reset; for API keys spending and credit
  when the endpoint exposes them; "not available" otherwise. A **Usage** view
  with every provider and account, manual refresh and the time of the last
  reading. Builds on what 1.1.0 already has (`backend/app/llm_config/provider_limits.py`,
  `ProviderLimitsCard.tsx`, ADR-098 "Limits per provider") instead of
  duplicating it. Data only from official tools (CLI) or authorised endpoints;
  subscription tokens are never used to call models where the provider's terms
  forbid it (Claude subscriptions: API key only, as today). Ported from T3 Code:
  `claudeUsageLimits.ts`, `codexUsageLimits.ts`, `UsageLimitSources.ts`.
- **Point 8, prices**: filled in by themselves from LiteLLM's public
  `model_prices_and_context_window.json`, refreshed once a day with a local
  copy; the owner's endpoint prices when it exposes them; manual overrides that
  win, are marked and can be undone; "price unknown", never zero. Files:
  `backend/app/llm_config/pricing.py`, settings. Ported from T3 Code:
  `UsageService.ts`, `usagePricing.ts`.
- **Risks**: today an unknown model is priced at a deliberately high default
  (`AEHUB_DEFAULT_MODEL_PRICE`) so the budget is never underestimated: "price
  unknown" must keep the budget safe. The daily download needs the network and
  must work offline from the local copy.

## Phase 5. Extensions: MCP, skills, plugins, Piper voices (points 9, 10, 11)

- **Point 9, Connections**: improve the one-click connection of 1.1.0
  (`backend/app/skills/mcp_oauth.py`, `mcp_bridge.py`, `McpServicesCard.tsx`,
  `McpServiceParts.tsx`, ADR-097): PKCE, discovery, client registration and
  refresh checked against the specification; tokens only in the keyring, never
  in logs, prompts or the frontend; **Disconnect**; states connected, to
  reconnect, error; plain-words help for services that need manual setup; the
  yellow Connect button replaced by design-system colours. Ported from T3 Code:
  `McpClientOAuth.ts`, `McpSignInDialog.tsx`.
- **Point 10, skills and plugins**: answer whether the skill index has a cap on
  number or size and whether some skills are never seen
  (`backend/app/skills/registry.py`, `imported_skills.py`, `skill_md.py`, the
  index of F5/M15); if so, a light index with search and content loaded on
  demand. A browser to install, describe and uninstall skills and plugins,
  with what a plugin can do shown before installing, and a small install
  dialog (what, progress, result, cancel, retry).
- **Point 11, Piper voices**: a voice browser with search, language filter
  (Italian included), size and preview when available; the same install dialog
  with percentage and MB; installed voices listed, the active one chosen, voices
  deleted; an interrupted download leaves no corrupt file (download to a
  temporary name, check, rename). Files: `backend/app/voice/engines.py`,
  `backend/app/api/voice.py`, `components/control-plane/voice/`. Ported from
  T3 Code: `LocalSpeechSynthesis.ts`, `VoiceSettingsPanel.tsx`, `speechModelBrowser.ts`.
- **Depends on**: phase 2 (dialogs).
- **Risks**: OAuth servers that do not follow the specification; the size of
  voice downloads on slow connections.

## Phase 6. Sandbox and instant commands (points 12, 13)

- **Point 12, generated files**: files made by the models are written in an
  isolated sandbox per chat (no access to the rest of the disk, network off by
  default; a temporary folder is not enough), shown as drafts with a preview,
  and saved on the computer only on an explicit **Save to computer** or a clear
  request. Files: `backend/app/skills/sandbox_skill.py`, `backend/sandbox.dockerfile`,
  `backend/app/desktop/`. On the desktop app without Docker the isolation needs
  an OS mechanism per system (Windows: AppContainer or a restricted job;
  Linux: bubblewrap or namespaces): decided in an ADR.
- **Point 13, instant commands**: slash commands and app actions run locally
  with no model connected (`backend/app/instant/`, `execute_slash_command`);
  the ones that need a model say so.
- **Risks**: point 12 is the largest security change of the plan and differs
  per OS; **it may change where drafts are stored**, so the owner is asked
  before it is merged.

## Phase 7. Settings and documentation (points 14, 15)

- **Point 14, settings**: every setting renamed in everyday words with a line
  of explanation, grouped, with sensible automatic values and technical options
  under **Advanced**; the pull request lists everything renamed or moved.
  Files: `SettingsForm.tsx`, `SettingsPanels.tsx`, `components/control-plane/voice/`,
  `backend/app/api/settings*`, `docs/coverage/frontend-coverage.md`.
- **Point 15, documentation**: the items of the **System** section open the
  `.md` pages inside the app, formatted, with a table of contents and search;
  the same documentation on localhost (listening on 127.0.0.1 only); a tool for
  the models to search and read the API documentation without loading it all
  into the context. Files: `components/control-plane/system/`, a docs route in
  the backend, a new skill.
- **Depends on**: every earlier phase (the settings they add).

## Housekeeping

- ADR-098 was used twice: #295 renumbered the limits one to ADR-099 and
  updated its references. ✅
- The repository was renamed from `-Hub` to `AeHub`: older links redirect.
