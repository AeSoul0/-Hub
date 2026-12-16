"""
@file backend/app/core/settings_service.py
@description Load, validate and save the Control Plane settings; check the
whole configuration with clear messages (M12).

- load_settings(db): installs the stored values (startup, after each save).
- validate_changes(changes): field errors, then the routing rules (the Critic
  must differ from every Worker) on the would-be configuration.
- save_settings(db, changes, principal): audit entry first (fail closed), then
  the rows; the engine is rebuilt on the next request.
- check_configuration(): what blocks a run (errors), what may surprise the
  user (warnings) and what is off (info).
"""

from __future__ import annotations

import json
import logging
import math
import os
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Dict, List, Literal, Mapping, Optional

from sqlalchemy.orm import Session as DBSession

from app.core.clock import utc_now
from app.core.runtime_config import (
    SPEC_BY_NAME,
    SPECS,
    candidate_values,
    config_value,
    replace_stored,
    source_of,
)
from app.domain.models.settings import AppSetting
from app.llm_config.providers import PLAN_PROVIDERS, PROVIDER_KEYS

logger = logging.getLogger(__name__)

ONBOARDING_KEY = "_onboarding_completed_at"
MAX_VALUE_LENGTH = 10_000

# PROVIDER_KEYS: provider -> the environment variable holding its key
# (ADR-032). The local provider (a server on this machine) needs none.

SECRETS = (
    ("OPENAI_API_KEY", "OpenAI API key", "models with the openai provider"),
    ("OPENROUTER_API_KEY", "OpenRouter API key", "models with the openrouter provider"),
    ("GROQ_API_KEY", "Groq API key", "models with the groq provider (optional)"),
    ("ANTHROPIC_API_KEY", "Anthropic API key", "models with the anthropic provider (optional)"),
    ("GEMINI_API_KEY", "Google Gemini API key", "models with the google provider (optional)"),
    ("MISTRAL_API_KEY", "Mistral API key", "models with the mistral provider (optional)"),
    ("AEHUB_MQTT_PASSWORD", "MQTT broker password", "home devices (optional)"),
    ("AEHUB_LOCAL_API_KEY", "Local server key", "models with the local provider (optional)"),
    ("ELEVENLABS_API_KEY", "ElevenLabs API key", "the cloud voice (optional)"),
    ("XAI_API_KEY", "SpaceXAI (xAI) API key", "the SpaceXAI cloud voice (optional, ADR-038)"),
    ("AEHUB_MCP_TOKENS", "MCP server tokens", "MCP servers that need a login, as host=token (optional, ADR-033)"),
    ("GOOGLE_CLIENT_ID", "Google OAuth client id", "Google Calendar and Gmail (optional, ADR-046)"),
    ("GOOGLE_CLIENT_SECRET", "Google OAuth client secret", "Google Calendar and Gmail (optional, ADR-046)"),
    ("GOOGLE_REFRESH_TOKEN", "Google account token", "the connected Google account; STRUMENTI → Google writes it (optional, ADR-046)"),
)

SETUP_HINT = "Add it with: python scripts/aehub.py setup, then restart with: python scripts/aehub.py up."

Severity = Literal["error", "warning", "info"]


class SettingsValidationError(ValueError):
    def __init__(self, errors: Dict[str, str]) -> None:
        super().__init__("; ".join(f"{name}: {message}" for name, message in errors.items()))
        self.errors = errors


@dataclass(frozen=True)
class ConfigIssue:
    code: str
    severity: Severity
    message: str
    setting: Optional[str] = None
    # The values inside the message, so the frontend can say it in Italian.
    params: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        from app.core.messages import translate

        view = asdict(self)
        # An error inside a value ("Device file x not found.") in the
        # language of the interface, like every other message (Z2).
        view["params"] = {name: translate(value) for name, value in self.params.items()}
        return view


# ==============================================================================
# LOAD AND SAVE
# ==============================================================================


def load_settings(db: DBSession) -> None:
    rows = db.query(AppSetting).all()
    replace_stored({row.key: row.value for row in rows if row.key in SPEC_BY_NAME})


