"""
@file backend/app/api/auth.py
@description Login with the access key, logout and session check; the session lives only in an HttpOnly cookie.
"""

import hmac
import os
from typing import Dict, Literal

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from pydantic import SecretStr
from sqlalchemy.orm import Session

from app.api.access_devices import DEVICE_KEY_PREFIX, exchange_device_key
from app.api.shapes import Shape
from app.core.config import settings
from app.core.db import get_db
from app.core.messages import translate
from app.core.security import IdentityService, Principal, resolve_principal
from app.domain.models.identity import RoleEnum, User, Workspace, WorkspaceMembership

router = APIRouter(prefix="/api/auth", tags=["auth"])
client_router = APIRouter(prefix="/api/v1", tags=["auth"])

# The password of a user that has none: no key hashes to it.
NO_PASSWORD = "!"


class AuthOk(Shape):
    """Logged in or out; the session itself is only in the cookie."""

    status: Literal["ok"]


class AuthCheck(Shape):
    """The session cookie is valid: who it belongs to."""

    status: Literal["ok"]
    role: Literal["system", "admin", "member", "user"]
    workspace_id: str


class ClientLogin(Shape):
    key: SecretStr


from app.core import login_guard  # noqa: E402 - after the shapes that document the request it serves


def open_admin_session(db: Session) -> str:
    """
    Session token of the local owner (ADMIN of the default workspace),
    creating both on first use (LAN-first bootstrapping).
    """
    user = db.query(User).filter(User.username == "admin").first()
    workspace = db.query(Workspace).filter(Workspace.name == "default").first()

    if not workspace:
        workspace = Workspace(id="default-workspace", name="default")
        db.add(workspace)

    if not user:
        # Login compares the key itself: no hash of it is kept, so a copy of
        # the database gives nothing to guess it from (Z5, ADR-057).
        user = User(username="admin", hashed_password=NO_PASSWORD)
        db.add(user)
        db.flush()
        member = WorkspaceMembership(
            user_id=user.id, workspace_id=workspace.id, role=RoleEnum.ADMIN
        )
        db.add(member)
    db.commit()

    return IdentityService.create_session(
        db=db, user_id=user.id, workspace_id=workspace.id, role=RoleEnum.ADMIN
    )


def set_session_cookie(response: Response, session_token: str) -> None:
    # The token travels only in the HttpOnly cookie, never in the body
    # where page scripts could read it.
    is_prod = os.getenv("ENVIRONMENT", "development") == "production"
    response.set_cookie(
        key="aehub_session_token",
        value=session_token,
        httponly=True,
        samesite="lax",
        secure=is_prod,
    )


@router.post("/login", response_model=AuthOk)
async def login(
    request: Request, response: Response, db: Session = Depends(get_db)
) -> JSONResponse:
    data = await request.json()
    return await _login(request, data.get("key") if isinstance(data, dict) else None, db)


@client_router.post("/session", response_model=AuthOk)
async def client_login(
    payload: ClientLogin, request: Request, db: Session = Depends(get_db)
) -> JSONResponse:
    return await _login(request, payload.key.get_secret_value(), db)


async def _login(request: Request, key: object, db: Session) -> JSONResponse:
    client_ip = request.client.host if request.client else "unknown"
    # Z5 (ADR-055): while the address is blocked the key is not even checked.
    wait = await login_guard.blocked_for(client_ip)
    if wait:
        return _blocked(wait)

    # Constant-time comparison: the response time must not reveal how much
    # of the key was right.
    session_token = None
    if isinstance(key, str):
        if hmac.compare_digest(key.encode(), settings.AEHUB_SECRET_KEY.encode()):
            session_token = open_admin_session(db)
        elif key.startswith(DEVICE_KEY_PREFIX) and len(key) == len(DEVICE_KEY_PREFIX) + 43:
            session_token = exchange_device_key(db, SecretStr(key))

    if session_token is not None:
        await login_guard.record_success(client_ip)
        response_obj = JSONResponse(content={"status": "ok"})
        response_obj.headers["Cache-Control"] = "no-store"
        set_session_cookie(response_obj, session_token)
        return response_obj

    wait = await login_guard.record_failure(client_ip)
    if wait:
        return _blocked(wait)
    return JSONResponse(status_code=401, content={"detail": translate("Unauthorized")})


def _blocked(seconds: int) -> JSONResponse:
    """429 with the time to wait, in the body and in Retry-After."""
    return JSONResponse(
        status_code=429,
        headers={"Retry-After": str(seconds)},
        content={
            "detail": translate(
                f"Too many wrong access keys: try again in {login_guard.minutes(seconds)} min."
            )
        },
    )


@router.post("/logout", response_model=AuthOk)
async def logout(
    request: Request, response: Response, db: Session = Depends(get_db)
) -> JSONResponse:
    cookie_token = request.cookies.get("aehub_session_token")
    if cookie_token:
        IdentityService.invalidate_session(db, cookie_token)

    response_obj = JSONResponse(content={"status": "ok"})
    response_obj.delete_cookie("aehub_session_token")
    return response_obj


@router.get("/verify", response_model=AuthCheck)
async def verify_auth(principal: Principal = Depends(resolve_principal)) -> Dict[str, str]:
    """
    Tell the frontend whether its session cookie is valid (401 if not).

    The auth middleware skips /api/auth/*, so the check happens here.
    """
    return {
        "status": "ok",
        "role": principal.role.value,
        "workspace_id": principal.workspace_id,
    }
