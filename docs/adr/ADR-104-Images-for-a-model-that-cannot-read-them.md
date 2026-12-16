# ADR-104: Images for a model that cannot read them

## Status
**Accepted** (2026-12-15). Roadmap point 4b: warn before sending when the chosen model cannot read a type of file.

## Context
- ÆHub turns every document into text before a model sees it (PDF, Office, text files: `agents/command/attachments.py`). Images are the one kind of attachment that depends on the model.
- An image sent to a model that cannot read it makes many providers refuse the whole request; Vibe and the Gemini plan cannot pass images on in their headless modes and already name them (ADR-101, ADR-102).
- Which model answers is known before sending: the role comes from triage on the text without a model call (`routing.triage_role`), the model is the first of that role's chain.
- The roadmap's rule: never invent data. A model's name says nothing reliable about what it reads.

## Decision
- `model_reads_images(provider, model)` (`app/agent_engine/image_input.py`) answers True, False or None, only from: the adapters (Claude Code passes images; Vibe and the Gemini plan do not), and the providers' own model lists, where they say it (OpenRouter `architecture.input_modalities`, Mistral `capabilities.vision`). Everything else is None. The model list of the role editor carries the same `images` field. Mistral's list follows `MISTRAL_BASE_URL`, like its runs.
- `POST /api/orchestrator/route {text, role}` answers `{role, model, images}`. The Nucleo asks it when a message has an image, after the text settles (400 ms), and shows a warning above the field only for `images: false`, naming the model and where to change it. Unknown shows nothing.
- A model turn reads only the cached model list (it never waits for one); for a model known not to read images the adapter sends the image's name and a line saying the model cannot see it, instead of the image.

## Consequences
- No refused request for an image on a model known not to read it; the owner knows before sending.
- Models no provider describes (OpenAI, Anthropic, Google, Groq, local servers) stay unknown: no warning, the image is sent as before. When point 8 brings a public model list, it can fill this in.
- **Tests**: `tests/agent_engine/test_image_input.py`, `frontend/tests/imageReader.test.tsx`, `tests/desktop/test_desktop_image_reader.py` (real engine and PostgreSQL, a Mistral server played by the test, Italian at 360 px and English at 1280 px).
