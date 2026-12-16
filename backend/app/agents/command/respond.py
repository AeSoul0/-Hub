"""
@file backend/app/agents/command/respond.py
@description generate_ai_response: one command of the Nucleo delegated to
the native Aurora runtime, with its way of answering (live or full, voice
or text), its shortcuts before the engine and the reply built from the
run's last message.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Optional
from uuid import uuid4

from app.agent_engine.timings import current_timing, timing_command
from app.agents.command.channels import (
    DELIVERIES,
    INPUT_CHANNELS,
    OUTPUTS,
    _command,
    _live,
    _model,
    command_id_of,
)
from app.agents.command.live import (
    STILL_WORKING,
    _answer_timeout,
    _clock_out,
    _follow,
    _publish_outcome,
    _publish_reply,
)
from app.agents.command.retry import recovery_command, retry_latest, saved_role
from app.agents.command.shortcuts import (
    _announce_class,
    _decision_reply,
    _instant_reply,
    _parked_question,
    _slash_reply,
    _stopped_note,
)
from app.agents.command.speech import _voice, clean_text_for_speech
from app.contracts.attachments import Attachment
from app.contracts.recovery import RecoveryContext
from app.core.event_bus import event_bus
from app.runtime.aurora import get_aurora_app

logger = logging.getLogger(__name__)


async def generate_ai_response(
    user_intent: str | list[Any],
    system_prompt: str,
    ui_context: str,
    session_id: str,
    principal: Optional[Any] = None,
    input_channel: str = "text",
    role: Optional[str] = None,
    *,
    delivery: str = "full",
    command_id: str = "",
    output: str = "voice",
    attachments: list[Attachment] | None = None,
) -> dict[str, Any]:
    """
    See _generate_ai_response; "live" delivery opens the draft and leaves
    the voice to the Nucleo. command_id is the page's id of a live command:
    its drafts and its end carry it. output "text" (the voice is off,
    ADR-087) answers in writing only: the whole answer, formatted, no
    spoken version and no audio.

    A live command still running after AEHUB_ANSWER_TIMEOUT_SECONDS is not
    stopped (Z1): the reply is STILL_WORKING and the answer follows as an
    event, also when the request itself is cut. The run's own time limit
    still applies.
    """
    if delivery not in DELIVERIES:
        raise ValueError(f"Unknown delivery '{delivery}'.")
    if output not in OUTPUTS:
        raise ValueError(f"Unknown output '{output}'.")
    from app.agent_engine.reply.spoken import replying

    with replying(output == "voice"):
        return await _respond(
            user_intent,
            system_prompt,
            ui_context,
            session_id,
            principal,
            input_channel,
            role,
            delivery=delivery,
            command_id=command_id,
            attachments=attachments,
        )


async def _respond(
    user_intent: str | list[Any],
    system_prompt: str,
    ui_context: str,
    session_id: str,
    principal: Optional[Any],
    input_channel: str,
    role: Optional[str],
    *,
    delivery: str,
    command_id: str,
    attachments: list[Attachment] | None,
) -> dict[str, Any]:
    """generate_ai_response, once its way of answering is set."""
    # What the background follower needs to publish the answer later.
    args = (user_intent, system_prompt, ui_context, session_id)
    kwargs = {"principal": principal, "input_channel": input_channel, "role": role}
    live = delivery == "live"
    token = _live.set(live)
    command_token = _command.set(command_id_of(command_id) if live else "")
    try:
        # The command's clock (Z1): the run keeps it, also in the background.
        with timing_command() as timing:
            work = asyncio.ensure_future(
                _generate_ai_response(
                    user_intent,
                    system_prompt,
                    ui_context,
                    session_id,
                    principal=principal,
                    input_channel=input_channel,
                    role=role,
                    delivery=delivery,
                    **({"attachments": attachments} if attachments else {}),
                )
            )
        work.add_done_callback(lambda done: _clock_out(timing, done))
        try:
            done, _ = await asyncio.wait({work}, timeout=_answer_timeout() if live else None)
        except asyncio.CancelledError:
            # The request went away (the page closed, a proxy cut it).
            if live:
                _follow(work, args, kwargs)
            else:
                work.cancel()
            raise

        if not done:
            _follow(work, args, kwargs)
            return dict(STILL_WORKING)

        try:
            reply = work.result()
        except Exception as exc:
            if live:
                await _publish_outcome(args, kwargs, "answer.failed", {"detail": str(exc)})
            raise
        if live:
            await _publish_reply(args, kwargs, reply)
        return reply
    finally:
        _live.reset(token)
        _command.reset(command_token)


async def _generate_ai_response(
    user_intent: str | list[Any],
    system_prompt: str,
    ui_context: str,
    session_id: str,
    principal: Optional[Any] = None,
    input_channel: str = "text",
    role: Optional[str] = None,
    delivery: str = "full",
    attachments: list[Attachment] | None = None,
) -> dict[str, Any]:
    """
    Delegate an authenticated interaction to the native Aurora runtime.

    delivery "live" (N1): a draft of the answer is published while the model
    writes, and the reply has no audio: the Nucleo speaks it sentence by
    sentence. "full": the reply carries the spoken answer, as before.

    input_channel is "voice" when the intent is a transcript (ADR-021).
    role is the worker role chosen for this command (F8); None lets triage
    pick.

    The caller must provide an explicit Principal. The principal is preserved
    unchanged through the compatibility facade and native AgentRuntime.
    """
    if isinstance(
        user_intent,
        list,
    ):
        if not user_intent:
            raise ValueError(
                "User intent cannot be empty."
            )

        first_item = user_intent[0]

        if isinstance(
            first_item,
            dict,
        ):
            intent_str = str(
                first_item.get(
                    "text",
                    "",
                )
            )
        else:
            intent_str = str(
                first_item
            )
    else:
        intent_str = str(
            user_intent
        )

    if not intent_str.strip():
        raise ValueError(
            "User intent cannot be empty."
        )

    if principal is None:
        raise ValueError(
            "Missing principal. Execution denied."
        )

    if input_channel not in INPUT_CHANNELS:
        raise ValueError(
            f"Unknown input channel '{input_channel}'."
        )

    del ui_context

    # ADR-037: while an approval waits, "sì" or "no" decides it at once.
    # V1 (ADR-035): a simple command ("apri Spotify", "accendi la luce della
    # cucina") runs at once, without the engine. Anything else returns None.
    if isinstance(user_intent, str):
        command = recovery_command(intent_str)
        if command is not None:
            from app.agent_engine.reply.spoken import reply_by_voice

            language, mode = command
            async with retry_latest(principal, language, mode) as retry:
                if isinstance(retry, str):
                    audio, mime = await _voice(retry)
                    return {
                        "transcription": retry,
                        "audio_base64": audio,
                        "audio_mime": mime,
                        "written": not reply_by_voice(),
                    }
                return await _execute_intent(
                    intent_str if mode == "analyze" else retry.description or "",
                    system_prompt,
                    retry.session_id,
                    principal,
                    input_channel,
                    role or saved_role(retry),
                    delivery,
                    retry_of=retry.run_id,
                    attachments=attachments if attachments else (None if mode == "analyze" else retry.attachments),
                    recovery={"mode": mode, "evidence": f"Original task: {(retry.description or '')[:400]}\n{retry.evidence}"},
                )

    if isinstance(user_intent, str):
        # ADR-113: "/timer 10" runs at once, with no model; "/cerca ..." asks the engine.
        slash_answer, slash_prompt = await _slash_reply(intent_str, principal, session_id, input_channel)
        if slash_answer is not None:
            timing = current_timing()
            if timing is not None:
                timing.request_class = "instant"
            return slash_answer
        if slash_prompt is not None:
            intent_str = slash_prompt

    if isinstance(user_intent, str) and not attachments:
        timing = current_timing()
        decided = await _decision_reply(intent_str, principal, session_id, input_channel)
        if decided is not None:
            # It resumes work already started: out of the medians (Z1).
            if timing is not None:
                timing.counted = False
            return decided
        instant = await _instant_reply(intent_str, principal, session_id, input_channel)
        if instant is not None:
            if timing is not None:
                timing.request_class = "instant"
            return instant

    return await _execute_intent(
        intent_str, system_prompt, session_id, principal, input_channel, role, delivery, attachments=attachments,
    )


async def _execute_intent(
    intent_str: str,
    system_prompt: str,
    session_id: str,
    principal: Any,
    input_channel: str,
    role: Optional[str],
    delivery: str,
    *,
    retry_of: str | None = None,
    attachments: list[Attachment] | None = None,
    recovery: RecoveryContext | None = None,
) -> dict[str, Any]:
    await event_bus.publish(
        session_id,
        "log",
        (
            "[System] Routing intent to "
            "A.U.R.O.R.A. Core: "
            f"{intent_str[:30]}..."
        ),
    )

    await _announce_class(intent_str, role, session_id, principal)

    initial_state = {
        "messages": [
            {
                "role": "user",
                "content": intent_str,
            }
        ],
        "session_id": session_id,
        "current_intent": intent_str,
        "principal": principal,
        "system_prompt": system_prompt,
        "input_channel": input_channel,
        "role": role,
        # The model chosen in the Nucleo (roadmap point 6), if any.
        "model": _model.get() or None,
    }
    if retry_of is not None:
        initial_state.update(run_id=str(uuid4()), retry_of=retry_of)
    if recovery is not None:
        initial_state["recovery"] = recovery
    if attachments:
        initial_state["attachments"] = attachments

    from app.agent_engine.reply.spoken import collecting_spoken, spoken_answer
    from app.agent_engine.reply.streaming import DraftStream, streaming_answer

    draft = (
        DraftStream(session_id, getattr(principal, "workspace_id", "") or "", _command.get())
        if delivery == "live"
        else None
    )

    from app.agent_engine.reply.steering import steering

    try:
        app_instance = await get_aurora_app()

        # A live command takes the messages written while it runs (roadmap point 5).
        async with steering(
            getattr(principal, "id", "") if draft is not None else "",
            draft.command_id if draft is not None else "",
            session_id,
            getattr(principal, "workspace_id", "") or "",
        ):
            with streaming_answer(draft), collecting_spoken() as slot:
                final_state = await app_instance.ainvoke(
                    initial_state,
                    config={
                        "configurable": {
                            "thread_id": session_id,
                        },
                        "recursion_limit": 15,
                    },
                )

        messages = final_state.get(
            "messages",
            [],
        )

        if not messages:
            raise RuntimeError(
                "Aurora runtime returned no messages."
            )

        last_message = messages[-1]

        # A run waiting on the owner answers with one short question
        # (ADR-037), not with its state.
        question = await _parked_question(getattr(last_message, "content", None), principal)
        if question is not None:
            base64_audio, audio_mime = await _voice(question)
            return {
                "transcription": question,
                "audio_base64": base64_audio,
                "audio_mime": audio_mime,
                "awaiting_approval": True,
            }

        # A stopped run: a line saying so, not its state as the answer.
        stopped = _stopped_note(
            last_message.get("content") if isinstance(last_message, dict) else getattr(last_message, "content", None)
        )
        if stopped is not None:
            return {"transcription": "", "audio_base64": "", "audio_mime": "", "stopped": stopped}

        if isinstance(
            last_message,
            dict,
        ):
            ai_response_text = str(
                last_message.get(
                    "content",
                    "",
                )
            )
        else:
            ai_response_text = str(
                getattr(
                    last_message,
                    "content",
                    last_message,
                )
            )

    except Exception:
        logger.exception("Aurora runtime execution error")
        raise

    from app.agent_engine.reply.spoken import reply_by_voice, split_spoken

    if not reply_by_voice():
        # Voice off (ADR-087): the whole answer, written, as the model
        # formatted it; no spoken version, no audio.
        written: dict[str, Any] = {
            "transcription": slot.full or split_spoken(ai_response_text)[0],
            "audio_base64": "",
            "audio_mime": "",
            "written": True,
        }
        if slot.run_id or final_state.get("run_id"):
            written["run_id"] = slot.run_id or final_state.get("run_id")
        return written

    # Z2b: the conversation shows and the voice says the spoken version; the
    # full answer, with every step, is in the run's history.
    from app.core.interface import interface_language

    if slot.spoken is not None:
        spoken, more = slot.spoken, slot.more
    else:
        _, spoken, more = spoken_answer(ai_response_text, interface_language())

    spoken_whole = draft is not None and draft.spoken_whole
    if slot.by_rule and slot.full and not spoken_whole:
        # ADR-079: a report with no spoken version of its own is said as
        # the fast worker rewrites it, not as its first sentence.
        from app.agent_engine.reply.voice_version import voice_version

        spoken = await voice_version(slot.full, interface_language()) or spoken

    clean_response = clean_text_for_speech(
        spoken
    )

    # Best effort: without the speech engine the written reply still arrives.
    base64_audio, audio_mime = await _voice(
        clean_response
    )

    reply: dict[str, Any] = {
        "transcription": clean_response,
        "audio_base64": base64_audio,
        "audio_mime": audio_mime,
    }
    if spoken_whole:
        # Said sentence by sentence while it was written: not again.
        reply["spoken_live"] = True
    run_id = slot.run_id or final_state.get("run_id")
    if run_id:
        reply["run_id"] = run_id
        # The run's history says more than the conversation.
        reply["full_in_run"] = more
    return reply


__all__ = ["generate_ai_response"]
