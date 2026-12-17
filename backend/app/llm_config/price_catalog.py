"""
@file backend/app/llm_config/price_catalog.py
@description Model prices published by LiteLLM (roadmap point 8, ADR-107).

LiteLLM (MIT) keeps a public table of the providers' published prices,
`model_prices_and_context_window.json`. ÆHub reads it once a day, keeps the
chat models of the providers it calls on disk, and prices a model with it
when the owner has set no price of their own (AEHUB_MODEL_PRICES wins).

- Only the providers ÆHub calls, each under its own LiteLLM name: a model is
  never priced with another provider's price.
- A download is checked before it replaces the copy on disk: a JSON object,
  under SIZE_LIMIT, with numbers in range and at least MIN_MODELS chat
  models. It is written to a temporary file and moved in one step. Offline,
  an error page or a truncated file keep the last good copy.
- AEHUB_PRICE_CATALOG_URL reads the same table from another address (a
  mirror); the tests serve it locally.
- AEHUB_PRICE_UPDATES=off stops the downloads (the copy on disk still
  prices; delete it to stop that too).
"""

from __future__ import annotations

import json
import logging
import math
import os
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from app.core.runtime_config import config_value

logger = logging.getLogger(__name__)

SOURCE_URL = "https://raw.githubusercontent.com/BerriAI/litellm/main/model_prices_and_context_window.json"
FILE_NAME = "prices-litellm.json"
FILE_VERSION = 1
# A day between downloads; the background loop looks every hour.
MAX_AGE_SECONDS = 24 * 3600
CHECK_EVERY_SECONDS = 3600
TIMEOUT_SECONDS = 30.0
# LiteLLM's table is about 6 MB; far more is not the table.
SIZE_LIMIT = 40 * 1024 * 1024
# Fewer chat models than this for ÆHub's providers: not the table we know.
MIN_MODELS = 20
# USD per token above this (10,000 per 1M tokens) is not a real price.
MAX_PER_TOKEN = 0.01

# ÆHub provider -> (LiteLLM provider, prefix of its keys).
PROVIDERS: Dict[str, Tuple[str, str]] = {
    "openai": ("openai", ""),
    "anthropic": ("anthropic", ""),
    "mistral": ("mistral", "mistral/"),
    "groq": ("groq", "groq/"),
    "google": ("gemini", "gemini/"),
    "openrouter": ("openrouter", "openrouter/"),
}
CHAT_MODES = {"chat", "responses"}


@dataclass
class CatalogStatus:
    """What the SETTINGS page says about the prices from LiteLLM."""

    enabled: bool
    # ok | never | offline | unexpected | off
    state: str
    updated_at: Optional[float]
    models: int
    source_url: str = SOURCE_URL


_lock = threading.Lock()
# (path, mtime) -> prices "provider:model" -> (input, output) USD per 1M tokens.
_loaded: Optional[Tuple[Tuple[str, int, int], Dict[str, Tuple[float, float]], Optional[float]]] = None
_last_state = "never"


def catalog_path() -> Path:
    data_dir = os.environ.get("AEHUB_DATA_DIR")
    folder = Path(data_dir) if data_dir else Path.home() / ".cache" / "aehub"
    return folder / FILE_NAME


def source_url() -> str:
    return (os.environ.get("AEHUB_PRICE_CATALOG_URL") or "").strip() or SOURCE_URL


def enabled() -> bool:
    return (config_value("AEHUB_PRICE_UPDATES") or "on").strip().lower() != "off"


def _per_million(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value) or value < 0 or value > MAX_PER_TOKEN:
        return None
    return round(float(value) * 1_000_000, 6)


def reduce(table: Any) -> Dict[str, Tuple[float, float]]:
    """
    The chat models of ÆHub's providers in LiteLLM's table, keyed
    "provider:model", USD per 1M tokens. Raises ValueError when the table
    is not one.
    """
    if not isinstance(table, dict):
        raise ValueError("The price table is not a JSON object.")
    by_litellm = {litellm: (provider, prefix) for provider, (litellm, prefix) in PROVIDERS.items()}
    prices: Dict[str, Tuple[float, float]] = {}
    for key, entry in table.items():
        if not isinstance(key, str) or not isinstance(entry, dict):
            continue
        owner = by_litellm.get(str(entry.get("litellm_provider") or ""))
        if owner is None or entry.get("mode") not in CHAT_MODES:
            continue
        provider, prefix = owner
        if prefix and not key.startswith(prefix):
            continue
        model = key[len(prefix) :]
        input_price = _per_million(entry.get("input_cost_per_token"))
        output_price = _per_million(entry.get("output_cost_per_token"))
        if model and input_price is not None and output_price is not None:
            prices[f"{provider}:{model}"] = (input_price, output_price)
    if len(prices) < MIN_MODELS:
        raise ValueError(f"Only {len(prices)} chat models with a price: not LiteLLM's table.")
    return prices


