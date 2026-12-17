"""
@file backend/app/llm_config/provider_limits.py
@description What is left of each model provider in use (ADR-099), for
SETTINGS: the plan's windows, the credit, the rate limits, or "not
available" when the provider has no official way to say it.

Only official sources, checked in December 2026. Nothing is scraped, no
internal endpoint is called, and the keys go only to their own provider:

- **chatgpt** (the owner's ChatGPT plan, ADR-092): OpenAI's token-sharing
  docs name no endpoint for the five-hour and weekly limits and say to link
  ChatGPT's usage page. The windows are shown when OpenAI's own answers
  carry them (`x-codex-*` headers, kept by chatgpt_plan); otherwise "not
  available", with the usage page.
- **openrouter**: `GET /api/v1/key` with the same key the models use: the
  key's spending limit, what is left of it, and its usage. The account's
  total credit (`GET /api/v1/credits`) needs a management key, which ÆHub
  does not keep.
- **claude_code** (the owner's Claude plan through Claude Code, ADR-100):
  Anthropic publishes no endpoint for the plan's usage; Claude Code reports
  the five-hour and weekly windows in its own output when they change
  (`rate_limit_event`, kept by llm_config/claude_code). Until a turn has
  reported them: "not available", with claude.ai's usage page.
- **anthropic** (API key, billed per token):
  Anthropic exposes no credit balance. The rate limits come from the
  `anthropic-ratelimit-*` headers of the answers the official Python SDK
  receives (the adapter's `AsyncAnthropic`), when there has been one.
- **openai**, **groq**: rate limits from their documented HTTP response
  headers. These windows measure traffic, independently of billing.
- **google**, **mistral**: no readable residual balance.
- **local**: no limits; not listed.

A provider is listed when it can be called: its key is set, or the plan is
connected. Answers are cached for CACHE_SECONDS; `refresh` asks again.
"""

from __future__ import annotations

import hashlib
import logging
import math
import os
import re
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Mapping, Optional

from app.llm_config.providers import OPENROUTER_BASE_URL, PROVIDER_KEYS

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 10.0
CACHE_SECONDS = 60
ANTHROPIC_HEADER_PREFIX = "anthropic-ratelimit-"
ANTHROPIC_WINDOWS = ("requests", "tokens", "input-tokens", "output-tokens")
RATE_WINDOWS: dict[str, dict[str, int | None]] = {
    "openai": {"requests": None, "tokens": None},
    "groq": {"requests": 1440, "tokens": 1},
}
MAX_RATE_MODELS = 32
MANAGE_URLS = {
    "openai": "https://platform.openai.com/settings/organization/limits",
    "groq": "https://console.groq.com/settings/limits",
    "google": "https://aistudio.google.com/usage",
    "mistral": "https://console.mistral.ai/usage",
}

# The order SETTINGS shows them in.
ORDER = (
    "chatgpt",
    "claude_code",
    "anthropic",
    "openai",
    "openrouter",
    "groq",
    "google",
    "mistral",
    "vibe",
    "gemini_plan",
)


@dataclass
class Window:
    """One limit with a window: used percent and/or remaining of a limit."""

    name: str
    used_percent: Optional[float] = None
    limit: Optional[float] = None
    remaining: Optional[float] = None
    window_minutes: Optional[int] = None
    resets_in_seconds: Optional[int] = None
    resets_at: Optional[str] = None
    model: Optional[str] = None


@dataclass
class Balance:
    """Money: what is left, out of what, and how much was used (USD)."""

    currency: str = "USD"
    remaining: Optional[float] = None
    limit: Optional[float] = None
    used: Optional[float] = None
    used_month: Optional[float] = None
    resets: Optional[str] = None


@dataclass
class ProviderLimit:
    """
    One provider's line on SETTINGS.

    state: ok | unavailable (no official way to know) | offline |
           unauthorized (key refused or expired) | signed_out | unexpected
           (an answer ÆHub cannot read) | limited (the plan refused a request)
    reason: a short code the page turns into a sentence.
    """

    provider: str
    kind: str
    state: str
    reason: str = ""
    balance: Optional[Balance] = None
    windows: List[Window] = field(default_factory=list)
    at: Optional[float] = None
    source: str = ""
    manage_url: Optional[str] = None


# ==============================================================================
# RATE LIMITS SEEN IN ANSWERS (ANTHROPIC, OFFICIAL SDK)
# ==============================================================================


_seen: Dict[str, tuple[float, List[Window]]] = {}
_seen_models: Dict[str, Dict[str, tuple[bytes, float, List[Window]]]] = {}
_seen_lock = threading.Lock()


