"""
@file backend/app/agent_engine/image_input.py
@description Whether a model reads images (roadmap point 4b): yes, no, or
unknown, only from what the provider or ÆHub's own adapter says.

ÆHub turns every document into text before a model sees it (PDF, Office,
text files: `agents/command/attachments.py`), so images are the one kind of
attachment that depends on the model. The answer comes from:

- the adapters that cannot pass an image on: Vibe and the Gemini plan take
  text only in their headless mode and name the image instead (ADR-101,
  ADR-102): no;
- Claude Code, which passes images as image blocks (ADR-100): yes;
- the provider's own model list, where it says so: OpenRouter's
  `architecture.input_modalities`, Mistral's `capabilities.vision`
  (`catalog.py`);
- nothing else: every other model is unknown (None), never guessed from its
  name.

`model_reads_images` is used twice: the Nucleo warns before sending an image
to a model that cannot read it, and the adapter replaces such an image with
its name, so the provider does not refuse the whole request.
"""

from __future__ import annotations

import logging
from typing import Optional

from app.agent_engine.catalog import CatalogUnavailable, cached_models, provider_models

logger = logging.getLogger(__name__)

# The adapters' own answer, whatever the model.
_ADAPTERS = {"claude_code": True, "vibe": False, "gemini_plan": False}
# The providers whose model list says whether a model reads images.
_LISTED = ("openrouter", "mistral")


def model_reads_images(provider: str, model: str, ask: bool = False) -> Optional[bool]:
    """
    True or False when the adapter or the provider says so, else None.
    `ask` lets this call the provider's model list when it is not cached
    (the Nucleo's check); without it only the cache is read (a model turn
    never waits for a model list).
    """
    if provider in _ADAPTERS:
        return _ADAPTERS[provider]
    if provider not in _LISTED:
        return None
    try:
        models = provider_models(provider) if ask else cached_models(provider)
    except CatalogUnavailable as exc:
        logger.info("The model list of %s is not available: %s", provider, exc)
        return None
    for entry in models or []:
        if entry.get("id") == model:
            images = entry.get("images")
            return images if isinstance(images, bool) else None
    return None


__all__ = ["model_reads_images"]
