# ADR-087: Token savings, context self-management and written answers

## Status
**Accepted** (2026-12-04). Requested by the owner: "maximum token savings with maximum precision" for Aurora, with the principles of RTK for tool output, of caveman for the model's writing, smart reasoning effort, a context that manages itself at 60% of each model's window, and a voice switch in the Nucleo with written answers that stream like a chat.

## Context

Where Aurora's tokens went before this ADR:

| Where | What happened | Cost |
|---|---|---|
| Every turn of a run | The tools, the instructions and the conversation so far were sent again at full price | The largest share of input tokens |
| Tool and terminal output | Colour codes, progress bars redrawn with `\r`, repeated warnings and long logs reached the model as they were, cut only at their start and end | Thousands of tokens per install or test run, and a failure in the middle of a long log could be cut out |
| The model's writing | No rule on length: preambles, restated requests, closing offers | Output tokens, the dearest kind |
| Reasoning effort | One global level for every role and step (ADR-079) | A triage call thought as hard as a hard step |
| Context window | A fixed budget of 88k tokens, whatever the model; the conversation was summarized only after 30 runs | A small local model (8–32k) could be sent more than it can read |
| Voice | Every answer carried a spoken version (`<spoken>` block or a fast-worker call) and audio | Wasted when the user only reads |

The external projects the owner pointed to were checked first:

| Project | Licence | What we take | What we leave |
|---|---|---|---|
| RTK (`rtk-ai/rtk`) | CLI Apache-2.0; engine and proxy BUSL-1.1 | The principles: strip noise, fold repeats, keep failures, "never worse", say where the whole output is | The binary and the proxy: a Rust tool in front of every command, a licence that is not open for the engine, and a second process on a 7.7 GB PC |
| caveman (`JuliusBrussee/caveman`) | Apache-2.0 | The principles: answer first, exact payload, full sentences where brevity is a risk | Its ~1,160 tokens of rules and its "ultra" modes: our own rules are ~117 tokens |
| ARES (arXiv 2603.07915) | Paper | The principle: the lowest effort that does each step well, higher when a step fails | Its router model (Qwen3-1.7B): our signals are the run's own |

## Decision

Seven parts, each deterministic, each with a switch, none of them a new model call.

```mermaid
flowchart TB
    subgraph Request["One model request"]
        direction TB
        S["Fixed instructions<br/>contract + app + writing rules<br/>(+ spoken rule only with voice on)"]
        T["Tool definitions"]
        H["Conversation so far"]
        O["Tool results<br/>compacted: output_compactor"]
    end
    S --> C{{"Prompt cache<br/>(cache=True)"}}
    T --> C
    H --> C
    O --> CM["Context Manager<br/>budget ≤ 85% of the smallest window"]
    C --> M["Model<br/>effort: auto per role and step"]
    CM --> M
    M --> U["usage: input, output,<br/>cache read / write tokens"]
    U --> F{"peak fill ≥ 60%<br/>of the window?"}
    F -- "yes, when the run ends" --> K["Session compacted:<br/>last 3 runs whole, the rest one summary"]
    F -- no --> N["Nothing to do"]
```

### 1. Prompt cache

Every request asks Pydantic AI for `cache=True`. Pydantic AI places the cache points for Anthropic, OpenRouter (Anthropic and Gemini models) and OpenAI. Gemini and Groq cache on their own or not at all and ignore the setting.

Only the roles that loop over turns ask for it (architect, research, a plain worker). Triage, the fast worker and the Critic make one request per call, and the tools of a run change with every task (the skill index picks the best six), so not even the prefix is shared across commands: for them a cache write at 1.25× would never be read back (`ONE_SHOT_ROLES`, added after the review of 2026-12-04).

