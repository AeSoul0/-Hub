"""
@file backend/app/api/manual.py
@description The documentation in the app (roadmap point 15, ADR-115).

GET /api/manual                the pages, by group, with their headings
GET /api/manual/page?path=     one page: its Markdown and headings
GET /api/manual/search?q=      the sections that hold the words, best first
GET /api/manual/image?path=    a picture a page shows (png, jpg, gif, webp)

Only to this computer: a request whose address is not loopback (127.0.0.1,
::1), or that a proxy forwarded for another address, is refused with 403,
whatever the session. The session is still required (the /api/ middleware).
The pages are text the repository ships, never the user's data, and they are
sent as Markdown: the app renders them without HTML (skipHtml).
"""

from __future__ import annotations

import ipaddress
import re
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response

from app.api.shapes import Shape
from app.core.messages import translate
from app.core.security import Principal, resolve_principal
from app.manual import library

router = APIRouter(prefix="/api/manual", tags=["manual"])

NOT_AVAILABLE = "The documentation is not available in this installation."
_FORWARDED_FOR = re.compile(r"for=\"?\[?([^\]\";,]+)", re.IGNORECASE)


def _loopback(address: str) -> bool:
    address = address.strip()
    if address.lower() == "localhost":
        return True
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        return False
    mapped = getattr(parsed, "ipv4_mapped", None)
    return bool(parsed.is_loopback or (mapped is not None and mapped.is_loopback))


def from_this_computer(request: Request) -> bool:
    """The request comes from loopback, and no proxy forwarded it for anyone else."""
    if request.client is None or not _loopback(request.client.host):
        return False
    forwarded: List[str] = []
    for name in ("x-forwarded-for", "x-real-ip"):
        forwarded += [part for part in request.headers.get(name, "").split(",") if part.strip()]
    forwarded += _FORWARDED_FOR.findall(request.headers.get("forwarded", ""))
    return all(_loopback(address) for address in forwarded)


def only_this_computer(request: Request) -> None:
    if not from_this_computer(request):
        raise HTTPException(
            status_code=403, detail=translate("The documentation opens only on the computer ÆHub runs on (127.0.0.1).")
        )


class ManualHeading(Shape):
    level: int
    text: str
    slug: str


class ManualPageEntry(Shape):
    path: str
    group: str
    title: str
    headings: List[ManualHeading]


class ManualIndex(Shape):
    available: bool
    groups: List[str]
    pages: List[ManualPageEntry]


class ManualPage(Shape):
    path: str
    group: str
    title: str
    text: str
    headings: List[ManualHeading]


class ManualHit(Shape):
    path: str
    title: str
    group: str
    heading: str
    anchor: str
    snippet: str


class ManualSearch(Shape):
    query: str
    hits: List[ManualHit]


def _headings(item: library.Page, deepest: int = 6) -> List[ManualHeading]:
    return [
        ManualHeading(level=heading.level, text=heading.text, slug=heading.slug)
        for heading in item.headings
        if heading.level <= deepest
    ]


def _fail(error: library.ManualError) -> HTTPException:
    return HTTPException(status_code=error.status, detail=translate(str(error)))


@router.get("", response_model=ManualIndex, dependencies=[Depends(only_this_computer)])
def manual_index(_principal: Principal = Depends(resolve_principal)) -> ManualIndex:
    """Every page with its headings down to level 3, for the table of contents."""
    available = library.root() is not None
    return ManualIndex(
        available=available,
        groups=list(library.GROUPS),
        pages=[
            ManualPageEntry(path=item.path, group=item.group, title=item.title, headings=_headings(item, 3))
            for item in library.pages()
        ],
    )


@router.get("/page", response_model=ManualPage, dependencies=[Depends(only_this_computer)])
def manual_page(
    path: str = Query(min_length=1, max_length=300), _principal: Principal = Depends(resolve_principal)
) -> ManualPage:
    try:
        item = library.page(path)
    except library.ManualError as error:
        raise _fail(error) from None
    return ManualPage(path=item.path, group=item.group, title=item.title, text=item.text, headings=_headings(item))


@router.get("/search", response_model=ManualSearch, dependencies=[Depends(only_this_computer)])
def manual_search(
    q: str = Query(min_length=1, max_length=200),
    limit: int = Query(default=20, ge=1, le=50),
    _principal: Principal = Depends(resolve_principal),
) -> ManualSearch:
    if library.root() is None:
        raise HTTPException(status_code=503, detail=translate(NOT_AVAILABLE))
    hits = library.search(q, limit)
    return ManualSearch(
        query=q,
        hits=[
            ManualHit(
                path=hit.path,
                title=hit.title,
                group=hit.group,
                heading=hit.heading,
                anchor=hit.anchor,
                snippet=hit.snippet,
            )
            for hit in hits
        ],
    )


@router.get("/image", dependencies=[Depends(only_this_computer)])
def manual_image(
    path: str = Query(min_length=1, max_length=300), _principal: Principal = Depends(resolve_principal)
) -> Response:
    try:
        data, kind = library.image(path)
    except library.ManualError as error:
        raise _fail(error) from None
    return Response(
        content=data,
        media_type=kind,
        headers={"Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"},
    )


__all__ = [
    "ManualHeading",
    "ManualHit",
    "ManualIndex",
    "ManualPage",
    "ManualPageEntry",
    "ManualSearch",
    "from_this_computer",
    "router",
]
