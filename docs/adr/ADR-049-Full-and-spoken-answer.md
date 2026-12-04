# ADR-049: The full answer and the spoken answer (Z2b)

## Status
**Accepted** (2026-11-30; Roadmap 3, item Z2b). First part: the full and the spoken answer (items 1–7). Second part: the voice while working (item 8). ADR-087 adds the voice switch: with the voice off, none of this runs and the whole answer is shown, formatted.

## Context
- A run had one answer: the text the Critic accepted. It was the run's result, it showed in the Nucleo's conversation, and the voice read all of it.
- For a simple question ("who are you?") that was fine. For a calculation, code, a table or a list of steps it was not: the voice read symbols and formulas, and the conversation filled with technical text.
- The owner decided (Roadmap 3, Z2b):
  - the model doing the work also writes the spoken version, **in the same call**, with no extra model and no extra wait;
  - the spoken version is the conversation's and the one the voice reads;
  - the full answer, with every step, stays in the run's history (RUNS page, the run's detail);
  - how much shorter it is depends on the request: for "who are you?" the two are the same;
  - if the spoken version is missing, the first sentence is said, then "the rest is in the run's history";
  - the Critic checks that the spoken version agrees with the full one.

## Decision

```mermaid
flowchart TD
    W[Worker's final answer] --> B{"Has a &lt;spoken&gt; block?"}
    B -- yes --> C[Critic: does the block agree with the rest?]
    C -- "no: RETRY, SPOKEN_MISMATCH" --> W
    C -- yes --> S1[Spoken = the block]
    B -- no --> R{"≤ 400 characters, plain words?"}
    R -- yes --> S2[Spoken = the whole answer]
    R -- no --> S3["Spoken = first sentence +<br/>'The rest is in the run's history.'"]
    S1 & S2 & S3 --> N["Conversation and voice: the spoken version<br/>Run history: the full answer, without the block"]
```

1. **The format.**
   - When the final answer has code, formulas, tables or lists, or runs past three sentences, the worker ends it with `<spoken>…</spoken>`: one to three plain sentences with the outcome, in the user's language.
   - A short, conversational answer has no block and is said as it is.
   - The instruction (`SPOKEN_INSTRUCTION` in `app/agent_engine/reply/spoken.py`) is part of the worker's system prompt on every turn.
   - It is short on purpose: the first, longer version raised the evaluation's mean cost by 12.6%, over the release gate's allowed 10%. This one raises it by 8%.
2. **The Critic** gets the result with the block. A new rule tells it the block is read aloud: if it contradicts the rest or adds facts, the answer is `RETRY` with `SPOKEN_MISMATCH`.
3. **The runtime separates the two versions** when the run is accepted (`AgentRuntime._keep_spoken`).
   - The run's result is the full answer, without the block. That is what the history shows and what goes to episodic memory.
   - The spoken version stays in the run's state (`worker_context.spoken`).
   - For the command's own run, not a subagent's, the spoken version also goes to the orchestrator, in a `SpokenSlot` opened for each command (`collecting_spoken`), the same pattern as the draft (`streaming_answer`).
4. **The rule without a model** (`spoken_answer`), when the block is missing: a short answer (up to 400 characters) with no code, formulas, tables or lists is said whole; otherwise the first sentence is said, then "The rest is in the run's history." ("Il resto è nello storico della run." in Italian), in the interface's language.
5. **The command's reply.** `transcription` is the spoken version, cleaned for the voice as before; the audio, or the Nucleo's sentence-by-sentence reading, starts from it. The reply also carries `run_id` and `full_in_run`: true when the history says more than the conversation.
6. **The draft** the Nucleo shows while the model writes (ADR-040) is the full answer. It never shows the spoken block, not even the start of its tag (`visible_draft`).
7. **In the Nucleo.** Under an answer with `full_in_run` comes the link "Full answer, step by step, in the run's history", which opens `/control-plane/runs/view?id=…`. Reopening a conversation from HISTORY shows each turn's spoken version and the same link again (`GET /api/conversations/{id}`: `answer` is the spoken version, plus `full_in_run`). Runs saved before Z2b show their result, as before.
8. **The voice while working**, with no model (`frontend/src/lib/nucleo/progressVoice.ts`), only with the voice on:

   | Moment | What is said |
   |---|---|
   | Start | When a command the triage judges long arrives (`answer.class` with `guess: "long"`), the Nucleo says "Working on it." at once. A simple command says nothing: its answer comes soon |
   | In between | Only at the steps of a plan (ADR-047): when a step starts, "Step 2 of 4:" and the start of the step (at most 80 characters). Each step once; a one-step plan and a subagent's plan are not announced |
   | End | The answer itself, in its spoken version |
   | Priority | A progress line never interrupts what is being said; if the voice is busy, the line is skipped. The answer does interrupt a progress line |

## Consequences
- No extra call and no extra wait. The block costs a few tens of output tokens, only in long or technical answers; the Critic reads a few more lines of instructions.
- The Critic can send back a right answer with a wrong spoken version. On purpose: what is heard must be as true as what is read.
- A model that ignores the instruction breaks nothing: the rule of item 4 decides.
- Subagents may write the block: it is removed from their result and never reaches the user.
