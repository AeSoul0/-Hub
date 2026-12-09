# ADR-022: The Nucleo, the frontend home on the engine's live events (F1)

## Status
**Accepted** (2026-10-24, visual direction chosen by the user; first milestone of the frontend roadmap, F1)

## Context
With V1 finished in code, the `v1.0.0` tag waits for a frontend that controls at least 70–80% of the engine (the user's decision). The old home was made of demo widgets: weather, a music player, a text log and an orchestrator. It did not show what the engine was doing. The map of the code found the following.

- **Engine events.** `EventDispatcher` wrote every event of a run (`run.started`, `model.called`, `tool.proposed`, `tool.approval_required`, `run.completed`…) only to the JSONL flight recorder. Only `run.state` and the approval events arrived live.
- **Subagents.** `spawn_agent` announced neither the start nor the end of a subagent.
- **Microphone.** The home recorded audio but did not read its level. The spoken reply played through an `<audio>` element with no analysis.

## Decision
1. **The engine publishes every run event live.**
   - `EventDispatcher.dispatch` sends the event as `engine.event` on the session and workspace channels, besides the flight recorder.
   - The send is a background task with a 0.5 s timeout: it does not slow the run and does not stop it when the bus cannot be reached.
   - Outside an event loop nothing is sent.
2. **Subagents announce themselves.** `spawn_agent` emits `subagent.spawned` and `subagent.completed`, with the parent run and the role.
3. **The `/` home becomes the Nucleo**, behind the session check (direction chosen by the user; prototype in `docs/architecture/design/hud-prototype.html`).
   - **Sphere:** in the middle, a dotted sphere on a 2D canvas, inspired by `Jakubantalik/thinking-orbs` (MIT), one of the repositories the user starred. Each state moves it differently:
     - listening: a wave runs through it at the microphone's level;
     - reasoning: three orbits appear;
     - tool: a bright meridian scans it;
     - approval: it turns amber inside a dashed ring;
     - voice: it swells with the reply's level;
     - subagents: each one is a small moon.
   - **State priority:** first what the user is doing (listening, voice), then pending approvals, then the engine.
   - **Panels:** the conversation on the left, the engine events on the right. They grow by dragging their top edge, only vertically and up to 18 px from the top bar, or with the arrow keys; a double click restores the standard height. They can be hidden. Each time they open they have the standard height (the user's requests).
   - **Approvals:** the oldest pending one is decided from the Nucleo; the others stay on the Approvals page.
   - **Voice:** the microphone turns on with the button or the space bar and goes through `/api/orchestrator/listen` (ADR-021). The reply plays through an `AnalyserNode`, so the sphere follows the real voice.
   - **Resumed runs:** the reply of a run resumed after an approval arrives from `run.resumed`.
4. **Space theme and squircles** (the user's decisions).
   - **Theme:** always dark blue, with a three-layer starfield and a faint nebula behind every page.
   - **Squircle:** every rounded surface has `corner-shape: squircle`. Circles stay round; where the browser does not know the property, the normal radius stays.
   - **Fonts:** Oxanium, IBM Plex Sans and IBM Plex Mono, bundled from npm, so the app works offline.
5. **The demo widgets of the home are gone**, with the dependencies only they used: Zustand, Recharts, react-rnd, Radix, lucide and the Nunito and Quicksand fonts.

## Consequences
- CI tests the path on the real engine: in the desktop browser smoke test, the command starts from the Nucleo, `tool.approval_required` arrives live and the approval is given from the Nucleo.
- Live events carry the run's metadata: model, tokens, cost, tool name and risk, never the arguments. The arguments of a pending call come only from `/api/approvals`, as before.
- The Control Plane already takes colours, fonts and squircles from the global theme. Rewriting it in the Nucleo's style is F2's job.
- The reply of a resumed run is text only: the voice for that case comes with F3, together with the voice picker and ElevenLabs.
