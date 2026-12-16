"""
@file backend/app/llm_config/price_catalog.py
@description Public model rates cached locally for accounting and Settings.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import tempfile
from pathlib import Path
from typing import Any

import httpx

LITELLM_URL = "https://raw.githubusercontent.com/BerriAI/litellm/main/model_prices_and_context_window.json"
OPENROUTER_URL = "https://openrouter.ai/api/v1/models"
PUBLIC_CATALOGS = {"litellm": LITELLM_URL, "openrouter": OPENROUTER_URL}
MAX_BYTES = 12 * 1024 * 1024
UPDATE_SECONDS = 24 * 60 * 60
RETRY_SECONDS = 15 * 60
OWN_PROVIDERS = {"openai": "openai", "anthropic": "anthropic", "gemini": "google", "groq": "groq", "mistral": "mistral"}
Rate = tuple[float, float]
_rates: dict[str, dict[str, Rate]] = {}
logger = logging.getLogger(__name__)


def _rate(input_cost: Any, output_cost: Any) -> Rate | None:
    try:
        rates = float(input_cost) * 1_000_000, float(output_cost) * 1_000_000
    except (TypeError, ValueError, OverflowError):
        return None
    return rates if all(math.isfinite(entry) and entry >= 0 for entry in rates) else None


def parse_catalog(source: str, payload: Any) -> dict[str, Rate]:
    result: dict[str, Rate] = {}
    if not isinstance(payload, dict):
        return result
    if source == "openrouter":
        items = payload.get("data")
        for item in items if isinstance(items, list) else ():
            if not isinstance(item, dict):
                continue
            model, pricing = item.get("id"), item.get("pricing")
            if isinstance(model, str) and isinstance(pricing, dict):
                rate = _rate(pricing.get("prompt"), pricing.get("completion"))
                if rate is not None:
                    result[f"openrouter:{model}"] = rate
        return result

    for model, item in payload.items():
        if not isinstance(item, dict) or item.get("mode") != "chat":
            continue
        vendor = item.get("litellm_provider")
        if not isinstance(vendor, str):
            continue
        provider = OWN_PROVIDERS.get(vendor)
        if provider:
            rate = _rate(item.get("input_cost_per_token"), item.get("output_cost_per_token"))
            if rate is not None:
                # The direct provider's rate is distinct from a reseller's rate.
                result[f"{provider}:{model.removeprefix(vendor + '/')}"] = rate
    return result


def catalog_rate(provider: str, model: str) -> Rate | None:
    return _rates.get("openrouter" if provider == "openrouter" else "litellm", {}).get(f"{provider}:{model}")


def _path(source: str) -> Path:
    return Path.home() / ".cache" / "aehub" / "prices" / f"{source}.json"


def _load(source: str) -> None:
    try:
        path = _path(source)
        if path.stat().st_size <= MAX_BYTES:
            parsed = parse_catalog(source, json.loads(path.read_bytes()))
            if parsed:
                _rates[source] = parsed
    except (OSError, ValueError):
        pass


def _save(source: str, raw: bytes) -> None:
    path = _path(source)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
    try:
        temporary.write_bytes(raw)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


async def _refresh(source: str, url: str, client: httpx.AsyncClient) -> bool:
    try:
        raw = bytearray()
        async with client.stream("GET", url) as response:
            response.raise_for_status()
            async for chunk in response.aiter_bytes():
                if len(raw) + len(chunk) > MAX_BYTES:
                    return False
                raw.extend(chunk)
        parsed = parse_catalog(source, json.loads(raw))
        if not parsed:
            return False
        _rates[source] = parsed
        try:
            await asyncio.to_thread(_save, source, bytes(raw))
        except OSError:
            logger.debug("Could not save model prices from %s", source)
        return True
    except (httpx.HTTPError, ValueError):
        return False


async def refresh_price_catalogs() -> None:
    """Keep the last usable rates through network failures and restarts."""
    for source in PUBLIC_CATALOGS:
        await asyncio.to_thread(_load, source)
    async with httpx.AsyncClient(timeout=8.0, trust_env=False) as client:
        while True:
            results = await asyncio.gather(*(_refresh(source, url, client) for source, url in PUBLIC_CATALOGS.items()))
            await asyncio.sleep(UPDATE_SECONDS if all(results) else RETRY_SECONDS)
