"""
@file backend/app/api/interface.py
@description The interface of the app (ADR-034).

GET /api/interface   the language of the pages, the language of the chosen
                     voice and whether the notice about the two is on.

Every page reads it at start and again on `interface.changed` (sent when the
settings change from IMPOSTAZIONI or by Aurora). Changes go through
PUT /api/settings (AEHUB_UI_LANGUAGE, AEHUB_VOICE_LANGUAGE_WARNING).
"""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends

from app.api.shapes import Shape
from app.core.interface import interface_state
from app.core.security import Principal, resolve_principal

router = APIRouter(
    prefix="/api/interface",
    tags=["interface"],
)


class WakeWord(Shape):
    """The wake word (N2, ADR-041); "off" when the microphone must be pressed."""

    word: str
    label: str
    threshold: float


class InterfaceVoice(Shape):
    enabled: bool
    engine: str
    name: str
    # The language the chosen voice speaks; None when it cannot be known.
    language: Optional[str]
    # Speaking over a spoken answer stops it (Z6, ADR-066).
    barge_in: bool = True


class InterfaceAttachments(Shape):
    max_files: int
    max_file_mb: float
    max_total_mb: float


class InterfaceState(Shape):
    language: Literal["en", "it"]
    languages: List[Literal["en", "it"]]
    voice_language_warning: bool
    voice: InterfaceVoice
    wake: WakeWord
    attachments: InterfaceAttachments | None = None
    # A message written while Aurora works: queued, steering the answer, or its own run (roadmap point 5).
    busy_messages: Literal["queue", "steer", "parallel"] | None = None


@router.get("", response_model=InterfaceState)
async def get_interface(
    principal: Principal = Depends(resolve_principal),
) -> Dict[str, Any]:
    del principal
    return interface_state()
