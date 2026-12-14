# ADR-079: Voice states and model effort

## Status
**Accepted** (2026-12-03; requested by the user after Z10). It updates ADR-040 (item 3 and "Alternatives considered"). ADR-087 adds the effort `auto` and the voice switch.

## Context
- **The voice started late.** With ADR-040 something was heard only after the whole answer and the Critic, because reading the draft would have voiced unchecked text. With the target of 2 s to the first word, the first sentence must be read while the answer is still being written.
- **Not all text has the same value.** The Architect's reasoning will change. An answer the Critic will check can come back. The answer to a simple question, with no tool that changes anything, will not change any more: for these the Critic is already skipped (`AEHUB_CRITIC_SIMPLE`, PR #159).
- **A report of agents was voiced** as its first sentence plus "the rest is in the run's history", when the model had written no spoken version.
- **Model effort** could not be chosen: each model reasoned as much as it liked.

## Decision

### 1. Three states for the text
Shown with an English label beside the draft in the Nucleo:

| State | Meaning |
|---|---|
| `processing` | The Architect's work: reasoning that will change |
| `refining` | An answer the Critic will check, or is checking, and may send back. The Critic does not write into the draft, but while it works the state is `refining` |
| `final` | An answer that will not change: the Critic will skip it (simple question, triage or fast worker role, no tool that changes anything, trusted context) or has just accepted it |

The runtime decides the state before each model turn (`_draft_state`). The draft carries it in every `answer.delta` and announces it with `answer.state` when it changes.

### 2. Only `final` text is spoken, sentence by sentence while it is written (`DraftStream._speak`)

```mermaid
sequenceDiagram
    participant M as Model
    participant D as DraftStream
    participant G as OutputGuardrail
    participant N as Nucleo
    M->>D: text so far (state final)
    D->>G: each finished sentence
    G-->>D: checked, markdown removed
    D->>N: answer.speak (sentence, index)
    N->>N: synthesize at once, play after the previous one
    M->>D: code, a list, a table, or past 1,500 characters
    D->>N: answer.hush (the spoken version comes at the end)
    M->>D: a tool call instead
    D->>N: answer.reset (the voice stops with the draft)
```

- The last sentence, with no final full stop, goes when the model ends.
- If the whole answer was said this way, the final reply carries `spoken_live: true` and the Nucleo does not repeat it.
- ADR-040's rule stays: nothing is heard that the planned check has not seen. These answers never go to the Critic by choice (PR #159), and the output filter checks each sentence before it goes.

### 3. An agents' report is heard in its spoken version
- If the model wrote the `<spoken>` block, that is used: it is already a spoken version, written with the answer and checked by the Critic (`SPOKEN_MISMATCH`).
- If not, and the report cannot be read as it is, **the fast worker rewrites it** (`voice_version`) in one to three short sentences, with no markdown, in the user's language. The result goes through the output filter.
- If the fast worker does not answer within 6 s, or fails or writes too much, the old rule stays (the first sentence and "the rest is in the history").

### 4. Instant voice commands answer "Done: …"
- A short call to the fast worker (`done_line`) describes what was done.
- If it does not answer within 1.5 s, or does not start with "Done:", the command's fixed sentence is used, as before.
- Typed commands stay immediate, with their fixed sentence.

### 5. Model effort (SETTINGS → Models, `AEHUB_MODEL_EFFORT`)
- Levels **low · medium · high · xhigh · max**; empty means each model's default. ADR-087 adds **auto**: the lowest that does each step well, per role, one level up when a step comes back.
- It goes with every request as Pydantic AI's `thinking` setting, which writes it in each provider's own form. A level a model lacks becomes the nearest it has. A model that does not reason gets nothing.
- Quick calls (spoken version, "Done: …") always use `low`.
- **OpenRouter** now uses Pydantic AI's OpenRouter model, which sends the effort as OpenRouter wants it (`reasoning: {effort}`). Names with no vendor (for example `auto`) stay on plain Chat Completions.

**What really reaches each provider.** The HTTP body sent was read with a fake transport (`tests/unit/test_model_effort.py`):

| Provider | Field | Values |
|---|---|---|
| OpenAI | `reasoning.effort` | low…xhigh (max → xhigh) |
| OpenRouter | `reasoning: {effort, enabled}` | low…max (OpenRouter fits max to the model) |
| Anthropic (Opus 4.8) | `output_config.effort` + `thinking: adaptive` | low…max |
| Anthropic (Sonnet/Haiku 4.5) | `thinking.budget_tokens` | 2,048…32,768 tokens |
| Gemini 3 | `thinkingConfig.thinking_level` | LOW, HIGH… |
| Groq (gpt-oss) | `reasoning_effort` | low, medium, high (xhigh and max → high) |
| Local (Ollama, LM Studio) | nothing | the model uses its default |

The accepted values match those of the installed SDKs, which derive them from the API specifications: OpenAI `ReasoningEffort`, Anthropic `OutputConfigParam.effort`, Groq `reasoning_effort`, Gemini `ThinkingLevel`. The providers' documentation pages were not reachable from the development container. **For the local server** there is no common, verified field, so nothing is sent.

## Consequences
- **Time to the first word:** in a test, a fake model writing for 0.6 s starts the first sentence after about 0.1 s, instead of once the answer is finished and checked. The rest of the time is the synthesis of the first sentence: Piper locally, or the cloud voice.
- **A new cost:** a report with no spoken version costs one fast-worker call, and an instant voice command another. Both use `low` and are time-limited.
- **A sentence can be heard twice:** if an answer read live turns into code or a list after its first sentence, the voice stops and at the end the spoken version is heard, which may repeat that sentence.
- **Tests:** `tests/agent_engine/test_voice_states.py` (states, voice sentence by sentence, output filter, stopping, spoken version, "Done: …", time to the first sentence); `tests/unit/test_model_effort.py` (the setting and each provider's HTTP body); `frontend/tests/voiceStates.test.tsx` (the state label, the live voice in the right order, no repetition, stopping).

## Amendment (1.0.3): the spoken Nucleo shows no draft, and no link is said
- **With the voice on** the draft's text never shows in the conversation, in any state: Aurora says the answer and the text arrives with it. While the Critic checks an answer (`refining`) the Nucleo shows only "ÆHub · refining"; otherwise the command's "working" line stays. With the voice off (written answers, ADR-087) the draft and its state tag show as before.
- **Links are never read aloud.** The voice keeps the label of a Markdown link and drops every address (`backend/app/voice/links.py`, applied in `speak()` and to each live sentence; `frontend/src/lib/nucleo/links.ts` before the reply is split into pieces). A sentence that was only a link says nothing, and an address with `=` no longer makes a plain answer "not speakable". The conversation keeps each address whole and shows it as a link that opens in the system browser.
- **Tests:** `tests/desktop/test_desktop_spoken_refining.py` (the static export in Chromium), `tests/agent_engine/test_voice_links.py`, `frontend/tests/links.test.tsx`, `frontend/tests/voiceStates.test.tsx`, `frontend/tests/streaming.test.tsx`.

## Alternatives considered

| Alternative | Why not |
|---|---|
| Read the draft of every answer | Text the Critic may still send back would be heard. Still rejected, as in ADR-040: only what the Critic would not check anyway is read live |
| The fast worker always rewrites the report, even with `<spoken>` | One more call for every command, and its version would not go through the Critic. Used only when missing |
| An effort per role | Finer, but one choice is clearer. Added later as `auto` (ADR-087), which picks per role and step |
