"""
@file backend/app/agent_engine/catalog.py
@description The models each provider offers, for the role editor of the
Control Plane (F4). Suggestions only: any model name can still be typed, and
the routing is validated when it is saved.

- openrouter: GET https://openrouter.ai/api/v1/models. It includes prices
  (USD per token, turned into USD per 1M tokens like AEHUB_MODEL_PRICES) and
  keeps only the models that can call tools, which the agent needs.
  `architecture.input_modalities` says whether a model reads images.
- openai: GET https://api.openai.com/v1/models with the key; no prices.
- local: GET <AEHUB_LOCAL_BASE_URL>/models (Ollama, LM Studio, vLLM).
- groq: GET https://api.groq.com/openai/v1/models with the key (P1).
- anthropic: GET https://api.anthropic.com/v1/models, key in `x-api-key` (P1).
- google: GET the Gemini API models, key in `x-goog-api-key`; only the
  models that generate content (P1).
- mistral: GET https://api.mistral.ai/v1/models with the key (ADR-100);
  `capabilities.vision` says whether a model reads images.
- claude_code: the models Claude Code takes by name (ADR-100), no request.
- vibe: the one model Vibe is configured with (ADR-101), no request.

Each model has `images`: True or False where the provider says whether it
reads images, None where it does not (roadmap point 4b, image_input.py).

Answers are cached for CACHE_SECONDS per provider and address. The key is
sent only to its own provider and never returned.
"""

from __future__ import annotations

import math
import os
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.core.runtime_config import config_value

OPENROUTER_MODELS_URL = "https://openrouter.ai/api/v1/models"
OPENAI_MODELS_URL = "https://api.openai.com/v1/models"
LOCAL_BASE_URL = "http://localhost:11434/v1"
GROQ_MODELS_URL = "https://api.groq.com/openai/v1/models"
ANTHROPIC_MODELS_URL = "https://api.anthropic.com/v1/models?limit=1000"
GOOGLE_MODELS_URL = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000"
MISTRAL_MODELS_URL = "https://api.mistral.ai/v1/models"
ANTHROPIC_VERSION = "2023-06-01"

# Provider -> the variable holding its key and how the key is sent.
_KEYED: Dict[str, Tuple[str, str, Callable[[str], Dict[str, str]]]] = {
    "groq": ("GROQ_API_KEY", GROQ_MODELS_URL, lambda key: {"Authorization": f"Bearer {key}"}),
    "anthropic": (
        "ANTHROPIC_API_KEY",
        ANTHROPIC_MODELS_URL,
        lambda key: {"x-api-key": key, "anthropic-version": ANTHROPIC_VERSION},
    ),
    "google": ("GEMINI_API_KEY", GOOGLE_MODELS_URL, lambda key: {"x-goog-api-key": key}),
    "mistral": ("MISTRAL_API_KEY", MISTRAL_MODELS_URL, lambda key: {"Authorization": f"Bearer {key}"}),
}

TIMEOUT_SECONDS = 10.0
CACHE_SECONDS = 600
MAX_MODELS = 1000

# OpenAI lists embeddings, audio and image models too: only these can run
# the agent loop.
OPENAI_CHAT_PREFIXES = ("gpt-", "o1", "o3", "o4", "chatgpt-")

_cache: Dict[Tuple[str, str], Tuple[float, List[Dict[str, Any]]]] = {}
_cache_lock = threading.Lock()


class CatalogUnavailable(RuntimeError):
    pass


def _per_million(value: Any) -> Optional[float]:
    try:
        number = float(value) * 1_000_000
    except (TypeError, ValueError):
        return None

    if not math.isfinite(number) or number < 0:
        return None

    return round(number, 6)


def _get(url: str, key: Optional[str], headers: Optional[Dict[str, str]] = None) -> Any:
    import httpx

    if headers is None:
        headers = {"Authorization": f"Bearer {key}"} if key else {}

    try:
        response = httpx.get(url, headers=headers, timeout=TIMEOUT_SECONDS)
    except httpx.HTTPError as exc:
        raise CatalogUnavailable(f"{url} is not reachable: {exc.__class__.__name__}") from exc

    if response.status_code != 200:
        raise CatalogUnavailable(f"{url} answered {response.status_code}.")

    try:
        return response.json()
    except ValueError as exc:
        raise CatalogUnavailable(f"{url} did not answer with JSON.") from exc


def _openrouter(payload: Any) -> List[Dict[str, Any]]:
    models = []

    for item in (payload or {}).get("data") or []:
        if not isinstance(item, dict) or not item.get("id"):
            continue

        parameters = item.get("supported_parameters")
        if isinstance(parameters, list) and "tools" not in parameters:
            continue

        pricing = item.get("pricing")
        if not isinstance(pricing, dict):
            pricing = {}
        input_price = _per_million(pricing.get("prompt"))
        output_price = _per_million(pricing.get("completion"))
        architecture = item.get("architecture")
        modalities = architecture.get("input_modalities") if isinstance(architecture, dict) else None

        models.append(
            {
                "id": str(item["id"])[:200],
                "name": str(item.get("name") or item["id"])[:200],
                "context": item.get("context_length") if isinstance(item.get("context_length"), int) else None,
                "price": (
                    {"input": input_price, "output": output_price}
                    if input_price is not None and output_price is not None
                    else None
                ),
                "images": "image" in modalities if isinstance(modalities, list) else None,
            }
        )

    return models


