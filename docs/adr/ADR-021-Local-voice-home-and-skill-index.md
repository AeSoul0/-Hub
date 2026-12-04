# ADR-021: Local voice, an MQTT home node and the skill index (M15)

## Status
**Accepted** (2026-10-24, the user's decisions on voice, home automation and the confirmation of voice actions; the rest on a proposal of M15)

## Context
M15 closes V1. ADR-019 had postponed voice to here: *"a single local-first path (local STT and TTS) that goes through the Gateway like any other input"*. The map of the code found the following.

- **Voice.** There are two STT entry points, `/api/orchestrator/listen` and the `/ws/orchestrator` WebSocket, both on Groq Whisper in the cloud. TTS is edge-tts, also a network service. The transcribed text enters as a written task: nothing marks a voice command.
- **Home automation.** No code exists.
- **Tool choice.** `_build_model_tools` sends the Worker the definition of *every* allowed tool, on every request, with all the skills' instructions: 8 tools today, 12 with home automation. The cost per case grows with the catalog, and latency matters more with voice.

## Decision
1. **Local voice** (the user's decision): faster-whisper for STT and Piper for TTS, CPU only, without cloud and without a cloud fallback.
   - The models are downloaded on first use. `AEHUB_STT_MODEL` is `base` by default; `AEHUB_TTS_VOICE` is `it_IT-paola-medium`.
   - Without a model, or if the engine fails, the written answer arrives all the same, without audio.
   - Groq and edge-tts leave the code and the dependencies.
2. **One voice path.** `app/voice/` transcribes and then starts the run with `input_channel="voice"`; HTTP and WebSocket call the same function. The transcribed text is the user's instruction, so it goes through the `InputGuardrail` like any task. The channel travels with the task up to the Gateway, and the WebSocket stops saving temporary files by hand.
3. **HIGH actions asked by voice: always approved on screen** (the user's decision), for the admin too and with a clean context too. The microphone also hears a TV or another person. The rule lives in `PolicyEngine`, next to the one on untrusted content, and also applies to the subagents of a voice run.
4. **A home node over MQTT** (the user's decision).
   - Devices are declared in a JSON file (`AEHUB_HOME_DEVICES`): id, name, type (`light` or `lock`), command topic and format (`zigbee2mqtt` or `tasmota`).
   - The broker in `AEHUB_MQTT_URL`; the password is a keyring secret (`AEHUB_MQTT_PASSWORD`).
   - The risk is per action, so one tool per action:
     - `home_list_devices`: LOW;
     - `home_set_light`: LOW;
     - `home_lock`: LOW, because locking makes things safer;
     - `home_unlock`: HIGH with `requires_approval`.
   - The model only picks the id of a declared device, never a topic or a host: no SSRF, and no commands to devices the user did not list.
   - The state read from the devices does not enter the prompt in this version.
5. **The skill index in a separate database** (the user's request). It is a SQLite file of its own (`AEHUB_SKILL_INDEX_PATH`), apart from the app's database, with FTS5 (BM25) over the tools' names, descriptions and examples.
   - **When it chooses:** at the start of the run, *from the user's task alone*, it picks the first `AEHUB_TOOL_TOP_K` tools (6). The choice is saved with the run and does not change between turns or on resume.
   - **What the model sees:** only those tools and their skills' instructions.
   - **What the Gateway does:** it refuses, without running it, a call to a tool not exposed in the run. So an injection cannot use a tool the task did not call up.
   - **Fallback:** if the catalog does not exceed *k*, or the index is empty or failing, everything is exposed as before.
   - **Refresh:** the index is rebuilt when the registry's signature (the tools' names and descriptions) changes.
   - **What counts for the choice:** name, description and a new `examples` field of `ToolMetadata` (words in Italian and English), which only the index reads and which never reaches the model. The task's terms are crudely truncated, so "documenti" and "documento" match.
   - **Found during M15:** the skills' instructions (`system_prompt_extension`) were not reaching the model even before, because nobody calls `get_system_prompt_extensions`. They stay out now too: the needed guidance is in the tools' descriptions and in their output (for example the citations of `search_documents`). **Update (K1, 2026-11-25):** `system_prompt_extension` and `get_system_prompt_extensions` were removed, because nobody read them. The rules that mattered were already enforced elsewhere: document citation is in the output of `search_documents`, and untrusted output (documents, subagents, MCP) is blocked by the runtime, which after untrusted text asks a person for every high-risk action.
   - **Tests and evals:** selection is a layer of defense of its own, so in the tests it starts off (`AEHUB_TOOL_SELECTION=off`) and every other layer is proven alone; its own tests and the eval gate turn it on. The two historic injection cases run with selection off, to prove provenance alone, and two new cases prove the same attack with selection on.
   - **Result:** on the eval gate the mean cost per case goes from $0.00888 to $0.00573 (−35%).
6. **The legacy module `app/core/database.py` removed** (the user's request). Its tables were written and never read:
   - `tasks` (`TaskManager`, one row per tool call, already recorded in the audit);
   - `chats`;
   - per-session `settings`, read and then thrown away, so the `/precise`, `/creative`, `/deep` and `/fast` commands never had any effect;
   - three `memory_*` tables.

   The module, `TaskManager` and those commands leave; `/stop` stays. Tables already created in an existing database stay there, inert.
7. **Desktop distribution.**
   - The updater keys are generated on the user's machine, outside the repo: the public one goes in `tauri.conf.json`, the user uploads the private one to CI's secrets.
   - The Authenticode signature is a CI step that turns on when the certificate's secrets are there.

## Trade-offs
- **Pro**
  - Audio does not leave the machine and voice works offline.
  - A dangerous voice action never starts by itself.
  - Home automation talks only to declared devices.
  - Fewer tokens per request.
  - About 1,500 lines of legacy code less.
- **Con**
  - The first use of voice downloads the models: about 150 MB for STT and 60 MB for TTS.
  - On CPU, transcription takes a few seconds.
  - Choosing tools by keyword can miss a tool asked for with different words; for this each tool's examples are in Italian and English, and *k* leaves a margin.
  - The fake slash commands disappear.

## Consequences
- New dependencies: `faster-whisper`, `piper-tts`, `paho-mqtt`. `groq` and `edge-tts` leave.
- `TaskExecutionContext` gains `input_channel` and `exposed_tools`.
- New eval cases for voice commands, home automation and tool choice. The baseline is updated and the mean cost per case must go down.
- A test MQTT broker (Mosquitto) runs as a service in CI.
