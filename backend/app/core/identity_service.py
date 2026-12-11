"""
@file backend/app/core/identity_service.py
@description Persistent sessions: the session cookie, the hash a token is
stored by, the identity service that creates, validates and ends sessions,
and the FastAPI dependencies that resolve the session and the Principal of
a request. Re-exported by app.core.security, where it was defined before.
"""

import hashlib
import secrets
from datetime import timedelta
from typing import Optional

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session as DBSession

from app.core.clock import utc_now
from app.core.db import get_db
from app.core.principal import Principal
from app.domain.models.identity import (
    RoleEnum,
    User,
    WorkspaceMembership,
)
from app.domain.models.identity import Session as SessionModel

SESSION_COOKIE = "aehub_session_token"

# An access key shorter than this is warned about at startup (ADR-057): a
# rotated key is 43 characters (secrets.token_urlsafe(32)).
MIN_ACCESS_KEY_LENGTH = 16


def is_short_access_key(key: Optional[str]) -> bool:
    return len(key or "") < MIN_ACCESS_KEY_LENGTH


def hash_session_token(session_token: str) -> str:
    """
    Sessions are stored by the SHA-256 of their token, so a leaked database
    row cannot be replayed as a cookie. The hash doubles as the stable,
    non-secret session identifier (distinct from the user id).
    """
    return hashlib.sha256(
        session_token.encode("utf-8")
    ).hexdigest()


class IdentityService:
    """
    Persistent session lifecycle.

    A session is valid only while:
    - the session exists;
    - it is not expired;
    - the associated user is active;
    - the user still belongs to the workspace.
    """

    @classmethod
    def create_session(
        cls,
        db: DBSession,
        user_id: str,
        workspace_id: str,
        role: RoleEnum,
        *,
        device_id: str | None = None,
    ) -> str:
        user = (
            db.query(User)
            .filter(User.id == user_id)
            .first()
        )

        if not user or not user.is_active:
            raise HTTPException(
                status_code=401,
                detail="Invalid or inactive user.",
            )

        membership = (
            db.query(WorkspaceMembership)
            .filter(
                WorkspaceMembership.user_id == user_id,
                WorkspaceMembership.workspace_id == workspace_id,
            )
            .first()
        )

        if not membership:
            raise HTTPException(
                status_code=403,
                detail=(
                    "User is not a member of the requested "
                    "workspace."
                ),
            )

        if membership.role != role:
            raise HTTPException(
                status_code=403,
                detail=(
                    "Requested role does not match "
                    "workspace membership."
                ),
            )

        session_token = secrets.token_urlsafe(32)

        session = SessionModel(
            id=hash_session_token(session_token),
            user_id=user_id,
            workspace_id=workspace_id,
            role=role,
            device_id=device_id,
            expires_at=(
                utc_now()
                + timedelta(days=7)
            ),
        )

        db.add(session)
        db.commit()
        db.refresh(session)

        return session_token

    @classmethod
    def validate_session(
        cls,
        db: DBSession,
        session_token: str,
    ) -> Optional[SessionModel]:
        if not session_token:
            return None

        session = (
            db.query(SessionModel)
            .filter(
                SessionModel.id
                == hash_session_token(session_token)
            )
            .first()
        )

        if not session:
            return None

        if session.expires_at <= utc_now():
            db.delete(session)
            db.commit()
            return None

        user = (
            db.query(User)
            .filter(User.id == session.user_id)
            .first()
        )

        if not user or not user.is_active:
            return None

        membership = (
            db.query(WorkspaceMembership)
            .filter(
                WorkspaceMembership.user_id
                == session.user_id,
                WorkspaceMembership.workspace_id
                == session.workspace_id,
            )
            .first()
        )

        if not membership:
            return None

        if membership.role != session.role:
            return None

        return session

    @classmethod
    def invalidate_session(
        cls,
        db: DBSession,
        session_token: str,
    ) -> None:
        session = (
            db.query(SessionModel)
            .filter(
                SessionModel.id
                == hash_session_token(session_token)
            )
            .first()
        )

        if session:
            db.delete(session)
            db.commit()


def resolve_session(
    request: Request,
    db: DBSession = Depends(get_db),
) -> SessionModel:
    """
    Resolve the persisted session from the HttpOnly session cookie.

    The cookie is the only accepted credential: client-managed headers such
    as X-Session-ID are ignored.
    """

    session_token = request.cookies.get(
        SESSION_COOKIE
    )

    if not session_token:
        raise HTTPException(
            status_code=401,
            detail="Unauthorized: missing session token.",
        )

    session = IdentityService.validate_session(
        db,
        session_token,
    )

    if not session:
        raise HTTPException(
            status_code=401,
            detail="Unauthorized: invalid or expired session.",
        )

    return session


def resolve_principal(
    request: Request,
    db: DBSession = Depends(get_db),
) -> Principal:
    """
    Resolve the authenticated principal from the persisted session.
    """

    session = resolve_session(
        request,
        db,
    )

    return Principal(
        id=session.user_id,
        role=session.role,
        workspace_id=session.workspace_id,
        device_id=session.device_id,
    )
