"""
@file backend/app/llm_config/providers.py
@description The model providers (ADR-032, ADR-081): their names, the
variable (keyring or environment) holding each key, and the default
addresses. Pure data, read by the settings and by the model adapter.
"""

from __future__ import annotations

from typing import Dict

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
LOCAL_BASE_URL = "http://localhost:11434/v1"

# Provider -> the variable (keyring or environment) holding its key.
PROVIDER_KEYS: Dict[str, str] = {
    "openai": "OPENAI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "groq": "GROQ_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "google": "GEMINI_API_KEY",
}

# The local server needs no key, but the OpenAI SDK requires one.
LOCAL_KEY_VARIABLE = "AEHUB_LOCAL_API_KEY"
# chatgpt: the owner's ChatGPT plan, signed in from SETTINGS instead of a
# key (ADR-092, app.llm_config.chatgpt_plan).
PROVIDERS = ("openai", "openrouter", "local", "groq", "anthropic", "google", "chatgpt")


__all__ = ["LOCAL_BASE_URL", "LOCAL_KEY_VARIABLE", "OPENROUTER_BASE_URL", "PROVIDERS", "PROVIDER_KEYS"]
