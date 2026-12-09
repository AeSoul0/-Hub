# ADR-032: Pydantic AI as the model layer (P1)

## Status
**Accepted** (2026-11-24, roadmap milestone P1, before R1 and `v1.0.0`)

## Context
- **Two adapters:** the engine talks to models with the `openai` SDK (`AsyncOpenAI`), through:
  - `openai_adapter.py`, for OpenAI's Responses API;
  - `chat_completions_adapter.py`, for Chat Completions, used by OpenRouter and the local servers.
- **Dead code:**
  - `groq_adapter.py` is a fake that always answers the same sentence;
  - `langchain_adapter.py` is a legacy adapter.

  No production path uses them.
- **One more native provider means one more adapter to write:** for example Anthropic, Gemini or Groq. And each provider counts tokens its own way.
- **LiteLLM is not used** (the user's decision of 2026-11-24). Versions 1.82.7 and 1.82.8 were compromised on PyPI in March 2026. Pydantic AI has a `litellm` provider, but it is not used here.

## Decision
**Option A: Pydantic AI only as the model layer.**

1. **A single adapter,** `adapters/pydantic_ai_adapter.py`. `PydanticAIAdapter.generate(context)` makes **one request** to the model with `pydantic_ai.direct.model_request`, then returns:
   - the text;
   - the tool calls, as `ToolProposal`;
   - `usage` (input and output tokens);
   - `response_id`.
2. **Pydantic AI runs no tool.** `model_request` has no loop: it gets the tool definitions (`ToolDefinition`) only so the model can propose them, and returns the calls as `ToolCallPart`. The loop stays A.U.R.O.R.A.'s and every tool goes through the Tool Gateway: policy, guardrails, schema, approvals, budget and audit.
3. **The input is rebuilt from the durable context on every turn**, as before. Building the input becomes a provider-neutral module (`agent_engine/model_input.py`):
   - task and the Critic's corrections;
   - the Context Manager's blocks;
   - the tool observations, each preceded by the call that produced it;
   - the notice about untrusted content.

   So switching provider mid-run still re-runs no tool.
4. **Providers:** `openai` (Responses API), `openrouter`, `local` (Ollama, LM Studio), and the new `groq`, `anthropic` and `google` (Gemini).
   - Each uses its Pydantic AI model:
     - `OpenAIResponsesModel` for OpenAI;
     - `OpenAIChatModel` for OpenRouter and the local server, on their address, as before. `OpenRouterModel` refuses names without the vendor prefix, which OpenRouter accepts, for example `openrouter/auto`;
     - `GroqModel`, `AnthropicModel` and `GoogleModel` for the other three.
   - Keys stay in the keyring, or in the environment: `GROQ_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`.
   - A new provider appears in the model editor only when it has its key.
5. **The rest of the engine does not change:**
   - routing by role;
   - `FailoverProvider` and circuit breakers;
   - a Critic different from the Implementer;
   - the Agent Budget, which gets Pydantic AI's `usage` as it got the SDK's.
6. **Dependencies:**
   - `pydantic-ai-slim[openai,groq,anthropic,google]==2.66.0`: pinned, the newest at least two weeks old; only the extras of the providers used, to keep the desktop install light;
   - the `pydantic` minimum goes up to `>=2.12`, because Pydantic AI 2 needs it;
   - the `openai` SDK (`>=3.50,<4`, as the `openai` extra wants) stays for Pydantic AI. In ÆHub's code it is imported in a single place, the adapter, which creates the client with key, address and timeout.

**Option B rejected** (Pydantic AI's `Agent` with deferred tools). There would be two loops to keep in step: approvals, resuming with the same `run_id`, Critic, budget and kill switch would have to hook into Pydantic AI's. And it would have to be shown, tool by tool, that nothing starts without the Gateway. With A that guarantee holds by construction.

## Consequences
- **Removed:** `openai_adapter.py`, `chat_completions_adapter.py`, `groq_adapter.py`, `langchain_adapter.py`, `tests/unit/test_langchain_adapter.py` and `tests/unit/test_openai_adapter.py`. In their place is `tests/unit/test_pydantic_ai_adapter.py`.
- **Engine tests:** approvals and resume, provider switch mid-run, circuit breakers and the others keep their assertions. Only the shared fakes change:
  - they used to imitate the `openai` SDK under the old adapters;
  - they now return real SDK objects (`Response`, `ChatCompletion`), which Pydantic AI reads like those from the network;
  - the recorded requests stay what the provider really receives.
- **Evals:** the evals' scripted model (`evaluation/scripted.py`) measures tokens on the same input as before, so the release gate compares like with like.
- **Schema:** no database change, so no Alembic revision.
- **Coverage:** the three new providers enter `docs/coverage/frontend-coverage.md`, in row 19 (models per role) and row 23 (keys).