def _number(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number >= 0 else None


def _rfc3339(value: Any) -> Optional[str]:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return text[:40]


def anthropic_windows(headers: Mapping[str, str]) -> List[Window]:
    """
    The `anthropic-ratelimit-<name>-limit|remaining|reset` headers Anthropic
    documents, as windows; a header that is missing or unreadable is left
    out, never guessed.
    """
    found: List[Window] = []
    for name in ANTHROPIC_WINDOWS:
        limit = _number(headers.get(f"{ANTHROPIC_HEADER_PREFIX}{name}-limit"))
        remaining = _number(headers.get(f"{ANTHROPIC_HEADER_PREFIX}{name}-remaining"))
        if limit is None or remaining is None or limit <= 0:
            continue
        remaining = min(remaining, limit)
        found.append(
            Window(
                name=name,
                limit=limit,
                remaining=remaining,
                used_percent=round(100.0 * (limit - remaining) / limit, 1),
                resets_at=_rfc3339(headers.get(f"{ANTHROPIC_HEADER_PREFIX}{name}-reset")),
            )
        )
    return found


def note_anthropic_headers(headers: Mapping[str, str]) -> None:
    """Keep the rate limits of the last Anthropic answer that carried them."""
    windows = anthropic_windows(headers)
    if windows:
        with _seen_lock:
            _seen["anthropic"] = (time.time(), windows)


def anthropic_http_client(transport: Any = None) -> Any:
    """
    The HTTP client of the official SDK's `AsyncAnthropic`, as Pydantic AI
    makes it, which also keeps the rate-limit headers of each answer.
    `transport` is for the tests: answers without the network.
    """
    from pydantic_ai._http import create_async_httpx2_client

    client = create_async_httpx2_client(transport=transport)

    async def keep(response: Any) -> None:
        note_anthropic_headers(response.headers)

    client.event_hooks["response"] = [*client.event_hooks.get("response", []), keep]
    return client


def api_rate_windows(provider: str, model: str, headers: Mapping[str, str], now: float) -> List[Window]:
    found = []
    for name, duration in RATE_WINDOWS[provider].items():
        limit = _number(headers.get(f"x-ratelimit-limit-{name}"))
        remaining = _number(headers.get(f"x-ratelimit-remaining-{name}"))
        if limit is None or limit == 0 or remaining is None:
            continue
        reset = (headers.get(f"x-ratelimit-reset-{name}") or "")[:50]
        seconds = None
        if re.fullmatch(r"(?:\d+(?:\.\d+)?(?:ms|s|m|h|d))+", reset):
            units = {"ms": 0.001, "s": 1, "m": 60, "h": 3600, "d": 86400}
            delay = sum(float(value) * units[unit] for value, unit in re.findall(r"(\d+(?:\.\d+)?)(ms|s|m|h|d)", reset))
            if delay < 365 * 86400:
                seconds = datetime.fromtimestamp(now + delay, tz=timezone.utc).isoformat()
        found.append(
            Window(
                name=name,
                limit=limit,
                remaining=min(remaining, limit),
                window_minutes=duration,
                resets_at=seconds,
                model=model,
            )
        )
    return found


def api_rate_http_client(provider: str, model: str, api_key: str) -> Any:
    from pydantic_ai._http import create_async_httpx2_client
    from pydantic_ai.models import create_async_http_client

    client = create_async_httpx2_client() if provider == "openai" else create_async_http_client()
    key_id = hashlib.sha256(api_key.encode()).digest()

    async def keep(response: Any) -> None:
        if _key(provider) != api_key:
            return
        now = time.time()
        windows = api_rate_windows(provider, model, response.headers, now)
        if windows:
            with _seen_lock:
                seen = _seen_models.setdefault(provider, {})
                seen.pop(model, None)
                if len(seen) >= MAX_RATE_MODELS:
                    del seen[next(iter(seen))]
                seen[model] = (key_id, now, windows)

    client.event_hooks["response"] = [*client.event_hooks.get("response", []), keep]
    return client


def clear() -> None:
    """Forget the cache and the limits seen (tests, a key change)."""
    global _cache
    with _seen_lock:
        _seen.clear()
        _seen_models.clear()
    with _cache_lock:
        _cache = None


# ==============================================================================
# EACH PROVIDER
# ==============================================================================


def _key(provider: str) -> Optional[str]:
    variable = PROVIDER_KEYS.get(provider)
    # A key pasted with a new line still works with the models: the same here.
    return (os.getenv(variable) or "").strip() or None if variable else None


def _chatgpt() -> Optional[ProviderLimit]:
    from app.llm_config import chatgpt_plan

    plan = chatgpt_plan.status()
    if not plan["connected"]:
        return None

    entry = ProviderLimit(
        provider="chatgpt",
        kind="plan",
        state="unavailable",
        reason="no_official_endpoint",
        source="headers",
        manage_url=plan["usage_page"],
    )
    windows = [
        Window(
            name=window["name"],
            used_percent=window["used_percent"],
            window_minutes=window["window_minutes"],
            resets_in_seconds=window["resets_in_seconds"],
        )
        for window in plan["windows"]
    ]
    if windows:
        entry.state, entry.reason, entry.windows, entry.at = "ok", "", windows, plan["windows_at"]

    limit = plan["limit"]
    if limit and limit["kind"] == "signed_out":
        entry.state, entry.reason, entry.at = "signed_out", limit["code"], limit["at"]
    elif limit and limit["kind"] in ("limit", "not_eligible", "unavailable"):
        entry.state, entry.reason, entry.at = "limited", limit["code"], limit["at"]
    elif not plan["plan_usage"]:
        entry.state, entry.reason = "unauthorized", "plan_use_not_allowed"
    return entry


def _claude_code() -> Optional[ProviderLimit]:
    from app.llm_config import claude_code

    plan = claude_code.status()
    check = plan["check"]
    signed_in = bool(check and check["plan"])
    if not signed_in and not plan["windows"]:
        return None

    entry = ProviderLimit(
        provider="claude_code",
        kind="plan",
        state="unavailable",
        reason="claude_windows_unreported",
        source="claude-code",
        manage_url=plan["usage_page"],
    )
    windows = [
        Window(
            name=window["name"],
            used_percent=window["used_percent"],
            window_minutes=window["window_minutes"],
            resets_in_seconds=window["resets_in_seconds"],
        )
        for window in plan["windows"]
    ]
    if windows:
        entry.state, entry.reason, entry.windows, entry.at = "ok", "", windows, plan["windows_at"]

    limit = plan["limit"]
    if limit and limit["kind"] == "signed_out":
        entry.state, entry.reason, entry.at = "signed_out", "claude_signed_out", limit["at"]
    elif limit and limit["kind"] == "limit":
        entry.state, entry.reason, entry.at = "limited", "claude_limited", limit["at"]
    return entry


def _vibe() -> Optional[ProviderLimit]:
    from app.llm_config import vibe

    plan = vibe.status()
    check = plan["check"]
    if not check or not check.get("installed"):
        return None

    entry = ProviderLimit(
        provider="vibe",
        kind="plan",
        state="unavailable" if check.get("signed_in") or not check.get("installed") else "signed_out",
        reason="vibe_windows_unreported" if check.get("signed_in") else "vibe_no_key",
        source="vibe",
        manage_url=plan["usage_page"],
    )
    limit = plan["limit"]
    if limit and limit["kind"] == "signed_out":
        entry.state, entry.reason, entry.at = "signed_out", "vibe_no_key", limit["at"]
    elif limit and limit["kind"] == "limit":
        entry.state, entry.reason, entry.at = "limited", "vibe_limited", limit["at"]
    return entry


def _gemini_plan() -> Optional[ProviderLimit]:
    from app.llm_config import gemini_plan

    plan = gemini_plan.status()
    check = plan["check"]
    if not check or not check.get("installed"):
        return None

    signed_out = check.get("installed") and check.get("signed_in") is False
    has_windows = bool(plan["windows"])
    entry = ProviderLimit(
        provider="gemini_plan",
        kind="plan",
        state="ok" if has_windows else "signed_out" if signed_out else "unavailable",
        reason="" if has_windows else "gemini_plan_signed_out" if signed_out else "gemini_plan_unreported",
        source="antigravity",
        manage_url=plan["usage_page"],
        windows=[
            Window(
                name=window["name"],
                used_percent=window["used_percent"],
                window_minutes=window["window_minutes"],
                resets_in_seconds=(
                    int(window["resets_in_seconds"]) if window["resets_in_seconds"] is not None else None
                ),
            )
            for window in plan["windows"]
        ],
        at=plan["windows_at"],
    )
    limit = plan["limit"]
    if limit and limit["kind"] == "signed_out":
        entry.state, entry.reason, entry.at = "signed_out", "gemini_plan_signed_out", limit["at"]
    elif limit and limit["kind"] == "limit":
        entry.state, entry.reason, entry.at = "limited", "gemini_plan_limited", limit["at"]
    return entry


def _anthropic() -> Optional[ProviderLimit]:
    if not _key("anthropic"):
        return None
    with _seen_lock:
        seen = _seen.get("anthropic")
    entry = ProviderLimit(
        provider="anthropic", kind="credit", state="unavailable", reason="no_balance_endpoint", source="anthropic-sdk"
    )
    if seen:
        entry.at, entry.windows = seen[0], list(seen[1])
    return entry


def _api_key_limits(provider: str) -> Optional[ProviderLimit]:
    key = _key(provider)
    if not key:
        return None
    key_id = hashlib.sha256(key.encode()).digest()
    with _seen_lock:
        readings = [
            (at, windows) for identity, at, windows in _seen_models.get(provider, {}).values() if identity == key_id
        ]
    return ProviderLimit(
        provider=provider,
        kind="credit",
        state="ok" if readings else "unavailable",
        reason="no_balance_endpoint",
        windows=[window for _, windows in reversed(readings) for window in windows],
        at=readings[-1][0] if readings else None,
        manage_url=MANAGE_URLS.get(provider),
    )


def _openrouter_balance(data: Any) -> Balance:
    """`data` of GET /api/v1/key. Raises ValueError when it is not that shape."""
    if not isinstance(data, Mapping) or "usage" not in data or "limit" not in data:
        raise ValueError("not a key")
    usage = _number(data.get("usage"))
    if usage is None:
        raise ValueError("usage")
    limit = _number(data.get("limit")) if data.get("limit") is not None else None
    remaining = _number(data.get("limit_remaining")) if data.get("limit_remaining") is not None else None
    if limit is not None and remaining is None:
        remaining = max(0.0, limit - usage)
    reset = data.get("limit_reset")
    return Balance(
        remaining=remaining,
        limit=limit,
        used=usage,
        used_month=_number(data.get("usage_monthly")),
        resets=str(reset)[:20] if isinstance(reset, str) and reset else None,
    )


async def _openrouter(client: Any) -> Optional[ProviderLimit]:
    import httpx

    key = _key("openrouter")
    if not key:
        return None
    base = (os.getenv("OPENROUTER_BASE_URL") or OPENROUTER_BASE_URL).rstrip("/")
    entry = ProviderLimit(provider="openrouter", kind="credit", state="ok", source=f"{base}/key", at=time.time())
    try:
        answer = await client.get(f"{base}/key", headers={"Authorization": f"Bearer {key}"})
    except httpx.HTTPError as exc:
        entry.state, entry.reason = "offline", type(exc).__name__
        return entry
    if answer.status_code in (401, 403):
        entry.state, entry.reason = "unauthorized", str(answer.status_code)
        return entry
    if answer.status_code != 200:
        entry.state, entry.reason = "unexpected", str(answer.status_code)
        return entry
    try:
        payload = answer.json()
        entry.balance = _openrouter_balance(payload.get("data") if isinstance(payload, dict) else None)
    except ValueError:
        entry.state, entry.reason = "unexpected", "shape"
        return entry
    if entry.balance.remaining is None:
        # A key with no spending limit: the account's credit needs a management key.
        entry.reason = "no_key_limit"
    return entry


# ==============================================================================
# ALL OF THEM
# ==============================================================================


_cache: Optional[tuple[float, List[Dict[str, Any]]]] = None
_cache_lock = threading.Lock()


async def limits(refresh: bool = False, transport: Any = None) -> List[Dict[str, Any]]:
    """
    Every provider in use, in ORDER, each with what can be known of its
    limits. Never raises for one provider: its line says what went wrong.
    `transport` is for the tests: answers without the network.
    """
    import asyncio

    import httpx

    from app.llm_config import claude_code, gemini_plan, vibe

    global _cache
    with _cache_lock:
        if not refresh and _cache and time.monotonic() - _cache[0] < CACHE_SECONDS:
            return _cache[1]

    # These checks read CLI state and quotas without starting a model turn.
    await asyncio.gather(
        claude_code.check(refresh=refresh),
        vibe.check(refresh=refresh),
        gemini_plan.check(refresh=refresh),
        return_exceptions=True,
    )

    entries: List[Optional[ProviderLimit]] = []
    for provider in ORDER:
        try:
            if provider == "chatgpt":
                entries.append(_chatgpt())
            elif provider == "claude_code":
                entries.append(_claude_code())
            elif provider == "vibe":
                entries.append(_vibe())
            elif provider == "gemini_plan":
                entries.append(_gemini_plan())
            elif provider == "anthropic":
                entries.append(_anthropic())
            elif provider == "openrouter":
                async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, transport=transport) as client:
                    entries.append(await _openrouter(client))
            else:
                entries.append(_api_key_limits(provider))
        except Exception as exc:  # noqa: BLE001 - one provider never hides the others
            logger.warning("Limits of %s not read: %s", provider, type(exc).__name__)
            entries.append(ProviderLimit(provider=provider, kind="credit", state="unexpected", reason="error"))

    found = [asdict(entry) for entry in entries if entry is not None]
    with _cache_lock:
        _cache = (time.monotonic(), found)
    return found


__all__ = [
    "Balance",
    "ProviderLimit",
    "Window",
    "anthropic_http_client",
    "anthropic_windows",
    "clear",
    "limits",
    "note_anthropic_headers",
]
