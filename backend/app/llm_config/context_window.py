"""
@file backend/app/llm_config/context_window.py
@description How much a model can read at once, and how full a request got (ADR-087).

Each model has a context window: the most tokens one request can carry.
ÆHub uses it three ways:

- the Context Manager's budget is never more than WINDOW_SHARE of the
  smallest window among the models that may answer a run (a chain can fail
  over to its smallest model mid-run), so no request overflows a model;
- every model call records how full its window got (`context_fill`), from
  the input tokens the provider counted, not an estimate;
- a run whose fullest request passed AEHUB_CONTEXT_COMPACT_AT (default 60%)
  compacts its conversation as soon as it ends, never in the middle: the
  next run of the session starts light.

The windows below are the providers' published sizes, matched by the start
of the model name; AEHUB_MODEL_CONTEXT overrides or adds any of them, as a
JSON object of model name (or name prefix) to tokens:

    AEHUB_MODEL_CONTEXT='{"qwen3:8b": 32768, "claude-": 1000000}'

A model of a local server (Ollama, LM Studio) has the window the server
gives it, not the model's maximum: set it here to the server's value
(Ollama: OLLAMA_CONTEXT_LENGTH). A model of the run chains whose window is
neither set nor published is named by the configuration check
(`window_unknown`), so the fallback is never silent.
"""

from __future__ import annotations

import json
import logging
from typing import Dict, Iterable, Optional, Tuple

from app.core.runtime_config import config_value

logger = logging.getLogger(__name__)

# A model nobody listed: the size of most current cloud models' windows.
DEFAULT_WINDOW = 128_000
# A model of a local server nobody listed: a common server setting.
DEFAULT_LOCAL_WINDOW = 32_768
# Share of the smallest window the Context Manager may fill: the rest is the
# model's answer and the estimate's margin.
WINDOW_SHARE = 0.85
# Past this share of the window, the conversation is compacted after the run.
DEFAULT_COMPACT_AT = 0.60
COMPACT_AT_RANGE = (0.30, 0.95)

# Published windows, by the start of the model name; the longest match wins.
KNOWN_WINDOWS: Tuple[Tuple[str, int], ...] = (
    ("claude-", 200_000),
    # Claude Code's model aliases (provider claude_code, ADR-100).
    ("haiku", 200_000),
    ("opus", 200_000),
    ("sonnet", 200_000),
    ("gpt-5", 400_000),
    ("gpt-4.1", 1_000_000),
    ("gpt-4o", 128_000),
    ("o3", 200_000),
    ("o4", 200_000),
    ("gemini-", 1_048_576),
    ("grok-4", 256_000),
    ("grok-3", 131_072),
    ("llama-3", 131_072),
    ("llama-4", 131_072),
    ("meta-llama/", 131_072),
    ("openai/gpt-oss", 131_072),
    ("qwen/qwen3", 131_072),
    ("moonshotai/kimi-k2", 131_072),
    ("deepseek", 128_000),
    ("mistral", 128_000),
    # Vibe's one model (provider vibe, ADR-101): Mistral's window.
    ("vibe", 128_000),
    # The Gemini plan through Antigravity (provider gemini_plan, ADR-102):
    # Gemini's window.
    ("gemini_plan", 1_048_576),
)


def parse_windows(raw: str) -> Dict[str, int]:
    """
    AEHUB_MODEL_CONTEXT as {model or prefix: tokens}. Raises ValueError on
    anything but a JSON object of names to whole numbers of at least 1,000.
    """
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError("The context windows must be a JSON object of model name to tokens.")
    windows: Dict[str, int] = {}
    for name, value in parsed.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 1_000:
            raise ValueError(
                f"The context window of {name} must be a number of tokens, at least 1000."
            )
        windows[str(name).strip().lower()] = int(value)
    return windows