def _stamp(path: Path) -> Tuple[str, int, int]:
    """
    What tells a changed copy: the time alone does not, since on Windows a
    file replaced within the same clock tick keeps the time it had.
    """
    stat = path.stat()
    return (str(path), stat.st_mtime_ns, stat.st_size)


def _read() -> Tuple[Dict[str, Tuple[float, float]], Optional[float]]:
    """The copy on disk, read again only when it changed."""
    global _loaded
    path = catalog_path()
    try:
        stamp = _stamp(path)
    except OSError:
        return {}, None
    with _lock:
        if _loaded is not None and _loaded[0] == stamp:
            return _loaded[1], _loaded[2]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("version") != FILE_VERSION:
            raise ValueError("another version")
        prices = {
            str(key): (float(pair[0]), float(pair[1]))
            for key, pair in dict(data["prices"]).items()
            if isinstance(pair, list) and len(pair) == 2
        }
        updated = float(data["updated_at"])
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        logger.warning("The LiteLLM prices on disk are not used: %s", type(exc).__name__)
        prices, updated = {}, None
    with _lock:
        _loaded = (stamp, prices, updated)
    return prices, updated


def price_of(provider: str, model: str) -> Optional[Tuple[float, float]]:
    """LiteLLM's (input, output) USD per 1M tokens of this provider's model."""
    if provider not in PROVIDERS or not model:
        return None
    return _read()[0].get(f"{provider}:{model}")


# The name the provider-aware pricing used first (#309): the same lookup.
catalog_rate = price_of


def _write(prices: Dict[str, Tuple[float, float]], updated: float) -> None:
    global _loaded
    path = catalog_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    body = {"version": FILE_VERSION, "source": source_url(), "updated_at": updated, "prices": prices}
    try:
        temporary.write_text(json.dumps(body, sort_keys=True), encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    # What was just written is what is read next, whatever the file's time says.
    with _lock:
        _loaded = (_stamp(path), dict(prices), updated)


def refresh(transport: Any = None) -> CatalogStatus:
    """
    Download the table now. The copy on disk changes only when the new one
    is whole and right; otherwise the state says why and the old copy stays.
    `transport` is for the tests: answers without the network.
    """
    import httpx

    global _last_state
    if not enabled():
        return status()
    try:
        with httpx.Client(timeout=TIMEOUT_SECONDS, transport=transport, follow_redirects=True) as client:
            with client.stream("GET", source_url()) as answer:
                answer.raise_for_status()
                chunks, size = [], 0
                for chunk in answer.iter_bytes():
                    size += len(chunk)
                    if size > SIZE_LIMIT:
                        raise ValueError("The price table is larger than expected.")
                    chunks.append(chunk)
        prices = reduce(json.loads(b"".join(chunks)))
    except (httpx.TransportError, httpx.HTTPStatusError) as exc:
        logger.warning("LiteLLM prices not downloaded: %s", type(exc).__name__)
        _last_state = "offline"
        return status()
    except ValueError as exc:
        logger.warning("LiteLLM prices not used: %s", exc)
        _last_state = "unexpected"
        return status()
    _write(prices, time.time())
    _last_state = "ok"
    return status()


def refresh_if_stale(transport: Any = None) -> CatalogStatus:
    """Download when on and the copy is missing or older than a day."""
    updated = _read()[1]
    if enabled() and (updated is None or time.time() - updated >= MAX_AGE_SECONDS):
        return refresh(transport)
    return status()


def status() -> CatalogStatus:
    prices, updated = _read()
    if not enabled():
        state = "off"
    elif _last_state in ("offline", "unexpected"):
        state = _last_state
    else:
        state = "ok" if updated is not None else "never"
    return CatalogStatus(
        enabled=enabled(), state=state, updated_at=updated, models=len(prices), source_url=source_url()
    )


def status_dict() -> Dict[str, Any]:
    return asdict(status())


def forget() -> None:
    """Drop what is held in memory (the tests)."""
    global _loaded, _last_state
    with _lock:
        _loaded = None
    _last_state = "never"


__all__ = [
    "CHECK_EVERY_SECONDS",
    "CatalogStatus",
    "MAX_AGE_SECONDS",
    "PROVIDERS",
    "SOURCE_URL",
    "catalog_path",
    "catalog_rate",
    "enabled",
    "forget",
    "price_of",
    "reduce",
    "refresh",
    "refresh_if_stale",
    "source_url",
    "status",
    "status_dict",
]