def _check_value(name: str, value: str) -> Optional[str]:
    spec = SPEC_BY_NAME[name]

    if len(value) > MAX_VALUE_LENGTH:
        return "The value is too long."

    if spec.kind == "choice" and value not in spec.options:
        return f"Choose one of: {', '.join(spec.options)}."

    if spec.pattern and not re.fullmatch(spec.pattern, value):
        return "The value does not have the expected form."

    try:
        if spec.kind == "roles":
            parsed = json.loads(value)
            if not isinstance(parsed, dict):
                return "Role routing must be a JSON object."

        elif spec.kind == "prices":
            from app.llm_config.pricing import parse_prices

            parse_prices(value)

        elif name == "AEHUB_MODEL_CONTEXT":
            from app.llm_config.context_window import parse_windows

            parse_windows(value)

        elif spec.kind == "apps":
            from app.instant.apps import parse_apps

            parse_apps(value)

        elif spec.kind == "folders":
            from app.core.guardrails import parse_agent_folders

            missing = [folder for folder in parse_agent_folders(value) if not os.path.isdir(os.path.expanduser(folder))]
            if missing:
                return f"These folders do not exist here: {', '.join(missing)}."

        elif spec.kind == "price_pair":
            from app.llm_config.pricing import parse_price_pair

            parse_price_pair(value)

        elif spec.kind in {"number", "integer", "ratio"}:
            number = int(value) if spec.kind == "integer" else float(value)

            if not math.isfinite(number) or number < 0:
                return "Enter a number greater than or equal to 0."

            if spec.kind == "ratio" and not 0 < number <= 1:
                return "Enter a number between 0 and 1."

            if spec.minimum is not None and number < spec.minimum:
                return f"Enter at least {spec.minimum:g}."

            if spec.maximum is not None and number > spec.maximum:
                return f"Enter at most {spec.maximum:g}."

    except ValueError as exc:
        if spec.kind in {"number", "ratio"}:
            return "Enter a number."
        if spec.kind == "integer":
            return "Enter a whole number."
        if spec.kind == "roles":
            return "Role routing is not valid JSON."
        return str(exc)

    return None


def normalize_changes(changes: Mapping[str, Optional[str]]) -> Dict[str, Optional[str]]:
    """
    Trim values; an empty value means "back to the environment or default".
    """
    unknown = sorted(set(changes) - set(SPEC_BY_NAME))

    if unknown:
        raise SettingsValidationError({name: "Unknown setting." for name in unknown})

    normalized: Dict[str, Optional[str]] = {}

    for name, value in changes.items():
        value = None if value is None else str(value).strip()
        normalized[name] = value or None

    return normalized


# The settings the model routing is built from (RoutingConfig.from_env).
ROUTING_SETTINGS = frozenset({"OPENAI_MODEL", "AEHUB_CHECKER_MODEL", "AEHUB_MODEL_ROLES"})


def validate_changes(changes: Mapping[str, Optional[str]]) -> Dict[str, Optional[str]]:
    """
    Return the normalized changes or raise SettingsValidationError.
    """
    from app.llm_config.routing import (
        RoutingConfig,
        RoutingConfigError,
        validate_critic_independence,
    )

    normalized = normalize_changes(changes)
    errors = {
        name: message
        for name, value in normalized.items()
        if value is not None and (message := _check_value(name, value))
    }

    if errors:
        raise SettingsValidationError(errors)

    # Only a change to the models can break the routing. On a new install the
    # Critic still shares the worker's model until the owner picks one, and
    # that must not block the language, the app list or any other setting.
    if ROUTING_SETTINGS.intersection(normalized):
        with candidate_values(normalized):
            try:
                validate_critic_independence(RoutingConfig.from_env())
            except RoutingConfigError as exc:
                raise SettingsValidationError({"routing": str(exc)}) from exc

    return normalized


def save_settings(
    db: DBSession,
    changes: Mapping[str, Optional[str]],
    principal_id: str,
    workspace_id: str,
) -> Dict[str, Optional[str]]:
    """
    Validate and store `changes` (None removes the stored value). The audit
    entry is written first: a change that cannot be audited is not applied.
    """
    from app.runtime.audit_chain import append_audit_record

    normalized = validate_changes(changes)

    if not normalized:
        return normalized

    append_audit_record(
        db,
        session_id="control-plane",
        principal_id=principal_id,
        workspace_id=workspace_id,
        tool_name="settings.update",
        risk="high",
        decision="ALLOW",
        success=True,
        execution_result=json.dumps(normalized, sort_keys=True, ensure_ascii=False),
    )

    for name, value in normalized.items():
        row = db.get(AppSetting, name)

        if value is None:
            if row is not None:
                db.delete(row)
            continue

        if row is None:
            db.add(AppSetting(key=name, value=value, updated_by=principal_id))
        else:
            row.value = value
            row.updated_by = principal_id

    db.commit()
    load_settings(db)
    rebuild_engine()

    return normalized