| | Before | After |
|---|---|---|
| Tools, instructions, earlier turns | Full input price on every turn | Read back at about 0.1× the input price |
| First write of the prefix | — | 1.25× the input price (Anthropic's 5-minute cache) |
| Pricing in ÆHub | `input_tokens × input price` | Cache reads at `CACHE_READ_SHARE = 0.1`, writes at `CACHE_WRITE_SHARE = 1.25`, the rest at full price |
| Run totals | input, output, total | Also `cache_read_tokens`, `cache_write_tokens` |

The system prompt stays the same on every turn of a run, so the cache is hit from the second turn on. `AEHUB_PROMPT_CACHE=off` turns it off (Settings → Engine).

### 2. Tool and terminal output: `output_compactor`

Every tool result in the Context Manager's recent window (L4) goes through `compact_output` before it is cut to its share:

| Step | Example |
|---|---|
| Colour and cursor codes go | `\x1b[32mOK\x1b[0m` → `OK` |
| A progress bar redrawn with `\r` keeps its last state | `10%\r55%\r100%` → `100%` |
| Trailing spaces and runs of blank lines go | |
| A line repeated three or more times in a row is written once | `WARNING: retry` ×6 → the line, then `[... the line above 5 more times]` |
| A long output keeps its first 40 lines, its last 40 lines, and every line in between that reports a problem, with the line before and after | A failure at line 200 of 400 reaches the model word for word |
| A marker says what was left out | `[... 155 lines omitted; the whole output stays in the run's record ...]` |
| Never worse | If the result is not shorter, the output goes as it was |

**Before any cut.** A tool output passes two caps before the Context Manager sees it: the post-execution guardrail (10,000 characters, after redacting secrets) and the tool's own `max_output` in the Tool Gateway (4,000 by default). Both used to keep only the start, so a failure in the middle of a long log never reached the model. Both now compact first and cut only what is still too long. The eval cases `compactor-keeps-the-failure`, `compactor-folds-repeated-lines` and `compactor-keeps-data-rows` (tool `run_build`) found this and guard it.

Data is never merged: only identical lines are folded, so CSV rows and tables that look alike stay whole. The durable run state keeps every observation unchanged; only the model's input is compacted.

Measured on the samples in `tests/unit/test_output_compactor.py` (tokens at ~4 characters each):

| Output | Before | After | Saved |
|---|---|---|---|
| `pip install` of 60 packages with progress bars and one error | 11,114 | 1,409 | 87% |
| 400 test results with one failure in the middle | 3,380 | 737 | 78% |
| 25 identical `npm WARN deprecated` lines | 519 | 36 | 93% |

### 3. Short writing: `style.py`

About 117 tokens of rules join the worker's fixed instructions, which are cached:

- the answer first; no preamble, no restated request, no filler, no closing offers;
- between tool calls, nothing or one short line;
- code, commands, paths, numbers, names, quotes and error messages exactly as they are;
- **plain full sentences** for safety warnings, actions that cannot be undone, steps whose order matters and questions to the user;
- the final answer complete but short, with markdown where it helps.

`AEHUB_TERSE_STYLE=off` (Settings → Engine) leaves the model's own way of writing.

### 4. Effort "auto"

`AEHUB_MODEL_EFFORT` gains the value `auto`. The role comes from the failover chain that answers (`FailoverProvider` passes `model_role`):

| Role | First try | The step came back* |
|---|---|---|
| triage | low | medium |
| fast_worker | low | medium |
| critic | medium | high |
| architect, research | medium | high |
| any other | medium | high |

\* The Critic sent the answer back (`feedback`), or the last tool call failed. One level up, never past `high`. Quick calls keep their own `low`. `auto` itself is never sent to a provider.

### 5. Context self-management: `context_window.py`

```mermaid
sequenceDiagram
    participant Run
    participant CM as Context Manager
    participant Model
    participant Limits as Run limits
    participant Memory
    Run->>CM: build the request
    CM->>CM: budget = min(AEHUB_CONTEXT_BUDGET, 85% of the smallest window)
    CM->>Model: request
    Model-->>Limits: usage.input_tokens
    Limits->>Limits: fill = input_tokens / window, keep the peak
    Note over Run: the task goes on; nothing is cut in the middle
    Run->>Memory: run accepted: store the episode
    alt peak fill ≥ AEHUB_CONTEXT_COMPACT_AT (0.60)
        Memory->>Memory: summarize every run of the session but the last 3
    else below
        Memory->>Memory: summarize only past 30 runs (as before, N3)
    end
```

| Part | Rule |
|---|---|
| Window of a model | The published size, matched by the start of the name (`claude-` 200k, `gpt-5` 400k, `gemini-` 1M, `grok-4` 256k, …); `AEHUB_MODEL_CONTEXT` (JSON) overrides or adds any; an unknown cloud model 128k; an unknown model of the local server 32,768 |
| Budget of one request | `min(AEHUB_CONTEXT_BUDGET, 0.85 × the smallest window)` among the architect, research, fast_worker and critic chains: a chain can fail over to its smallest model in the middle of a run. Triage does not count |
| Fill | `input_tokens / window` from the provider's own count, not an estimate; the peak is kept in the run's usage as `peak_context_fill` |
| Compaction | When the run ends, never in the middle. With a peak at or above `AEHUB_CONTEXT_COMPACT_AT` (default 0.60, range 0.30–0.95, Settings → Engine), every run of the session except the newest three becomes one summary (`- task -> result` per run), with no model call. The last three stay whole, so a follow-up still knows what came before |
| Safety net | Inside a run the Context Manager still keeps every request in its budget (State Snapshot, ADR M6) |

`runtime.py` is unchanged, as the owner asked: the fill is recorded in `runtime_limits.py`, passed on in `runtime_critic.py`, and the compaction happens in `runtime_state.py` and `memory/store.py`.

For a local server, the window is the server's setting, not the model's maximum: set `AEHUB_MODEL_CONTEXT` to it (Ollama: `OLLAMA_CONTEXT_LENGTH`). `scripts/codespace.sh` does it for the Codespace: it starts Ollama with an 8,192-token window and sets `AEHUB_MODEL_CONTEXT` to the same value for its two models, unless one is already set.

### 6. The voice switch and written answers

A speaker button beside the microphone in the Nucleo's dock. It is remembered in the browser (`localStorage`).

| | Voice on | Voice off |
|---|---|---|
| Engine loop | The same | The same |
| Request | `/ask` | `/ask` with `output=text` |
| Spoken rule in the instructions | Yes (~46 tokens) | No |
| `<spoken>` block written by the model | When the answer is long | Never: fewer output tokens |
| Fast-worker spoken version (`voice_version`) | When the answer has none | Never: one model call fewer |
| Sentences said while written (`answer.speak`) | Yes | No |
| Audio (TTS) | Yes | No |
| What the conversation shows | The spoken version, plain text | The **whole answer**, formatted (headings, lists, tables, code) |
| Microphone, wake word, barge-in | Active | Resting |

The reply carries `written: true` and the whole answer in `transcription`. The live `answer.final` of a written reply carries no `speak`. Switching off while an answer is spoken stops it at once.

Markdown is shown with `react-markdown` and `remark-gfm`. Raw HTML is never rendered, unsafe link schemes are dropped, and links open in a new tab with `rel="noopener noreferrer"`. Document citations stay clickable chips (`CitedText`, F6).

### 7. Streaming like a chat

With the voice off, the draft of the answer (`answer.delta`, every 80 ms) is shown formatted as it arrives, with a blinking cursor. `useSmoothText` spreads each piece over the next animation frames: an eighth of what is left per frame, at least one character. It catches up within about eight frames, so the text never lags behind the model. A text that is not a continuation (the Critic sent it back) shows at once, and so does everything with reduced motion.

## Consequences

| Area | Effect |
|---|---|
| Cost | Repeated input at ~0.1×, tool output 78–93% smaller on noisy logs, fewer output tokens, no spoken version or audio when the voice is off |
| Precision | Failures and their neighbours always reach the model; exact payload kept; reasoning goes up where a step came back |
| Small local models | Never sent more than 85% of their window |
| Long conversations | Compacted as soon as a task fills 60% of the window, not after 30 runs |
| Evals | Unchanged: the scripted evals do not depend on prompt text, effort or caching |
| Dependencies | `react-markdown` and `remark-gfm` in the frontend |

## Measured in the Control Plane

`GET /api/runs/stats` carries an `efficiency` block, shown on Control Plane → RUNS → EFFICIENCY (added after the review of 2026-12-04):

| Figure | From |
|---|---|
| Cache hit ratio | Cache-read tokens over input tokens, per model call |
| Money saved by the cache | Reads × input price × 0.9, minus writes × input price × 0.25, per call and model |
| Context fill | Average and highest `peak_context_fill` of the runs |
| Conversations compacted | Runs whose peak reached `AEHUB_CONTEXT_COMPACT_AT` |
| Accepted at the first answer | Completed runs the Critic accepted on attempt 1, split into short tasks and long ones (6 model calls or more, `LONG_RUN_CALLS`), with whether the terse style is on. Amber when long tasks fall more than 20 points below short ones |

The last row answers the terse style's open question: the rule «between tool calls: nothing, or one line» is the most subjective of this ADR, and a long chain of calls is where a terser context could cost quality. If long tasks need the Critic's retries more often with the style on than off, the style gets a per-role override; until then it stays as it is.

The savings of the output compactor and of the short writing are not in it: what the model would have read or written without them is not known at run time. Their effect is measured on fixed samples (the table above) and shows in the token totals.

## Settings

| Variable | Default | Where |
|---|---|---|
| `AEHUB_PROMPT_CACHE` | `on` | Settings → Engine |
| `AEHUB_TERSE_STYLE` | `on` | Settings → Engine |
| `AEHUB_MODEL_EFFORT` | empty (each model's own); `auto` new | Settings → Models |
| `AEHUB_CONTEXT_COMPACT_AT` | `0.6` | Settings → Engine |
| `AEHUB_MODEL_CONTEXT` | none | Settings → Engine (JSON); a model of the run chains whose window is a guess is named by the configuration check (`window_unknown`) |

## Tests

| File | What it shows |
|---|---|
| `tests/unit/test_output_compactor.py` | Noise removed, repeats folded, failures kept, never worse, data rows never merged, measured savings |
| `tests/unit/test_model_effort.py` | Cache requested unless off; `auto` per role, one level up on a step that came back |
| `tests/agent_engine/test_budget_killswitch.py` | Cached input priced at its own rate, never negative |
| `tests/agent_engine/test_context_window.py` | Windows by name and override, threshold range, budget bounded by the smallest model, compaction after a run past 60% and not below |
| `tests/agent_engine/test_interface.py` | Writing rules in the fixed instructions, off with the setting |
| `tests/agent_engine/test_text_output.py` | Voice off: no spoken rule, no live voice, no `voice_version`, no audio, the whole answer `written` |
| `frontend/tests/writtenAnswers.test.tsx` | The switch, `output=text`, the formatted draft with cursor, the formatted answer, nothing spoken, no raw HTML, the smooth draft |
