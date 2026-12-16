"""
@file backend/app/api/instant.py
@description The slash commands, for the Nucleo's menu (roadmap point 13,
ADR-113).

GET /api/instant/commands   every command with its Italian and English
                            name, how it runs (instant, model, interface),
                            whether it takes words, and whether it acts on
                            the computer; plus whether the computer is in
                            reach and why a model may not answer now.

The texts that describe each command are the app's own (the frontend's
catalogue): here only what the app cannot know by itself.
"""

from __future__ import annotations

import asyncio
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends

from app.api.shapes import Shape
from app.core.security import Principal, resolve_principal

router = APIRouter(
    prefix="/api/instant",
    tags=["instant"],
)


class SlashCommand(Shape):
    id: str
    it: str
    en: str
    kind: Literal["instant", "model", "interface"]
    args: Literal["none", "optional", "required"]
    where: Literal["anywhere", "computer"]


class SlashCommands(Shape):
    commands: List[SlashCommand]
    # False in a container: the commands that act on the computer cannot run.
    computer: bool
    # Why the model may not answer now (the first model error of the
    # configuration check), or None: the model commands say it.
    model_problem: Optional[str] = None


def _model_problem() -> Optional[str]:
    from app.core.messages import translate
    from app.core.settings_service import check_configuration

    for issue in check_configuration():
        # The home devices' errors do not stop a model from answering.
        if issue.severity == "error" and not issue.code.startswith("home_"):
            return str(translate(issue.message))
    return None


@router.get("/commands", response_model=SlashCommands)
async def slash_commands(principal: Principal = Depends(resolve_principal)) -> SlashCommands:
    from app.instant.apps import in_container
    from app.instant.slash import COMMANDS

    del principal
    problem = await asyncio.to_thread(_model_problem)
    return SlashCommands(
        commands=[
            SlashCommand(id=item.id, it=item.it, en=item.en, kind=item.kind, args=item.args, where=item.where)
            for item in COMMANDS
        ],
        computer=not in_container(),
        model_problem=problem,
    )