# What the engine built from the settings registers to forget it (ADR-081):
# the engine, the Aurora graph, the circuit breakers. The core never imports
# the engine; a part that was never loaded has nothing to forget.
_ENGINE_RESETS: List[Callable[[], None]] = []


def on_engine_rebuild(reset: Callable[[], None]) -> Callable[[], None]:
    """Register a reset to run when the model settings change (usable as a decorator)."""
    if reset not in _ENGINE_RESETS:
        _ENGINE_RESETS.append(reset)
    return reset


def rebuild_engine() -> None:
    """
    The next request builds the engine from the new model settings.
    """
    for reset in _ENGINE_RESETS:
        reset()


# ==============================================================================
# ONBOARDING
# ==============================================================================


def onboarding_completed_at(db: DBSession) -> Optional[str]:
    row = db.get(AppSetting, ONBOARDING_KEY)
    return row.value if row is not None else None


def complete_onboarding(db: DBSession, principal_id: str) -> str:
    """
    Mark the first-run setup done. Refused while a configuration error would
    stop every run.
    """
    blocking = [issue for issue in check_configuration() if issue.severity == "error"]

    if blocking:
        raise SettingsValidationError({issue.code: issue.message for issue in blocking})

    completed_at = utc_now().isoformat()
    row = db.get(AppSetting, ONBOARDING_KEY)

    if row is None:
        db.add(AppSetting(key=ONBOARDING_KEY, value=completed_at, updated_by=principal_id))
    else:
        row.value = completed_at
        row.updated_by = principal_id

    db.commit()
    return completed_at


# ==============================================================================
# CONFIGURATION CHECK
# ==============================================================================


def _env_set(name: str) -> bool:
    return bool((os.getenv(name) or "").strip())