def _configured() -> Dict[str, int]:
    raw = (config_value("AEHUB_MODEL_CONTEXT") or "").strip()
    if not raw:
        return {}
    try:
        return parse_windows(raw)
    except ValueError as exc:
        logger.warning("AEHUB_MODEL_CONTEXT is not used (%s); the known windows are.", exc)
        return {}


def _match(model: str, table: Iterable[Tuple[str, int]]) -> Optional[int]:
    best: Optional[Tuple[int, int]] = None
    for prefix, window in table:
        if model == prefix or model.startswith(prefix):
            if best is None or len(prefix) > best[0]:
                best = (len(prefix), window)
    return best[1] if best else None


def window_known(model: str, provider: str = "") -> bool:
    """Whether the window of this model is set or published, rather than the fallback."""
    name = (model or "").strip().lower()
    own = name.rsplit("/", 1)[-1]
    configured = _configured()
    if any(_match(candidate, configured.items()) is not None for candidate in (name, own)):
        return True
    if provider == "local":
        return False
    return any(_match(candidate, KNOWN_WINDOWS) is not None for candidate in (name, own))


def context_window(model: str, provider: str = "") -> int:
    """The tokens one request to this model can carry."""
    name = (model or "").strip().lower()
    # An OpenRouter name carries its vendor ("anthropic/claude-..."): the
    # model's own name is matched too.
    own = name.rsplit("/", 1)[-1]
    configured = _configured()
    for candidate in (name, own):
        found = _match(candidate, configured.items())
        if found is not None:
            return found
    if provider == "local":
        return DEFAULT_LOCAL_WINDOW
    for candidate in (name, own):
        found = _match(candidate, KNOWN_WINDOWS)
        if found is not None:
            return found
    return DEFAULT_WINDOW


def _provider_of(model: str) -> str:
    """The provider the routing gives this model, if one does."""
    from app.llm_config.routing import RoutingConfig, RoutingConfigError

    try:
        config = RoutingConfig.from_env()
    except RoutingConfigError:
        return ""
    for chain in config.chains.values():
        for target in chain:
            if target.model == model:
                return target.provider
    return ""


def context_fill(model: str, input_tokens: int, provider: str = "") -> float:
    """How full the window was for a request of input_tokens (0.0-1.0 and over)."""
    if input_tokens <= 0:
        return 0.0
    return input_tokens / context_window(model, provider or _provider_of(model))


def compact_threshold() -> float:
    """AEHUB_CONTEXT_COMPACT_AT: the share of the window past which a run compacts its conversation."""
    try:
        value = float(config_value("AEHUB_CONTEXT_COMPACT_AT") or DEFAULT_COMPACT_AT)
    except ValueError:
        return DEFAULT_COMPACT_AT
    low, high = COMPACT_AT_RANGE
    return min(high, max(low, value))


def smallest_window() -> Optional[int]:
    """
    The smallest window among the models that answer runs (every chain the
    Context Manager builds requests for); None when the routing is not valid.
    """
    from app.llm_config.routing import Role, RoutingConfig, RoutingConfigError

    try:
        config = RoutingConfig.from_env()
    except RoutingConfigError:
        return None
    roles = (Role.ARCHITECT, Role.RESEARCH, Role.FAST_WORKER, Role.CRITIC)
    windows = [
        context_window(target.model, target.provider)
        for role in roles
        for target in config.chain(role)
    ]
    return min(windows) if windows else None


def window_budget() -> Optional[int]:
    """The most tokens the Context Manager may put in one request: WINDOW_SHARE of the smallest window."""
    window = smallest_window()
    return int(window * WINDOW_SHARE) if window else None


__all__ = [
    "DEFAULT_COMPACT_AT",
    "DEFAULT_LOCAL_WINDOW",
    "DEFAULT_WINDOW",
    "KNOWN_WINDOWS",
    "WINDOW_SHARE",
    "compact_threshold",
    "context_fill",
    "context_window",
    "parse_windows",
    "smallest_window",
    "window_known",
    "window_budget",
]
