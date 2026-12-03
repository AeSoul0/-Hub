"""
@file backend/app/core/runtime_config.py
@description Settings that change without a restart (M12).

Model roles, prices, run limits, voice, tools, memory, documents and the home broker can be edited from the Control Plane. An
edited value is stored in the `app_settings` table and wins over the
environment; a value never edited falls back to the environment variable of
the same name, then to the built-in default. So CI, tests and an existing
`backend/.env` keep working unchanged.

Every value is a string, exactly as it would appear in the environment, so the
existing parsers (routing, pricing, limits) read both sources the same way.

This module has no application imports: the agent engine reads it on every
run, and the database layer only loads it (app.core.settings_service).

Secrets (provider API keys, the login key) are not settings: they come from
the environment only, injected by the launcher from the OS keyring.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Dict, Iterator, Literal, Mapping, Optional, Tuple


Source = Literal["database", "environment", "default"]
# The page section a setting shows in, and how its value is checked.
SettingGroup = Literal["models", "prices", "limits", "engine", "voice", "tools", "memory", "documents", "home", "interface"]
SettingKind = Literal["text", "roles", "prices", "price_pair", "number", "integer", "ratio", "choice", "apps", "folders"]


@dataclass(frozen=True)
class SettingSpec:
    """
    One editable setting: its environment name, where it shows in the UI and
    how its value is checked.
    """

    name: str
    group: SettingGroup
    label: str
    kind: SettingKind
    default: str
    help: str
    # "choice": the accepted values. "text": a regular expression the whole
    # value must match (names that end up in a path or a URL).
    options: Tuple[str, ...] = ()
    pattern: str = ""
    # "number" and "integer": the accepted range, when it is narrower than
    # "0 or more".
    minimum: Optional[float] = None
    maximum: Optional[float] = None


SPECS: Tuple[SettingSpec, ...] = (
    SettingSpec(
        name="OPENAI_MODEL",
        group="models",
        label="Worker model",
        kind="text",
        default="gpt-5.5",
        help="OpenAI model for every role not listed in the role routing.",
    ),
    SettingSpec(
        name="AEHUB_CHECKER_MODEL",
        group="models",
        label="Critic model",
        kind="text",
        default="",
        help="Model that reviews the Worker's result. It must differ from every Worker model.",
    ),
    SettingSpec(
        name="AEHUB_MODEL_ROLES",
        group="models",
        label="Role routing",
        kind="roles",
        default="",
        help=(
            'JSON: role -> list of "provider:model", tried in order. Roles: architect, '
            "research, critic, fast_worker, triage. Providers: openai, openrouter, local."
        ),
    ),
    SettingSpec(
        name="AEHUB_FORCE_ROLE",
        group="models",
        label="Forced role",
        kind="choice",
        default="",
        help="Run every task with this role instead of choosing it from the task text (empty: by rules).",
        options=("architect", "research", "fast_worker", "triage"),
    ),
    SettingSpec(
        name="AEHUB_MODEL_EFFORT",
        group="models",
        label="Model effort",
        kind="choice",
        default="",
        help=(
            "How hard the models think before answering: more effort, better answers on hard tasks, "
            "but slower and dearer. Empty: each model's own default. Quick calls always use low."
        ),
        options=("low", "medium", "high", "xhigh", "max"),
    ),
    SettingSpec(
        name="AEHUB_LOCAL_BASE_URL",
        group="models",
        label="Local server",
        kind="text",
        default="http://localhost:11434/v1",
        help="OpenAI-compatible server of the local provider (Ollama, LM Studio, vLLM).",
        pattern=r"https?://[A-Za-z0-9.\-\[\]:]+(/[A-Za-z0-9._~\-/]*)?",
    ),
    SettingSpec(
        name="AEHUB_MODEL_PRICES",
        group="prices",
        label="Model prices",
        kind="prices",
        default="",
        help='JSON: model -> {"input": USD, "output": USD} per 1M tokens.',
    ),
    SettingSpec(
        name="AEHUB_DEFAULT_MODEL_PRICE",
        group="prices",
        label="Price of an unlisted model",
        kind="price_pair",
        default="15,60",
        help="input,output in USD per 1M tokens. Deliberately high, so a missing price overstates spend.",
    ),
    SettingSpec(
        name="AEHUB_RUN_MAX_COST",
        group="limits",
        label="Maximum cost of one run (USD)",
        kind="number",
        default="2.0",
        help="The run stops when it reaches this cost. 0 disables the limit.",
    ),
    SettingSpec(
        name="AEHUB_MONTHLY_BUDGET",
        group="limits",
        label="Monthly budget (USD)",
        kind="number",
        default="30.0",
        help="New runs are refused once the month's model spend reaches it. 0 disables the limit.",
    ),
    SettingSpec(
        name="AEHUB_BUDGET_WARNING_RATIO",
        group="limits",
        label="Budget warning threshold",
        kind="ratio",
        default="0.8",
        help="Fraction of the monthly budget that raises a warning (between 0 and 1).",
    ),
    SettingSpec(
        name="AEHUB_RUN_TIMEOUT_SECONDS",
        group="limits",
        label="Active time of one run (seconds)",
        kind="number",
        default="900",
        help="Time spent waiting for an approval does not count. 0 disables the limit.",
    ),
    SettingSpec(
        name="AEHUB_RUN_MAX_FAILED_TOOL_CALLS",
        group="limits",
        label="Failed tool calls per run",
        kind="integer",
        default="10",
        help="The run stops after this many failed tool calls. 0 disables the limit.",
    ),
    SettingSpec(
        name="AEHUB_RUN_MAX_FILES_MODIFIED",
        group="limits",
        label="Files modified per run",
        kind="integer",
        default="20",
        help="The run stops after modifying this many files. 0 disables the limit.",
    ),
    SettingSpec(
        name="AEHUB_RUN_MAX_SUBAGENTS",
        group="limits",
        label="Subagents per run",
        kind="integer",
        default="3",
        help="Subagents one run may start with delegate_task. Their cost counts toward the run. 0 turns delegation off.",
        minimum=0,
        maximum=10,
    ),
    # The estimate of a long task (Z4, ADR-054): over either limit the plan
    # is confirmed before it starts.
    SettingSpec(
        name="AEHUB_PLAN_CONFIRM_COST",
        group="limits",
        label="Confirm a plan estimated over (USD)",
        kind="number",
        default="0.5",
        help="A long task whose plan is estimated to cost more asks before starting. 0 never asks for the cost.",
    ),
    SettingSpec(
        name="AEHUB_PLAN_CONFIRM_MINUTES",
        group="limits",
        label="Confirm a plan estimated over (minutes)",
        kind="number",
        default="10",
        help="A long task whose plan is estimated to take longer asks before starting. 0 never asks for the time.",
    ),
    SettingSpec(
        name="AEHUB_APPROVAL_TTL_SECONDS",
        group="limits",
        label="Approval window (seconds)",
        kind="integer",
        default="300",
        help="An approval left undecided this long is denied. Applies to new approvals.",
        minimum=30,
        maximum=86_400,
    ),
    # Engine (F4): applied to the next run.
    SettingSpec(
        name="AEHUB_BREAKER_THRESHOLD",
        group="engine",
        label="Failures before a model is skipped",
        kind="integer",
        default="3",
        help="Consecutive errors after which a model of a role chain is skipped for the cooldown.",
        minimum=1,
        maximum=100,
    ),
    SettingSpec(
        name="AEHUB_BREAKER_COOLDOWN_SECONDS",
        group="engine",
        label="Skip time (seconds)",
        kind="number",
        default="60",
        help="How long a failing model is skipped before it is tried again.",
        minimum=1,
        maximum=86_400,
    ),
    SettingSpec(
        name="AEHUB_CONTEXT_BUDGET",
        group="engine",
        label="Context budget (tokens)",
        kind="integer",
        default="88000",
        help="Tokens of one model request, split across the context levels L0-L5.",
        minimum=2_000,
        maximum=2_000_000,
    ),
    SettingSpec(
        name="AEHUB_SNAPSHOT_EVERY",
        group="engine",
        label="Tool calls between snapshots",
        kind="integer",
        default="15",
        help="Older calls leave the recent window and are summarized (10-20).",
        minimum=10,
        maximum=20,
    ),
    # Instant commands (V1, ADR-035): read on every command.
    SettingSpec(
        name="AEHUB_INSTANT_COMMANDS",
        group="engine",
        label="Instant commands",
        kind="choice",
        default="on",
        options=("on", "off"),
        help=(
            "Simple commands (open an app or a folder, a light on or off, lock a door) run at once, "
            "without the model. Anything else goes to the engine."
        ),
    ),
    SettingSpec(
        name="AEHUB_APPS",
        group="engine",
        label="Apps ÆHub may open",
        kind="apps",
        default="",
        help=(
            'JSON: the name you say -> the program, e.g. {"spotify": "spotify", "code": ["code", "--new-window"]}. '
            "Only these can be opened, and only when ÆHub runs on this computer (not in Docker)."
        ),
    ),
    # Tools (F5, ADR-026): read when a run starts and on every tool call.
    SettingSpec(
        name="AEHUB_DISABLED_TOOLS",
        group="tools",
        label="Disabled tools",
        kind="text",
        default="",
        help="Comma-separated tool names the agent can neither see nor call.",
        pattern=r"[A-Za-z0-9_.:-]{1,128}(,[A-Za-z0-9_.:-]{1,128})*",
    ),
    SettingSpec(
        name="AEHUB_TOOL_SELECTION",
        group="tools",
        label="Skill index",
        kind="choice",
        default="on",
        help="on: a run is shown only the tools its task asks for (ADR-021); off: every tool.",
        options=("on", "off"),
    ),
    SettingSpec(
        name="AEHUB_TOOL_TOP_K",
        group="tools",
        label="Tools per run",
        kind="integer",
        default="6",
        help="How many tools the skill index shows a run.",
        minimum=1,
        maximum=50,
    ),
    SettingSpec(
        name="AEHUB_MCP_ALLOWED_SERVERS",
        group="tools",
        label="Allowed MCP servers",
        kind="text",
        default="",
        help="Comma-separated http(s) URLs of the MCP servers the bridge may connect to. Empty: none.",
        pattern=r"https?://[^\s,@/]+(/[^\s,@]*)?(,https?://[^\s,@/]+(/[^\s,@]*)?)*",
    ),
    SettingSpec(
        name="AEHUB_MCP_TOOL_RISK",
        group="tools",
        label="Risk of MCP tools",
        kind="text",
        default="",
        help=(
            "Comma-separated tool=low|medium|high. An MCP tool not listed is high and asks for "
            "approval on every call (ADR-033)."
        ),
        pattern=r"mcp_[A-Za-z0-9_]+=(low|medium|high)(,mcp_[A-Za-z0-9_]+=(low|medium|high))*",
    ),
    # The agents' folders (F11, ADR-036): read on every file tool call.
    SettingSpec(
        name="AEHUB_AGENT_FOLDERS",
        group="tools",
        label="Agent folders",
        kind="folders",
        default="",
        help=(
            "JSON list of folders the agents may use besides the working folder, e.g. "
            '["/home/me/Documents"]. ÆHub\'s own files, hidden files and AppData stay out of reach.'
        ),
    ),
    # Memory and documents (F6, ADR-027): read on every use, so a change
    # applies to the next run, recall or sync without a restart.
    SettingSpec(
        name="AEHUB_MEMORY_ENABLED",
        group="memory",
        label="Long-term memory",
        kind="choice",
        default="on",
        help="on: runs recall what was saved before and save what they learn; off: neither.",
        options=("on", "off"),
    ),
    SettingSpec(
        name="AEHUB_MEMORY_MIN_SIMILARITY",
        group="memory",
        label="Minimum similarity",
        kind="ratio",
        default="0.25",
        help="A memory is recalled by meaning only above this cosine similarity (0-1).",
    ),
    SettingSpec(
        name="AEHUB_EMBEDDER",
        group="memory",
        label="Embedder",
        kind="choice",
        default="sentence-transformers",
        help=(
            "sentence-transformers: a local MiniLM model run with ONNX Runtime (no torch), better recall; "
            "hash: no download, weaker recall."
        ),
        options=("sentence-transformers", "hash"),
    ),
    SettingSpec(
        name="AEHUB_EMBEDDING_MODEL",
        group="memory",
        label="Embedding model",
        kind="text",
        default="all-MiniLM-L6-v2",
        help=(
            "all-MiniLM-L6-v2 (English) or paraphrase-multilingual-MiniLM-L12-v2 (50+ languages, better "
            "for Italian), both pinned and checked; or another model with 384 dimensions and an ONNX "
            "export named with its commit: owner/name@<commit>. Downloaded on first use."
        ),
        pattern=r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}(/[A-Za-z0-9._-]{1,96})?(@[0-9a-f]{7,40})?",
    ),
    SettingSpec(
        name="AEHUB_DOCUMENTS_MAX_FILE_MB",
        group="documents",
        label="Largest document (MB)",
        kind="number",
        default="5",
        help="Larger files are listed with an error and not searched.",
        minimum=0.1,
        maximum=200,
    ),
    SettingSpec(
        name="AEHUB_DOCUMENTS_OCR",
        group="documents",
        label="OCR of scanned PDFs",
        kind="choice",
        default="off",
        help=(
            "on: PDF pages that are only pictures are read with Tesseract (installed in the Docker "
            "image; on Windows from its installer, on the PATH). Slower, more CPU. off: they stay unsearchable."
        ),
        options=("on", "off"),
    ),
    # Voice (F3, ADR-021, ADR-024): read on every use, so a change applies
    # to the next sentence without a restart.
    SettingSpec(
        name="AEHUB_STT_MODEL",
        group="voice",
        label="Speech recognition model",
        kind="choice",
        default="base",
        help="faster-whisper model, int8 on CPU. Larger is more accurate, slower and uses more RAM.",
        options=("tiny", "base", "small", "medium", "large-v3-turbo", "large-v3"),
    ),
    SettingSpec(
        name="AEHUB_STT_LANGUAGE",
        group="voice",
        label="Spoken language",
        kind="choice",
        default="it",
        help='Language of what you say; "auto" lets the model detect it.',
        options=("it", "en", "es", "fr", "de", "pt", "auto"),
    ),
    SettingSpec(
        name="AEHUB_TTS_ENGINE",
        group="voice",
        label="Voice engine",
        kind="choice",
        default="piper",
        help=(
            "piper speaks on this computer; elevenlabs sends the reply text to ElevenLabs (ADR-024); "
            "spacexai sends it to SpaceXAI (xAI) TTS, 15 $ per million characters (ADR-038)."
        ),
        options=("piper", "elevenlabs", "spacexai"),
    ),
    SettingSpec(
        name="AEHUB_TTS_VOICE",
        group="voice",
        label="Piper voice",
        kind="text",
        default="it_IT-paola-medium",
        help="A voice of the Piper catalogue, e.g. it_IT-paola-medium; downloaded on first use.",
        pattern=r"[a-z]{2,3}_[A-Z]{2}-[A-Za-z0-9_]{1,40}-(x_low|low|medium|high)",
    ),
    SettingSpec(
        name="AEHUB_ELEVENLABS_VOICE",
        group="voice",
        label="ElevenLabs voice",
        kind="text",
        default="",
        help="Voice ID from your ElevenLabs voice list.",
        pattern=r"[A-Za-z0-9]{8,64}",
    ),
    SettingSpec(
        name="AEHUB_ELEVENLABS_MODEL",
        group="voice",
        label="ElevenLabs model",
        kind="text",
        default="eleven_flash_v2_5",
        help="eleven_flash_v2_5 is the fastest and cheapest; eleven_multilingual_v2 sounds richer.",
        pattern=r"[a-z0-9_]{3,64}",
    ),
    SettingSpec(
        name="AEHUB_SPACEXAI_VOICE",
        group="voice",
        label="SpaceXAI voice",
        kind="choice",
        default="eve",
        help="eve: energetic and cheerful, British accent (default); altair: formal, elegant, premium.",
        options=("eve", "altair"),
    ),
    SettingSpec(
        name="AEHUB_SPACEXAI_LANGUAGE",
        group="voice",
        label="SpaceXAI language",
        kind="choice",
        default="it",
        help="The language the SpaceXAI voice reads in, always given as a code (never auto).",
        options=("it", "en", "fr"),
    ),
    # The interface (ADR-034): the language of the pages, and the notice when
    # the chosen voice speaks another one. Aurora can change both.
    SettingSpec(
        name="AEHUB_UI_LANGUAGE",
        group="interface",
        label="Interface language",
        kind="choice",
        default="en",
        help="Language of the pages: en (English) or it (Italian). The voice keeps its own language.",
        options=("en", "it"),
    ),
    SettingSpec(
        name="AEHUB_VOICE_LANGUAGE_WARNING",
        group="interface",
        label="Voice language notice",
        kind="choice",
        default="on",
        help="on: a notice says when the chosen voice speaks another language than the interface.",
        options=("on", "off"),
    ),
    # Voice on or off, and when its models leave memory (F9, ADR-030).
    SettingSpec(
        name="AEHUB_VOICE",
        group="voice",
        label="Voice",
        kind="choice",
        default="local",
        help="local turns voice on; off turns it off. Applies to the next sentence.",
        options=("local", "off"),
    ),
    SettingSpec(
        name="AEHUB_VOICE_IDLE_MINUTES",
        group="voice",
        label="Release the local models after (minutes)",
        kind="integer",
        default="15",
        help=(
            "Whisper, Piper and the memory's embedding model leave memory after this long without use "
            "and load again when needed. 0 keeps them."
        ),
        minimum=0,
        maximum=1440,
    ),
    # The wake word (N2, ADR-041): recognized in the browser, off by default.
    SettingSpec(
        name="AEHUB_WAKE_WORD",
        group="voice",
        label="Wake word",
        kind="choice",
        default="off",
        help=(
            "off: press the microphone. A word starts listening without pressing anything; it is recognized "
            "in the page, and no audio leaves it before the word. aurora needs your own model in "
            "<voice models>/wake/aurora.onnx."
        ),
        options=("off", "hey_jarvis", "alexa", "hey_mycroft", "aurora"),
    ),
    SettingSpec(
        name="AEHUB_WAKE_SENSITIVITY",
        group="voice",
        label="Wake word sensitivity",
        kind="choice",
        default="medium",
        help="high hears the word more easily, and other words by mistake more often; low the opposite.",
        options=("low", "medium", "high"),
    ),
    # Interrupting the voice (Z6, ADR-066): speaking over a spoken answer
    # stops it and the Nucleo listens.
    SettingSpec(
        name="AEHUB_BARGE_IN",
        group="voice",
        label="Interrupt by speaking",
        kind="choice",
        default="on",
        help=(
            "on: while an answer is read aloud, speak and it stops, then the Nucleo listens to you. "
            "The microphone is open only while the answer is read, and nothing is sent before you speak."
        ),
        options=("on", "off"),
    ),
    # Home (F7, ADR-028): the broker of the home devices, read on every
    # message. The password is a keyring secret (AEHUB_MQTT_PASSWORD).
    SettingSpec(
        name="AEHUB_MQTT_URL",
        group="home",
        label="MQTT broker",
        kind="text",
        default="",
        help="mqtt://host:1883, or mqtts://host:8883 for TLS.",
        pattern=r"mqtts?://[A-Za-z0-9][A-Za-z0-9.-]{0,252}(:[0-9]{1,5})?/?",
    ),
    SettingSpec(
        name="AEHUB_MQTT_USERNAME",
        group="home",
        label="MQTT user",
        kind="text",
        default="",
        help="Only when the broker asks for one.",
        pattern=r"[A-Za-z0-9_.@-]{1,64}",
    ),
)

SPEC_BY_NAME: Dict[str, SettingSpec] = {spec.name: spec for spec in SPECS}


# Values stored in the database, loaded at startup and after every edit. The
# dict is replaced, never mutated, so a reader always sees one whole version.
_stored: Dict[str, str] = {}

# Values being validated before they are saved (see candidate_values).
_candidate: ContextVar[Optional[Dict[str, str]]] = ContextVar(
    "aehub_candidate_settings",
    default=None,
)


def config_value(name: str, default: Optional[str] = None) -> Optional[str]:
    """
    The current value of a setting: candidate, then database, then
    environment, then `default`.
    """
    candidate = _candidate.get()

    if candidate is not None and name in candidate:
        return candidate[name]

    stored = _stored

    if name in stored:
        return stored[name]

    return os.getenv(name, default)


def source_of(name: str) -> Source:
    if name in _stored:
        return "database"

    if os.getenv(name) is not None:
        return "environment"

    return "default"


def stored_values() -> Dict[str, str]:
    return dict(_stored)


def replace_stored(values: Mapping[str, str]) -> None:
    """
    Install a new version of the database values (unknown names are ignored).
    """
    global _stored
    _stored = {
        name: str(value)
        for name, value in values.items()
        if name in SPEC_BY_NAME
    }


@contextmanager
def candidate_values(values: Mapping[str, Optional[str]]) -> Iterator[None]:
    """
    Read settings as if `values` were saved. None means "not stored", so the
    environment or default shows through. Only this context sees them.
    """
    base = dict(_candidate.get() or {})

    for name, value in values.items():
        if value is None:
            base[name] = os.getenv(name, SPEC_BY_NAME[name].default if name in SPEC_BY_NAME else "")
        else:
            base[name] = value

    token = _candidate.set(base)

    try:
        yield
    finally:
        _candidate.reset(token)


__all__ = [
    "SPECS",
    "SPEC_BY_NAME",
    "SettingGroup",
    "SettingKind",
    "SettingSpec",
    "candidate_values",
    "config_value",
    "replace_stored",
    "source_of",
    "stored_values",
]