def check_configuration() -> List[ConfigIssue]:
    """
    Everything that would stop or surprise a run, with how to fix it.
    """
    from app.core.guardrails import allowed_directories
    from app.llm_config.pricing import FALLBACK_PRICE, price_for
    from app.llm_config.routing import (
        RoutingConfig,
        RoutingConfigError,
        validate_critic_independence,
    )

    issues: List[ConfigIssue] = []

    try:
        routing = RoutingConfig.from_env()
    except RoutingConfigError as exc:
        issues.append(ConfigIssue("routing_invalid", "error", str(exc), "AEHUB_MODEL_ROLES", {"error": str(exc)}))
        routing = None

    if routing is not None:
        # Reported with the other issues below, so every problem shows at once.
        try:
            validate_critic_independence(routing)
        except RoutingConfigError as exc:
            issues.append(ConfigIssue("routing_invalid", "error", str(exc), "AEHUB_CHECKER_MODEL", {"error": str(exc)}))

    if routing is not None:
        roles_by_provider: Dict[str, List[str]] = {}
        models = set()

        for role, chain in routing.chains.items():
            for target in chain:
                roles_by_provider.setdefault(target.provider, [])
                if role.value not in roles_by_provider[target.provider]:
                    roles_by_provider[target.provider].append(role.value)
                # Plans cost no tokens (ADR-092, ADR-100); a price of the owner's or LiteLLM's is not estimated.
                if target.provider not in PLAN_PROVIDERS and price_for(target.model, target.provider)[2]:
                    models.add(target.model)

        for provider, roles in sorted(roles_by_provider.items()):
            if provider == "chatgpt":
                from app.llm_config import chatgpt_plan

                if not chatgpt_plan.signed_in():
                    issues.append(
                        ConfigIssue(
                            "chatgpt_signed_out",
                            "error",
                            f"The ChatGPT plan is used by {', '.join(roles)}, but it is not connected: "
                            "SETTINGS → Models → Continue with ChatGPT.",
                            params={"roles": ", ".join(roles)},
                        )
                    )
                continue

            if provider == "claude_code":
                from app.llm_config import claude_code

                problem = claude_code.config_issue(roles)
                if problem is not None:
                    code, message, values = problem
                    issues.append(ConfigIssue(code, "error", message, params=values))
                continue

            key = PROVIDER_KEYS.get(provider)

            if key and not _env_set(key):
                issues.append(
                    ConfigIssue(
                        "provider_key_missing",
                        "error",
                        f"The {provider} provider is used by {', '.join(roles)}, but {key} "
                        f"is not set. {SETUP_HINT}",
                        params={"provider": provider, "roles": ", ".join(roles), "key": key},
                    )
                )

        from app.llm_config.context_window import DEFAULT_LOCAL_WINDOW, DEFAULT_WINDOW, window_known
        from app.llm_config.routing import Role

        # ADR-087: a model whose window is a guess bounds the context budget with it.
        guessed = sorted(
            {
                target.label
                for role in (Role.ARCHITECT, Role.RESEARCH, Role.FAST_WORKER, Role.CRITIC)
                for target in routing.chain(role)
                if not window_known(target.model, target.provider)
            }
        )
        if guessed:
            issues.append(
                ConfigIssue(
                    "window_unknown",
                    "info",
                    f"The context window of {', '.join(guessed)} is not known: ÆHub assumes "
                    f"{DEFAULT_WINDOW:,} tokens for a cloud model and {DEFAULT_LOCAL_WINDOW:,} for a local one. "
                    "Set the real value in AEHUB_MODEL_CONTEXT.",
                    "AEHUB_MODEL_CONTEXT",
                    {
                        "models": ", ".join(guessed),
                        "cloud": f"{DEFAULT_WINDOW:,}",
                        "local": f"{DEFAULT_LOCAL_WINDOW:,}",
                    },
                )
            )

        unpriced = sorted(models)

        if unpriced:
            fallback_price = config_value("AEHUB_DEFAULT_MODEL_PRICE") or "%g,%g" % FALLBACK_PRICE
            issues.append(
                ConfigIssue(
                    "price_missing",
                    "warning",
                    f"No price for {', '.join(unpriced)}: the cost is estimated with the price "
                    f"of an unlisted model ({fallback_price} "
                    "USD per 1M tokens), so spend and budget are approximate.",
                    "AEHUB_MODEL_PRICES",
                    {"models": ", ".join(unpriced), "price": fallback_price},
                )
            )

    try:
        run_cost = float(config_value("AEHUB_RUN_MAX_COST", "2.0") or "2.0")
        monthly = float(config_value("AEHUB_MONTHLY_BUDGET", "30.0") or "30.0")
    except ValueError:
        run_cost = monthly = 0.0

    if run_cost > 0 and monthly > 0 and run_cost > monthly:
        issues.append(
            ConfigIssue(
                "run_cost_above_budget",
                "warning",
                f"One run may cost up to ${run_cost:g}, more than the monthly budget of ${monthly:g}.",
                "AEHUB_RUN_MAX_COST",
                {"run_cost": f"{run_cost:g}", "monthly": f"{monthly:g}"},
            )
        )

    workspace = allowed_directories()[0]

    if not workspace.is_dir():
        issues.append(
            ConfigIssue(
                "workspace_missing",
                "warning",
                f"The working folder {workspace} does not exist: file tools will fail. "
                "Choose it with: python scripts/aehub.py setup.",
                params={"folder": str(workspace)},
            )
        )
    elif not os.access(workspace, os.W_OK):
        issues.append(
            ConfigIssue(
                "workspace_read_only",
                "warning",
                f"The working folder {workspace} is not writable.",
                params={"folder": str(workspace)},
            )
        )

    from app.voice.engines import missing_packages, voice_enabled

    if not voice_enabled():
        issues.append(
            ConfigIssue(
                "voice_disabled",
                "info",
                "Voice is off (AEHUB_VOICE=off).",
            )
        )
    elif missing_packages():
        issues.append(
            ConfigIssue(
                "voice_disabled",
                "warning",
                f"Voice needs {', '.join(missing_packages())}: install the backend requirements.",
                params={"packages": ", ".join(missing_packages())},
            )
        )

    if voice_enabled() and config_value("AEHUB_TTS_ENGINE", "piper") == "elevenlabs":
        if not _env_set("ELEVENLABS_API_KEY"):
            issues.append(
                ConfigIssue(
                    "voice_cloud_key_missing",
                    "warning",
                    "The ElevenLabs voice is chosen but ELEVENLABS_API_KEY is not set: "
                    "replies are spoken by Piper.",
                    "AEHUB_TTS_ENGINE",
                )
            )
        elif not config_value("AEHUB_ELEVENLABS_VOICE"):
            issues.append(
                ConfigIssue(
                    "voice_cloud_voice_missing",
                    "warning",
                    "The ElevenLabs voice is chosen but no voice is selected: replies are spoken by Piper.",
                    "AEHUB_ELEVENLABS_VOICE",
                )
            )

    if (
        voice_enabled()
        and config_value("AEHUB_TTS_ENGINE", "piper") == "spacexai"
        and not _env_set("XAI_API_KEY")
    ):
        issues.append(
            ConfigIssue(
                "voice_spacexai_key_missing",
                "warning",
                "The SpaceXAI voice is chosen but XAI_API_KEY is not set: replies are spoken by Piper.",
                "AEHUB_TTS_ENGINE",
            )
        )

    from app.voice.wake import missing_own_model

    own_model = missing_own_model()
    if own_model:
        issues.append(
            ConfigIssue(
                "voice_wake_model_missing",
                "warning",
                f"The wake word is aurora but there is no model at {own_model}: the Nucleo cannot listen for it.",
                "AEHUB_WAKE_WORD",
                params={"path": own_model},
            )
        )

    from app.home.devices import DeviceConfigError
    from app.home.mqtt import MqttNotConfigured, broker
    from app.home.store import load_devices

    try:
        devices = load_devices()
    except DeviceConfigError as exc:
        issues.append(ConfigIssue("home_devices_invalid", "error", f"Home devices are off: {exc}", params={"error": str(exc)}))
        devices = {}

    if devices:
        try:
            broker()
        except MqttNotConfigured as exc:
            issues.append(
                ConfigIssue(
                    "home_broker_missing",
                    "error",
                    f"{len(devices)} home devices declared, but: {exc}",
                    params={"devices": str(len(devices)), "error": str(exc)},
                )
            )

    return issues