def _plain(payload: Any, prefixes: Tuple[str, ...] = ()) -> List[Dict[str, Any]]:
    models = []

    for item in (payload or {}).get("data") or []:
        model_id = str(item.get("id") or "") if isinstance(item, dict) else ""

        if not model_id or (prefixes and not model_id.startswith(prefixes)):
            continue

        models.append({"id": model_id[:200], "name": model_id[:200], "context": None, "price": None, "images": None})

    return models


def _mistral(payload: Any) -> List[Dict[str, Any]]:
    """Mistral's chat models that can call tools, with their window."""
    models = []

    for item in (payload or {}).get("data") or []:
        if not isinstance(item, dict):
            continue
        capabilities = item.get("capabilities") or {}
        if not capabilities.get("completion_chat") or not capabilities.get("function_calling"):
            continue
        model_id = str(item.get("id") or "")
        if model_id:
            context = item.get("max_context_length")
            models.append(
                {
                    "id": model_id[:200],
                    "name": str(item.get("name") or model_id)[:200],
                    "context": int(context) if isinstance(context, int) else None,
                    "price": None,
                    "images": capabilities["vision"] if isinstance(capabilities.get("vision"), bool) else None,
                }
            )

    return models


# Claude Code takes these names and resolves them to the current model of
# each family; a full model id works too (ADR-100).
CLAUDE_CODE_MODELS = ("haiku", "opus", "sonnet")
# Vibe answers with the model its own configuration names; `vibe:default`
# names it in a role chain (ADR-101).
VIBE_MODELS = ("default",)
# The Gemini plan through Antigravity answers with the model its own
# configuration names (`gemini_plan:default`), or the one named, passed as
# `--model` for the turn (ADR-102).
GEMINI_PLAN_MODELS = ("default",)


def _google(payload: Any) -> List[Dict[str, Any]]:
    models = []

    for item in (payload or {}).get("models") or []:
        if not isinstance(item, dict) or "generateContent" not in (item.get("supportedGenerationMethods") or []):
            continue

        model_id = str(item.get("name") or "").removeprefix("models/")

        if model_id:
            models.append(
                {
                    "id": model_id[:200],
                    "name": str(item.get("displayName") or model_id)[:200],
                    "context": item.get("inputTokenLimit") if isinstance(item.get("inputTokenLimit"), int) else None,
                    "price": None,
                    "images": None,
                }
            )

    return models


def provider_models(provider: str) -> List[Dict[str, Any]]:
    """
    The models of `provider`, sorted by id. Raises CatalogUnavailable when
    the provider cannot be asked (no key, unreachable, error).
    """
    headers: Optional[Dict[str, str]] = None
    if provider == "claude_code":
        return [
            {"id": name, "name": name, "context": None, "price": None, "images": True} for name in CLAUDE_CODE_MODELS
        ]
    if provider == "vibe":
        return [{"id": name, "name": name, "context": None, "price": None, "images": False} for name in VIBE_MODELS]
    if provider == "gemini_plan":
        return [
            {"id": name, "name": name, "context": None, "price": None, "images": False} for name in GEMINI_PLAN_MODELS
        ]
    if provider == "openrouter":
        url, key = OPENROUTER_MODELS_URL, os.getenv("OPENROUTER_API_KEY") or None
    elif provider == "openai":
        key = os.getenv("OPENAI_API_KEY") or None
        if not key:
            raise CatalogUnavailable("OPENAI_API_KEY is not set.")
        url = OPENAI_MODELS_URL
    elif provider == "local":
        base = (config_value("AEHUB_LOCAL_BASE_URL") or LOCAL_BASE_URL).rstrip("/")
        url, key = f"{base}/models", os.getenv("AEHUB_LOCAL_API_KEY") or None
    elif provider in _KEYED:
        variable, url, keyed_headers = _KEYED[provider]
        if provider == "mistral" and os.getenv("MISTRAL_BASE_URL"):
            # The same server the runs use (ADR-100).
            url = f"{os.environ['MISTRAL_BASE_URL'].rstrip('/')}/v1/models"
        key = os.getenv(variable) or None
        if not key:
            raise CatalogUnavailable(f"{variable} is not set.")
        headers = keyed_headers(key)
    else:
        raise CatalogUnavailable(f"Unknown provider '{provider}'.")

    cache_key = (provider, url)
    now = time.monotonic()

    with _cache_lock:
        cached = _cache.get(cache_key)
        if cached and now - cached[0] < CACHE_SECONDS:
            return cached[1]

    payload = _get(url, key, headers)

    if provider == "openrouter":
        models = _openrouter(payload)
    elif provider == "openai":
        models = _plain(payload, OPENAI_CHAT_PREFIXES)
    elif provider == "google":
        models = _google(payload)
    elif provider == "mistral":
        models = _mistral(payload)
    else:
        models = _plain(payload)

    models = sorted(models, key=lambda model: model["id"])[:MAX_MODELS]

    with _cache_lock:
        _cache[cache_key] = (now, models)

    return models


def cached_models(provider: str) -> Optional[List[Dict[str, Any]]]:
    """The models of `provider` if a fresh list is cached, without asking it."""
    now = time.monotonic()
    with _cache_lock:
        for (name, _url), (at, models) in _cache.items():
            if name == provider and now - at < CACHE_SECONDS:
                return models
    return None


def clear_cache() -> None:
    with _cache_lock:
        _cache.clear()


__all__ = ["CLAUDE_CODE_MODELS", "CatalogUnavailable", "VIBE_MODELS", "clear_cache", "provider_models"]
