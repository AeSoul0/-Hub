"""
@file backend/app/api/command_route.py
@description Which role and model would answer a command, and whether that
model reads images (roadmap point 4b), so the Nucleo can warn before an
image goes to a model that cannot see it.

POST /api/orchestrator/route  {text, role}  ->  {role, model, images}

The role is the one the command would get: the role chosen for it, else
AEHUB_FORCE_ROLE, else triage from the text, which needs no model call
(`routing.triage_role`). The model is the first of that role's chain, the
one in use while it answers. `images` is True or False only where the
adapter or the provider says so (`image_input.py`), else null. Nothing
runs and nothing is sent to a model.
"""

from __future__ import annotations

import asyncio
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException

from app.api.shapes import Shape
from app.core.security import Principal, resolve_principal

router = APIRouter(prefix="/api/orchestrator", tags=["orchestrator"])

# Triage reads the start of a command: a longer text says nothing more.
MAX_TEXT_CHARS = 20_000


class RouteRequest(Shape):
    text: str = ""
    # A role chosen for the command (F8); empty lets triage pick.
    role: str = ""


class CommandRoute(Shape):
    role: str
    # "provider:model", the first of the role's chain.
    model: str
    # Whether that model reads images: null when neither the adapter nor
    # the provider says.
    images: Optional[bool]


@router.post("/route", response_model=CommandRoute)
async def command_route(body: RouteRequest, principal: Principal = Depends(resolve_principal)) -> Dict[str, Any]:
    from app.agent_engine.image_input import model_reads_images
    from app.agent_engine.routing import command_role, triage_role
    from app.llm_config.routing import RoutingConfig, RoutingConfigError

    del principal
    try:
        command_role(body.role)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    role = triage_role(body.text[:MAX_TEXT_CHARS], body.role or None)
    try:
        target = RoutingConfig.from_env().chain(role)[0]
    except RoutingConfigError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    images = await asyncio.to_thread(model_reads_images, target.provider, target.model, True)
    return {"role": role.value, "model": target.label, "images": images}


__all__ = ["router"]