def log_configuration_issues() -> List[ConfigIssue]:
    """
    Startup report: one line per issue, so `docker compose logs backend`
    says what to fix.
    """
    issues = check_configuration()

    for issue in issues:
        level = {"error": logging.ERROR, "warning": logging.WARNING}.get(issue.severity, logging.INFO)
        logger.log(level, "Configuration %s: %s", issue.severity, issue.message)
        print(f"[CONFIG {issue.severity.upper()}] {issue.message}")

    return issues


# ==============================================================================
# VIEW
# ==============================================================================


def routed_models() -> List[Dict[str, object]]:
    """
    Every model the current routing can call, with its roles and whether it
    has a configured price. Empty when the routing is invalid.
    """
    from app.llm_config.price_catalog import price_of
    from app.llm_config.pricing import price_for, price_in_use
    from app.llm_config.routing import RoutingConfig, RoutingConfigError

    try:
        routing = RoutingConfig.from_env()
    except RoutingConfigError:
        return []

    models: Dict[str, Dict[str, object]] = {}
    providers: Dict[str, List[str]] = {}
    roles: Dict[str, List[str]] = {}

    for role, chain in routing.chains.items():
        for target in chain:
            if target.model not in models:
                providers[target.model] = []
                roles[target.model] = []
                models[target.model] = {
                    "model": target.model,
                    "providers": providers[target.model],
                    "roles": roles[target.model],
                    "priced": True,
                }
                # The price in use and where it comes from (point 8).
                models[target.model]["price"] = price_in_use(target.model, target.provider)
            if target.provider not in PLAN_PROVIDERS and price_for(target.model, target.provider)[2]:
                models[target.model]["priced"] = False
            if target.provider not in providers[target.model]:
                providers[target.model].append(target.provider)
            if role.value not in roles[target.model]:
                roles[target.model].append(role.value)

    for model, entry in models.items():
        rates = {price_of(provider, model) for provider in providers[model] if provider not in PLAN_PROVIDERS}
        rate = next(iter(rates)) if len(rates) == 1 else None
        entry["catalog_price"] = {"input": rate[0], "output": rate[1]} if rate is not None else None
    return sorted(models.values(), key=lambda entry: str(entry["model"]))


