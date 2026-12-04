"""
@file backend/app/api/callback_url.py
@description The address a sign-in page sends the browser back to (ADR-064,
ADR-046, ADR-086): the configured one, else this API's own, built from a
forwarded host only when it names a host the API serves.
"""
from __future__ import annotations

import os

from fastapi import HTTPException, Request

from app.core.security import is_host_allowed


def callback_url(request: Request, path: str, setting: str, service: str) -> str:
    """`setting` (an environment variable) when set, else this API's own address of `path`."""
    configured = (os.getenv(setting) or "").strip()
    if configured:
        return configured
    # ADR-064: forwarded headers are taken only when they name a host the
    # API serves (AEHUB_ALLOWED_HOSTS, like the Host check) and http(s).
    scheme = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    if scheme not in ("http", "https"):
        scheme = request.url.scheme
    forwarded = (request.headers.get("x-forwarded-host") or "").split(",")[0].strip()
    host = forwarded if forwarded and is_host_allowed(forwarded) else (request.headers.get("host") or request.url.netloc)
    if not is_host_allowed(host):
        raise HTTPException(status_code=400, detail=f"Host not allowed for the {service} sign-in.")
    return f"{scheme}://{host}{path}"


__all__ = ["callback_url"]
