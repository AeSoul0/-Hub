# ADR-040: Streamed answers and voice sentence by sentence (N1)

## Status
**Accepted** (2026-11-26; Roadmap 2, item N1, asked by the user). Updated by ADR-079: the draft has a state, and the answer that no longer changes (`final`) is read sentence by sentence while it is written.

## Context
- **Before, the answer arrived all at once.** The model wrote it in full, the Critic checked it, the voice synthesised all of it. Only then did something appear and play.
- **On a long answer** the wait was many seconds with an empty chat. The real time does not change, but the wait weighs.
- **Two constraints to keep:**
  - the Critic always checks the answer;
  - the output filter (`OutputGuardrail`) removes what must not go out.

  Nothing unchecked must become the answer, nor be read aloud.

## Decision
1. **A draft while the model writes.**
   - The Nucleo sends commands with `delivery=live`. The orchestrator opens a `DraftStream` (`agent_engine/reply/streaming.py`) and the adapter asks for the answer streamed (`pydantic_ai.direct.model_request_stream`).
   - The text written so far goes on the workspace stream as `answer.delta`, at most every 80 ms.
   - In the Nucleo it appears as «draft · being checked», paler.
   - **When the draft is cleared** (`answer.reset`):
     - the turn ends with a tool call: that text was not the answer;
     - the Critic sends the answer back.
   - **Out of the draft:** the Critic and the subagents never write into it (`streaming_answer(None)`).
   - **Providers without streaming:** the request is made without it, and the result does not change.
2. **The answer stays the checked one.** When the Critic accepts, the request's answer, already through the filter, replaces the draft. It is the only one that stays in the chat and the only one heard.
3. **Voice sentence by sentence.**
   - With `delivery=live` the answer carries no audio (`speak: "sentences"`): the Nucleo splits it into pieces (`splitSentences`):
     - whole sentences;
     - under 40 characters, joined to the next sentence;
     - over 280 characters, cut at a comma.
   - **How it is read:**
     - each piece is asked from `/api/voice/speak`;
     - the next piece is prepared while the previous one plays (`speakInSentences`);
     - a new answer stops the voice of the old one.
   - **Long answers:** the request carries `reply_chars`, the length of the whole answer. Over the cloud limit (2,500 characters) Piper speaks, as before.
   - The answer of a run resumed after an approval is read this way too.

## Consequences
- **Tested in the real app,** with a fake OpenAI-compatible model that writes a word every 120 ms and a Critic that answers in 0.8 s:
  - the draft appears 2.3 s after sending;
  - the checked answer arrives after 5.8 s.

  Before, the chat stayed empty for 5.8 s.
- **Voice:** the first sound comes after synthesising the first sentence, not the whole answer. The voice still starts after the Critic: reading the draft would bypass the check and the filter.
- **Tests:**
  - `tests/agent_engine/test_streaming.py`: adapter with a streaming model, reset on a tool call, providers without streaming, Critic and subagents out of the draft, `delivery`, Piper for long answers;
  - `frontend/tests/streaming.test.tsx`: sentence splitting, the voice queue, the draft in the Nucleo.

## Alternatives considered
- **Reading the draft aloud:** the first word would come sooner, but unchecked text would be heard, including what the filter would have removed. Rejected.
- **SpaceXAI over WebSocket:** postponed. From here the API cannot be reached to try it, and the voice sentence by sentence already gives nearly all the gain.
- **Audio streamed on the event stream:** more complex, and `/api/voice/speak` per sentence already works with every engine, the Piper fallback included.
