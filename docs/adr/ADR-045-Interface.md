# ADR-045: Interface (N6)

## Status
**Accepted** (2026-11-27; Roadmap 2, item N6, requested by the user)

## Context
- **Conversations.** The Nucleo showed only this tab's conversation. Every command went into the same session of the principal, so there was no going back to yesterday's discussion, nor starting from scratch without the agents remembering the last turns.
- **First run.** Five steps (keys and folder, models, prices, budget, check). Prices and budget already have careful defaults, and someone starting for the first time does not yet know what to put there.
- **Accessibility.** Never checked systematically. The `--faint` colour (#2c3a5e) was used for text (hints, empty states, placeholders) at a contrast of 1.7:1 on the background.

## Decision

### 1. Past conversations (`app/api/conversations.py`, `components/nucleo/HistoryPanel.tsx`)

```mermaid
flowchart LR
    N[Nucleo] -- "conversation=&lt;id&gt; with every /ask and /listen" --> E["Engine session &lt;principal&gt;~&lt;id&gt;"]
    E --> M[(Runs + session memory)]
    H[HISTORY tab] -- "GET /api/conversations?q=" --> M
    H -- "GET /api/conversations/{id}" --> T[Turns back in the conversation]
    T --> N
```

| Rule | Detail |
|---|---|
| A conversation is a session | The Nucleo makes an id (letters, digits and hyphens, like a command's id) and sends it with every command (the `conversation` field of `/ask` and `/listen`). The engine works in session `<principal>~<id>`: the last turns and the summary the agents remember (ADR-042) are those of that conversation |
| No id | Or an invalid one: the command goes to the principal's own session, as before. In the list it is the conversation with id `""` (path `/api/conversations/_`) |
| List and search | `GET /api/conversations?q=` groups the caller's main runs (never subagents', never other principals' or workspaces') by conversation, newest first. The title is the first command; the search reads commands and answers and says in which command it found the text |
| Going back | `GET /api/conversations/{id}` gives the turns (command, answer, state, channel), oldest first. The Nucleo puts them back and the next command goes on there. A stopped run shows the system line ("Command stopped."), a failed one its error |
| In the Nucleo | The left pane has two tabs, CONVERSATION and HISTORY. HISTORY has the search, the list and "New conversation". While commands are running the conversation does not change, because their answers belong to the one they started in |
| In the browser | Only the conversation's id (`localStorage`, `aehub.nucleo.conversation`), so a reload goes on in the same one. The text stays in the database, as before |
| Not listed | Instant commands and voice approvals do not go through the engine and leave no run |

### 2. A three-step first run (`app/control-plane/setup/page.tsx`)

| Step | Contents |
|---|---|
| Model | Language, the provider's key, the default model and the Critic; a model per role stays optional, folded |
| Folders | The working folder and one more folder for the agents, optional (`AEHUB_AGENT_FOLDERS`; others are added on TOOLS). An incomplete path is refused before saving |
| Voice and check | Voice on or off (`AEHUB_VOICE`), the link to the VOICE page, then the check and "Finish the first run" |

Prices, budget and role chains start from their defaults and stay in Settings. The backend does not change: the first run ends when no error blocks the runs, as before.

### 3. Accessibility, checked
- **An automatic test** (`frontend/tests/a11y.test.tsx`, in CI with the other frontend tests): axe-core checks the Nucleo (conversation and history), every first-run step, the trash and sign-in, in Italian and English. Names of buttons and fields, ARIA roles and states, lists and ids.
- **Contrast.** axe does not measure it without a layout engine, so the same test computes the WCAG ratio of the text colours (`--ink`, `--dim`, `--hint`, `--ice`, `--amber`, `--danger`, `--ok`) on every background of the palette: at least 4.5:1. `--dim` becomes #8696ba; the new `--hint` (#7385aa) replaces `--faint` for text, and `--faint` stays for lines and decorations. The test refuses `color: var(--faint)`.
- **Found and fixed:** the panes' draggable edge is a `separator` that takes focus, so it now says its height (`aria-valuenow`, `aria-valuetext`).
- **Keyboard and focus.** Every control is a real button, link or field; the visible focus is the light-blue outline of `globals.css` or the fields' light-blue border. The space bar to speak does not fire inside a field, a button or the panes' edge.

## Consequences
- Older conversations (before N6) are all in conversation `""`; from now on each has its own.
- Another tab or computer goes on in the conversation chosen there: the id does not travel between browsers.
- The list reads the principal's runs at every request. For personal use that is enough; with many thousands of runs a conversations table will be needed.
- The Control Plane pages not covered by the test (SETTINGS, TOOLS, VOICE, MEMORY, RUNS, SYSTEM) use the same components; they join the test when they change.