def role_view() -> Dict[str, Dict[str, object]]:
    """
    Each role's chain as the engine would use it now, and whether it is set
    in AEHUB_MODEL_ROLES ("custom") or falls back to the default model. Empty
    chains when the routing is invalid (the issue says why).
    """
    from app.llm_config.routing import Role, RoutingConfig, RoutingConfigError

    try:
        routing: Optional[RoutingConfig] = RoutingConfig.from_env()
    except RoutingConfigError:
        routing = None

    try:
        configured = json.loads(config_value("AEHUB_MODEL_ROLES") or "{}")
    except ValueError:
        configured = {}

    if not isinstance(configured, dict):
        configured = {}

    return {
        role.value: {
            "chain": [target.label for target in routing.chain(role)] if routing else [],
            "custom": role.value in configured,
        }
        for role in Role
    }


def _claude_code_connected() -> bool:
    from app.llm_config import claude_code

    status = claude_code.cached_status()
    return bool(status and status["plan"])


def _vibe_signed_in() -> bool:
    from app.llm_config import vibe

    status = vibe.cached_status()
    return bool(status and status["signed_in"])


def _gemini_plan_signed_in() -> bool:
    from app.llm_config import gemini_plan

    status = gemini_plan.cached_status()
    return bool(status and status["signed_in"])


def _chatgpt_connected() -> bool:
    from app.llm_config import chatgpt_plan

    return chatgpt_plan.signed_in()


def provider_view() -> Dict[str, Dict[str, object]]:
    """
    Whether each provider can be called: its key (never the value) and, for
    the local one, the server address.
    """
    return {
        **{provider: {"key": _env_set(variable), "needs_key": True} for provider, variable in PROVIDER_KEYS.items()},
        "local": {
            "key": _env_set("AEHUB_LOCAL_API_KEY"),
            "needs_key": False,
            "base_url": config_value("AEHUB_LOCAL_BASE_URL") or "http://localhost:11434/v1",
        },
        # The ChatGPT plan: signed in from SETTINGS, no key (ADR-092).
        "chatgpt": {"key": _chatgpt_connected(), "needs_key": False},
        # The Claude plan: Claude Code signed in by the owner, no key (ADR-100).
        "claude_code": {"key": _claude_code_connected(), "needs_key": False},
        # The Mistral plan: Vibe with a key of this computer, no key here (ADR-101).
        "vibe": {"key": _vibe_signed_in(), "needs_key": False},
        # The Gemini plan: Antigravity signed in by the owner, no key here (ADR-102).
        "gemini_plan": {"key": _gemini_plan_signed_in(), "needs_key": False},
    }


def settings_view(db: DBSession) -> Dict[str, object]:
    """
    What the Settings page shows. Secrets appear only as configured or not.
    """
    from app.core.guardrails import allowed_directories

    issues = check_configuration()
    completed_at = onboarding_completed_at(db)
    workspace = allowed_directories()[0]

    return {
        "models": routed_models(),
        "roles": role_view(),
        "providers": provider_view(),
        "workspace": {"path": str(workspace), "exists": workspace.is_dir()},
        "settings": [
            {
                "name": spec.name,
                "group": spec.group,
                "label": spec.label,
                "kind": spec.kind,
                "help": spec.help,
                "default": spec.default,
                "value": config_value(spec.name, spec.default) or "",
                "source": source_of(spec.name),
                "options": list(spec.options),
            }
            for spec in SPECS
        ],
        "secrets": [
            {"name": name, "label": label, "used_for": used_for, "configured": _env_set(name)}
            for name, label, used_for in SECRETS
        ],
        "issues": [issue.to_dict() for issue in issues],
        "ready": not any(issue.severity == "error" for issue in issues),
        "onboarding": {
            "completed": completed_at is not None,
            "completed_at": completed_at,
        },
    }


__all__ = [
    "ConfigIssue",
    "SettingsValidationError",
    "check_configuration",
    "complete_onboarding",
    "load_settings",
    "log_configuration_issues",
    "onboarding_completed_at",
    "rebuild_engine",
    "save_settings",
    "settings_view",
    "validate_changes",
]
