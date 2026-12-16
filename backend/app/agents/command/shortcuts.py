"""
@file backend/app/agents/command/shortcuts.py
@description What a command gets without the engine, or instead of the
run's raw state: an approval decided in a word (ADR-037), an instant
command (V1, ADR-035), the class of a live command announced before any
model call (Z1-B), the question of a run parked on an approval, and the
line of a stopped run.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from app.agent_engine.classes import command_guess
from app.agent_engine.timings import current_timing, estimate
from app.agents.command.channels import _command, _live
from app.agents.command.speech import _voice, clean_text_for_speech
from app.core.event_bus import event_bus
from app.core.messages import translate

logger = logging.getLogger(__name__)


async def _instant_reply(
    text: str,
    principal: Any,
    session_id: str,
    input_channel: str,
) -> Optional[dict[str, Any]]:
    """The reply of an instant command, or None to go on with the engine."""
    from app.instant.runner import try_instant

    try:
        instant = await try_instant(text, principal, session_id, input_channel)
    except Exception:  # noqa: BLE001 - the fast path must never cost the command: the engine takes it
        logger.exception("Instant command failed before running; the engine takes it")
        return None
    if instant is None:
        return None
    return await _instant_answer(instant, session_id, input_channel)


async def _slash_reply(
    text: str,
    principal: Any,
    session_id: str,
    input_channel: str,
) -> tuple[Optional[dict[str, Any]], Optional[str]]:
    """
    A slash command (ADR-113): (reply, None) when it is done or refused with
    no model; (None, prompt) for a model command; (None, None) when the text
    is not a slash command.
    """
    from app.instant.slash import parse, run

    parsed = parse(text)
    if parsed is None:
        return None, None
    instant, prompt = await run(parsed, principal, session_id, input_channel)
    if instant is None:
        return None, prompt
    return await _instant_answer(instant, session_id, input_channel), None


async def _instant_answer(instant: dict[str, Any], session_id: str, input_channel: str) -> dict[str, Any]:
    """The reply of an instant command, spoken when the command was."""
    await event_bus.publish(
        session_id,
        "log",
        f"[System] Instant command {instant['tool']} in {instant['ms']} ms",
    )
    reply = clean_text_for_speech(instant["text"])
    if instant["success"] and input_channel == "voice" and instant["tool"] != "clarify_installed_app":
        # ADR-079: a spoken command is answered "Fatto: ...", by the fast
        # worker when it answers in time, else with the command's own line.
        from app.agent_engine.reply.voice_version import done_line
        from app.core.interface import interface_language

        reply = clean_text_for_speech(await done_line(reply, interface_language()))
    base64_audio, audio_mime = await _voice(reply)
    return {
        "transcription": reply,
        "audio_base64": base64_audio,
        "audio_mime": audio_mime,
        "instant": {
            "tool": instant["tool"],
            "ms": instant["ms"],
            "success": instant["success"],
        },
    }


async def _announce_class(intent: str, role: Optional[str], session_id: str, principal: Any) -> None:
    """
    Z1-B: what the command looks like before any model call ("simple" or
    "long", from the triage's role) and how long such commands took so far,
    for the Nucleo to show at once. Only a live command, which has an id.
    """
    guess = command_guess(intent, role)
    timing = current_timing()
    if timing is not None:
        timing.guess = guess
    command = _command.get()
    if not _live.get() or not command:
        return
    try:
        await event_bus.publish(
            session_id,
            "answer.class",
            {"command_id": command, "guess": guess, "estimate": estimate(guess)},
            workspace_id=getattr(principal, "workspace_id", "") or "",
        )
    except Exception:  # noqa: BLE001 - the announcement never costs the command
        logger.warning("The class of a live command was not published.")


async def _decision_reply(
    text: str,
    principal: Any,
    session_id: str,
    input_channel: str,
) -> Optional[dict[str, Any]]:
    """A few words when the text decides a pending approval, else None."""
    from app.core.interface import interface_language
    from app.instant.approvals import try_decision

    try:
        decided = await try_decision(text, principal, interface_language(), input_channel=input_channel)
    except Exception:  # noqa: BLE001 - a failed check must never cost the command: the engine takes it
        logger.exception("Approval answer failed; the engine takes the text")
        return None
    if decided is None:
        return None

    await event_bus.publish(
        session_id,
        "log",
        f"[System] Approval {decided['decision'] or 'closed'} in a word, {decided['ms']} ms",
    )
    base64_audio, audio_mime = await _voice(decided["text"])
    return {
        "transcription": decided["text"],
        "audio_base64": base64_audio,
        "audio_mime": audio_mime,
        "instant": {"tool": "approval", "ms": decided["ms"], "success": decided["decision"] is not None},
        "decision": decided["decision"],
    }


async def _parked_question(content: Any, principal: Any) -> Optional[str]:
    """The short question of a run that stopped on an approval, else None."""
    if not (isinstance(content, dict) and content.get("status") == "WAITING_APPROVAL"):
        return None
    from app.core.interface import interface_language
    from app.instant.approvals import question_for_run, waiting_question

    language = interface_language()
    try:
        question = await question_for_run(str(content.get("run_id") or ""), principal, language)
    except Exception:  # noqa: BLE001 - the generic question still tells the user to decide
        logger.exception("Question of the parked run not built")
        question = None
    return question or waiting_question(language)


_STOPPED = {
    "it": {
        "CANCELLED": "Comando fermato.",
        "KILL": "Comando fermato dallo stop generale.",
        "LIMIT_EXCEEDED": "Comando fermato: ha superato un limite della run ({reason}).",
        "BUDGET_EXCEEDED": "Comando fermato: budget raggiunto ({reason}).",
        "INTERRUPTED": "Comando interrotto: ÆHub si è riavviato mentre ci lavorava. Ripetilo se ti serve ancora.",
    },
    "en": {
        "CANCELLED": "Command stopped.",
        "KILL": "Command stopped by the global stop.",
        "LIMIT_EXCEEDED": "Command stopped: it went over a run limit ({reason}).",
        "BUDGET_EXCEEDED": "Command stopped: budget reached ({reason}).",
        "INTERRUPTED": "Command interrupted: ÆHub restarted while working on it. Ask again if you still need it.",
    },
}


def _stopped_note(content: Any) -> Optional[str]:
    """
    One line for a run that was stopped (by you, the global stop, a limit,
    the budget or a restart of ÆHub), instead of the run's raw state as the
    answer.
    """
    if not isinstance(content, dict):
        return None
    status = str(content.get("status") or "")
    if status not in ("CANCELLED", "LIMIT_EXCEEDED", "BUDGET_EXCEEDED", "INTERRUPTED"):
        return None
    from app.core.interface import interface_language

    texts = _STOPPED.get(interface_language(), _STOPPED["it"])
    reason = str(content.get("reason") or "")
    if status == "CANCELLED" and "kill switch" in reason.lower():
        return texts["KILL"]
    # "(Budget esaurito: 30 USD su 30 USD)": the sentence ends after the bracket.
    return texts[status].format(reason=translate(reason).rstrip("."))
