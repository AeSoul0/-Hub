"""
@file backend/app/agent_engine/reply/style.py
@description How Aurora writes: few words, every fact (ADR-087).

The principles of caveman (JuliusBrussee/caveman, Apache-2.0), in our own
short rules: the answer first, no filler, the exact payload, and plain full
sentences where brevity would be a risk. About 110 tokens, the same on every
turn, so the provider's prompt cache keeps them.

AEHUB_TERSE_STYLE=off leaves the model's own way of writing.
"""

from __future__ import annotations

from app.core.runtime_config import config_value

STYLE_RULES = (
    "Writing: the answer first; no preamble, no restating the request, no filler, no closing offers. "
    "Between tool calls write nothing, or one short line. Keep code, commands, paths, numbers, names, "
    "quotes and error messages exactly as they are. Write plain full sentences for safety warnings, "
    "actions that cannot be undone, steps whose order matters and questions to the user. "
    "The final answer is complete but short; use markdown (lists, tables, code blocks) where it helps."
)


def terse_style_enabled() -> bool:
    """Whether the rules go into the worker's instructions; on unless AEHUB_TERSE_STYLE=off."""
    value = (config_value("AEHUB_TERSE_STYLE") or "on").strip().lower()
    return value not in {"0", "false", "no", "off"}


def style_rules() -> str:
    """The rules, or nothing when they are off."""
    return STYLE_RULES if terse_style_enabled() else ""


__all__ = ["STYLE_RULES", "style_rules", "terse_style_enabled"]
