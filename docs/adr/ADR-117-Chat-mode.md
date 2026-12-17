# ADR-117: Chat mode, one model call, and the proposal to use the agents

## Status
**Accepted** (2026-12-17). PR 6 of the architecture plan (`analisi-architettura-aurora.md`): the owner decides when the agents work. The backend half; the Agent toggle next to "+" and the proposal card follow in PR 7 (below).

## Context
- Every command that is not instant ran the whole engine: a run, the tool index, tool turns, the Critic. A question like "perché il cielo è blu?" cost several model calls and seconds, and could fail at the Critic.
- The owner chose (decision card) a **pure call** for Chat: no tools at all, and when the request needs them, Aurora asks; after a "sì" the agents work **for that request only**.

## Decision
- `/ask` and `/listen` take `mode`: `chat` or `agent`; empty is `agent` until the Nucleo sends it (no change for clients that do not). Anything else is a 422.
- **Chat** (`app/agent_engine/chat.py`): one call of the role's chain (or the model chosen in the Nucleo), with the agents' own memory (preferences, the conversation's recent turns, recalled memories, through the Context Manager), the same budget check and accounting (`_check_spend`, `_record_usage`, the monthly ledger), streamed to the draft like a run. The turn is saved as a completed run with `task.mode = "chat"` and indexed as an episode, so the conversation list, Runs, Usage and the agents' memory all have it. No tool index, no Critic.
- **When the agents are needed**, two checks:
  1. free rules before the call (`complexity()`): the owner asks for agents (`asks_for_subagents`), 1,500 characters or more, two list items or two step words ("poi", "infine", "then"), or an action only a tool can do (an email, the web, a file, running code, the documents, the calendar). A single word like "perché" or a path does not count.
  2. during the call: the model sees one tool, `serve_agente(motivo)`, and calls it when it cannot answer without acting. Any other tool it invents is ignored.
- The proposal (`agent_proposal` in the reply, the question as `transcription`, said aloud) waits two minutes in that conversation: "sì" runs that request, with its attachments, through the engine; "no" answers it in Chat without offering `serve_agente`; any other sentence drops it. A pending approval's "sì" is decided first (ADR-037), and slash and instant commands still come before both modes.

## Consequences
- In Chat, "manda una mail a Marco" is not done but proposed: the most literal reading of "otherwise one LLM call". A read-only tool round in Chat stays possible later.
- `respond.py` shares the reply tail (`_finish`) between the engine and Chat.
- **Tests**: `tests/desktop/test_desktop_chat_mode.py` (rules both ways, Windows and Fedora paths, yes/no words, the two-minute and per-conversation proposal, one call with only `serve_agente`, the saved turn and its cost, the model's proposal, an invented tool, "sì" with attachments and for that request only, "no" without a new proposal, a dropped proposal, the budget, voice, agent mode unchanged, instant commands first, the `mode` field).

## The Nucleo (PR 7)
- Next to "+" in the dock, the **agent switch** (`AgentSwitch.tsx`): off is Chat, on is the agents. Every command sends its `mode`. **Chat is the default** of a new window; the choice stays in this browser (`aehub.nucleo.agent`). Ctrl+Shift+A (Cmd+Shift+A on a Mac) switches it wherever the focus is.
- A Chat reply with `agent_proposal` (now the reason **in words**, as in the question, never its key) shows a card above the bar with "Usa gli agenti" / "Rispondi tu" ("Use the agents" / "Just answer"). A click sends those words, which the engine already reads as yes and no; typing anything else also closes the card.
- The browser suites that test the agents' work (`tests/desktop/test_desktop_*`) switch the agents on in their window (`AGENT_ON` in `desktop_harness.py`).
- **Tests**: `frontend/tests/agentSwitch.test.tsx`, and `tests/desktop/test_desktop_agent_switch.py` with the real engine and Chromium, Italian at 360 px and English at 1280 px: Chat by default with only `serve_agente` offered and no Critic, the proposal with no model call and its buttons inside a narrow window, yes runs the agents and the Critic for that request, no answers in Chat, Ctrl+Shift+A remembered after a reload.
